use std::collections::BTreeMap;

use anyhow::{Result, bail, ensure};
use serde::{Deserialize, Serialize};

pub const LEGACY_SCHEMA: &str = "line6-tt-interface-profile-v1";
pub const SCHEMA: &str = "line6-tt-interface-profile-v2";
pub const TONE_NAMES: [&str; 23] = [
    "fx3-mix",
    "fx4-mix",
    "fx1-mix",
    "fx2-mix",
    "volume-post",
    "fx1-post",
    "fx2-post",
    "fx3-post",
    "fx4-post",
    "wah-enable",
    "volume-pedal-enable",
    "post-comp-enable",
    "post-eq-enable",
    "fx1-enable",
    "fx2-enable",
    "fx3-enable",
    "fx4-enable",
    "channel-volume",
    "gate-enable",
    "cab-enable",
    "fx1-mix-type",
    "fx2-mix-type",
    "fx3-mix-type",
];

#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Profile {
    pub schema: String,
    #[serde(default)]
    pub main_left: Option<bool>,
    #[serde(default)]
    pub main_right: Option<bool>,
    #[serde(default)]
    pub amp_out: Option<bool>,
    #[serde(default)]
    pub headphone: Option<bool>,
    /// Proven stock guitar-routing branch; never an arbitrary output matrix.
    #[serde(default)]
    pub guitar_route: Option<String>,
    #[serde(default)]
    pub guitar_enabled: Option<bool>,
    #[serde(default)]
    pub master_index: Option<u8>,
    #[serde(default)]
    pub preset: Option<String>,
    #[serde(default)]
    pub clean: Option<bool>,
    #[serde(default)]
    pub tone: BTreeMap<String, u8>,
    pub crc32: u32,
}

#[derive(Serialize)]
struct Payload<'a> {
    schema: &'a str,
    main_left: Option<bool>,
    main_right: Option<bool>,
    amp_out: Option<bool>,
    headphone: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    guitar_route: Option<&'a String>,
    guitar_enabled: Option<bool>,
    master_index: Option<u8>,
    preset: &'a Option<String>,
    clean: Option<bool>,
    tone: &'a BTreeMap<String, u8>,
}

