//! Cached RAM observations, not live flash commands or hardware validation.
use anyhow::{Result, ensure};
use std::fmt;

#[derive(Debug, PartialEq, Eq)]
pub struct CachedFlashMetadata {
    pub id: [u8; 3],
    pub capacity: u32,
    pub software_mode: u8,
    pub backend_pointer: u32,
}

impl CachedFlashMetadata {
    pub fn decode(bytes: &[u8]) -> Result<Self> {
        ensure!(bytes.len() == 20, "FLS1 record must be exactly 20 bytes");
        ensure!(&bytes[..4] == b"FLS1", "unsupported flash metadata format");
        ensure!(
            bytes[7] == 0 && bytes[13..16] == [0, 0, 0],
            "nonzero FLS1 padding"
        );
        Ok(Self {
            id: bytes[4..7].try_into().unwrap(),
            capacity: u32::from_le_bytes(bytes[8..12].try_into().unwrap()),
            software_mode: bytes[12],
            backend_pointer: u32::from_le_bytes(bytes[16..20].try_into().unwrap()),
        })
    }

    // Match the recovered initializer's cached-capacity relation, not a
    // part-number lookup or validation that initialization actually completed.
    pub fn capacity_matches_id(&self) -> bool {
        self.id[2] < 32 && self.capacity == (1u32 << self.id[2])
    }
}

impl fmt::Display for CachedFlashMetadata {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "source=cached-ram atomic=false hardware_verified=false id={:02x}{:02x}{:02x} capacity_bytes={} capacity_matches_id={} software_mode_raw={} backend_pointer=0x{:08x} expected_backend={} placement_authorized=false",
            self.id[0],
            self.id[1],
            self.id[2],
            self.capacity,
            self.capacity_matches_id(),
            self.software_mode,
            self.backend_pointer,
            self.backend_pointer == 0x1000_7a40
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture() -> Vec<u8> {
        let mut bytes = b"FLS1\xef\x40\x13\0".to_vec();
        bytes.extend_from_slice(&0x80000u32.to_le_bytes());
        bytes.extend_from_slice(&1u32.to_le_bytes());
        bytes.extend_from_slice(&0xdeadbeefu32.to_le_bytes());
        bytes
    }
    #[test]
    fn exact_fixture_preserves_raw_pointer_without_authorizing_it() {
        let record = CachedFlashMetadata::decode(&fixture()).unwrap();
        assert_eq!(record.id, [0xef, 0x40, 0x13]);
        assert!(record.capacity_matches_id());
        assert_eq!(record.backend_pointer, 0xdeadbeef);
        let rendered = record.to_string();
        assert!(rendered.contains("hardware_verified=false"));
        assert!(rendered.contains("expected_backend=false"));
        assert!(rendered.contains("placement_authorized=false"));
    }
    #[test]
    fn malformed_frames_are_rejected() {
        for length in 0..20 {
            assert!(CachedFlashMetadata::decode(&fixture()[..length]).is_err());
        }
        let mut longer = fixture();
        longer.push(0);
        assert!(CachedFlashMetadata::decode(&longer).is_err());
        for offset in [0, 1, 2, 3, 7, 13, 14, 15] {
            let mut changed = fixture();
            changed[offset] ^= 1;
            assert!(CachedFlashMetadata::decode(&changed).is_err());
        }
    }
    #[test]
    fn all_exponents_and_mode_bytes_remain_bounded_raw_observations() {
        for value in 0..=255u8 {
            let mut bytes = fixture();
            bytes[6] = value;
            bytes[12] = value;
            let record = CachedFlashMetadata::decode(&bytes).unwrap();
            assert_eq!(record.capacity_matches_id(), value == 19);
            assert_eq!(record.software_mode, value);
        }
        let mut zero = fixture();
        zero[4..].fill(0);
        assert!(
            !CachedFlashMetadata::decode(&zero)
                .unwrap()
                .capacity_matches_id()
        );
    }
}