impl Profile {
    fn payload(&self) -> Payload<'_> {
        Payload {
            schema: &self.schema,
            main_left: self.main_left,
            main_right: self.main_right,
            amp_out: self.amp_out,
            headphone: self.headphone,
            guitar_route: (self.schema != LEGACY_SCHEMA)
                .then_some(self.guitar_route.as_ref())
                .flatten(),
            guitar_enabled: self.guitar_enabled,
            master_index: self.master_index,
            preset: &self.preset,
            clean: self.clean,
            tone: &self.tone,
        }
    }

    pub fn calculated_crc32(&self) -> Result<u32> {
        Ok(crc32fast::hash(&serde_json::to_vec(&self.payload())?))
    }

    pub fn validate(&self) -> Result<()> {
        ensure!(
            matches!(self.schema.as_str(), LEGACY_SCHEMA | SCHEMA),
            "interface profile schema mismatch"
        );
        ensure!(
            self.crc32 == self.calculated_crc32()?,
            "interface profile CRC mismatch"
        );
        ensure!(
            self.main_left.is_none()
                && self.main_right.is_none()
                && self.amp_out.is_none()
                && self.headphone.is_none(),
            "profile output properties are disabled until their physical semantics are proven"
        );
        ensure!(
            self.schema != LEGACY_SCHEMA || self.guitar_route.is_none(),
            "guitar_route requires interface profile schema v2"
        );
        if let Some(route) = &self.guitar_route {
            ensure!(
                matches!(route.as_str(), "main" | "amp"),
                "profile guitar_route must be main or amp"
            );
        }
        if let Some(index) = self.master_index {
            ensure!(index <= 24, "profile Master index must be 0..24");
        }
        if let Some(preset) = &self.preset {
            ensure!(
                matches!(preset.as_str(), "A" | "B" | "C" | "D"),
                "profile preset must be A, B, C, or D"
            );
        }
        for (name, value) in &self.tone {
            let Some(selector) = TONE_NAMES.iter().position(|candidate| candidate == name) else {
                bail!("unknown profile tone control {name}");
            };
            ensure!(*value <= 100, "profile tone value must be 0..100");
            ensure!(
                selector < 4 || selector == 17 || *value == 0 || *value == 100,
                "profile boolean and mix-type values must be 0 or 100"
            );
        }
        ensure!(
            self.clean != Some(true) || self.tone.is_empty(),
            "clean mode and tone controls cannot coexist in one profile"
        );
        Ok(())
    }

    pub fn parse(bytes: &[u8]) -> Result<Self> {
        let profile: Self = serde_json::from_slice(bytes)?;
        profile.validate()?;
        Ok(profile)
    }

    pub fn seal(mut self) -> Result<Self> {
        self.schema = SCHEMA.to_owned();
        self.crc32 = self.calculated_crc32()?;
        self.validate()?;
        Ok(self)
    }

    pub fn commands(&self) -> Result<Vec<u16>> {
        self.validate()?;
        let mut commands = Vec::new();
        for (selector, value) in [
            self.main_left,
            self.main_right,
            self.amp_out,
            self.headphone,
        ]
        .into_iter()
        .enumerate()
        {
            if let Some(enabled) = value {
                commands.push(0x190 + u16::try_from(selector)? * 2 + u16::from(enabled));
            }
        }
        if let Some(route) = &self.guitar_route {
            commands.push(match route.as_str() {
                "main" => 0x194,
                "amp" => 0x195,
                _ => unreachable!(),
            });
        }
        if let Some(enabled) = self.guitar_enabled {
            commands.push(0x198 + u16::from(enabled));
        }
        if let Some(index) = self.master_index {
            commands.push(0x1a0 + u16::from(index));
        }
        if let Some(preset) = &self.preset {
            commands.push(
                0x1e0
                    + match preset.as_str() {
                        "A" => 0,
                        "B" => 1,
                        "C" => 2,
                        "D" => 3,
                        _ => unreachable!(),
                    },
            );
        }
        if self.clean == Some(false) {
            commands.push(0x182);
        }
        for (name, value) in &self.tone {
            let selector = TONE_NAMES
                .iter()
                .position(|candidate| candidate == name)
                .expect("validated tone name");
            commands.push(0x200 + u16::try_from(selector)? * 101 + u16::from(*value));
        }
        if self.clean == Some(true) {
            commands.push(0x181);
        }
        Ok(commands)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn base() -> Profile {
        Profile {
            schema: SCHEMA.into(),
            main_left: None,
            main_right: None,
            amp_out: None,
            headphone: None,
            guitar_route: None,
            guitar_enabled: Some(true),
            master_index: Some(12),
            preset: Some("A".into()),
            clean: Some(false),
            tone: BTreeMap::new(),
            crc32: 0,
        }
    }

    #[test]
    fn sealed_profile_round_trips_canonically() {
        let mut profile = base();
        profile.tone.insert("fx1-mix".into(), 37);
        profile.tone.insert("gate-enable".into(), 0);
        let profile = profile.seal().unwrap();
        let encoded = serde_json::to_vec_pretty(&profile).unwrap();
        assert_eq!(Profile::parse(&encoded).unwrap(), profile);
    }

    #[test]
    fn rejects_corruption_unknowns_and_domains() {
        let profile = base().seal().unwrap();
        let mut encoded = serde_json::to_vec(&profile).unwrap();
        let last = encoded.len() - 2;
        encoded[last] ^= 1;
        assert!(Profile::parse(&encoded).is_err());
        let mut profile = base();
        profile.headphone = Some(false);
        assert!(profile.seal().is_err());
        let mut profile = base();
        profile.tone.insert("raw-0x123".into(), 1);
        assert!(profile.seal().is_err());
        let mut profile = base();
        profile.tone.insert("gate-enable".into(), 50);
        assert!(profile.seal().is_err());
        let mut profile = base();
        profile.clean = Some(true);
        profile.tone.insert("fx1-mix".into(), 20);
        assert!(profile.seal().is_err());
    }

    #[test]
    fn command_plan_is_fixed_and_tones_are_sorted() {
        let mut profile = base();
        profile.guitar_route = Some("main".into());
        profile.tone.insert("gate-enable".into(), 100);
        profile.tone.insert("fx1-mix".into(), 37);
        let profile = profile.seal().unwrap();
        assert_eq!(
            profile.commands().unwrap(),
            vec![
                0x194,
                0x199,
                0x1ac,
                0x1e0,
                0x182,
                0x200 + 2 * 101 + 37,
                0x200 + 18 * 101 + 100
            ]
        );
    }

    #[test]
    fn parses_existing_schema_v1_profile_without_crc_drift() {
        let profile = Profile::parse(include_bytes!(
            "../evidence/derived/firmware/phase10/live-20260907/profile-v1-sealed.json"
        ))
        .unwrap();
        assert_eq!(profile.schema, LEGACY_SCHEMA);
        assert_eq!(profile.crc32, 0xaed0_9437);
        assert_eq!(profile.guitar_route, None);
    }

    #[test]
    fn v2_route_is_bounded_and_raw_output_fields_stay_rejected() {
        let mut profile = base();
        profile.guitar_route = Some("amp".into());
        let profile = profile.seal().unwrap();
        assert_eq!(profile.commands().unwrap()[0], 0x195);

        let mut invalid = base();
        invalid.guitar_route = Some("headphone".into());
        assert!(invalid.seal().is_err());
        let mut raw = base();
        raw.amp_out = Some(true);
        assert!(raw.seal().is_err());
    }
}
