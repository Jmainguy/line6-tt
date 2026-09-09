use std::time::Duration;

use anyhow::{Context, Result, ensure};
use rusb::{DeviceHandle, GlobalContext};
use sha2::{Digest, Sha256};

const REQUEST: u8 = 0x69;
const BEGIN: u16 = 0x10;
const WRITE: u16 = 0x11;
const VERIFY: u16 = 0x12;
const COMMIT: u16 = 0x13;
const STATUS: u16 = 0x15;
const READ_ACTIVE: u16 = 0x16;
const READ_STAGE: u16 = 0x17;
const I2S0_SNAPSHOT: u16 = 0x20;
const AUDIO_CLOCK_SNAPSHOT: u16 = 0x21;
const COMPANION_SIGNATURE: u16 = 0x22;
const USB0_SNAPSHOT: u16 = 0x23;
const GPDMA_SNAPSHOT: u16 = 0x24;
const BUILD_ID: u16 = 0x25;
const EFFECT_SHADOWS: u16 = 0x26;
const AUDIO_RING: u16 = 0x27;
const TASK_SNAPSHOT: u16 = 0x28;
const DSP_TX_SNAPSHOT: u16 = 0x29;
const FLASH_METADATA: u16 = 0x2a;
const SHARC_AUDIO_SNAPSHOT: u16 = 0x2f;

fn parse_dsp_tx(data: &[u8]) -> Result<Vec<u32>> {
    ensure!(data.len() == 36, "DSP TX snapshot length mismatch");
    ensure!(&data[..4] == b"DTX1", "DSP TX snapshot ABI mismatch");
    (4..36)
        .step_by(4)
        .map(|offset| le32(data, offset))
        .collect()
}

fn task_page_length(page: u16) -> Result<usize> {
    ensure!(page <= 16, "task page outside fixed policy");
    Ok(if page == 16 { 20 } else { 52 })
}

fn parse_task_page(data: &[u8], page: u16) -> Result<Vec<u32>> {
    ensure!(
        data.len() == task_page_length(page)?,
        "task page length mismatch"
    );
    ensure!(
        &data[..4] == b"TSK1" && le32(data, 4)? == u32::from(page),
        "task page ABI/page mismatch"
    );
    (8..data.len())
        .step_by(4)
        .map(|offset| le32(data, offset))
        .collect()
}

#[derive(Debug)]
pub struct AudioRing {
    pub raw: [u32; 10],
    pub plausible_occupancy_words: Option<u32>,
}

fn parse_audio_ring(data: &[u8], page: u16) -> Result<AudioRing> {
    ensure!(
        page < 2 && data.len() == 48,
        "audio ring page/length invalid"
    );
    ensure!(
        &data[..4] == b"RNG1" && le32(data, 4)? == u32::from(page),
        "audio ring ABI/page mismatch"
    );
    let mut raw = [0; 10];
    for (i, value) in raw.iter_mut().enumerate() {
        *value = le32(data, 8 + i * 4)?;
    }
    let occupancy = raw[2].wrapping_sub(raw[3]);
    // Even passing all checks does not make this sequential observation atomic.
    let plausible = raw[4] == 168
        && raw[5] == [0x20000bb8, 0x20000838][page as usize]
        && raw[0] < 168
        && raw[1] < 168
        && occupancy <= 168
        && (raw[0] + occupancy) % 168 == raw[1];
    Ok(AudioRing {
        raw,
        plausible_occupancy_words: plausible.then_some(occupancy),
    })
}

/// Non-atomic, mixed-origin local state. Never evidence of applied DSP bypass.
#[derive(Debug, PartialEq, Eq)]
pub struct EffectShadows {
    pub fx1_fx2_fx3_fx4_postcomp_raw: [u8; 5],
    pub wah_raw: u32,
}

fn parse_effect_shadows(data: &[u8]) -> Result<EffectShadows> {
    ensure!(data.len() == 16, "effect shadow length mismatch");
    ensure!(&data[..4] == b"FXR1", "effect shadow ABI mismatch");
    ensure!(
        data[9..12] == [0; 3],
        "effect shadow reserved bytes nonzero"
    );
    Ok(EffectShadows {
        fx1_fx2_fx3_fx4_postcomp_raw: data[4..9].try_into()?,
        wah_raw: le32(data, 12)?,
    })
}

fn parse_build_id(data: &[u8]) -> Result<String> {
    ensure!(data.len() == 32, "build identity length mismatch");
    ensure!(&data[..5] == b"TTID\x01", "build identity ABI mismatch");
    let end = data[5..]
        .iter()
        .position(|b| *b == 0)
        .context("unterminated build identity")?
        + 5;
    ensure!(
        end > 5
            && data[5..end]
                .iter()
                .all(|b| b.is_ascii_alphanumeric() || *b == b'-'),
        "invalid build identity characters"
    );
    ensure!(
        data[end..].iter().all(|b| *b == 0),
        "nonzero build identity padding"
    );
    Ok(std::str::from_utf8(&data[5..end])?.to_owned())
}
const IMAGE2_SIGNATURE_SHA256: &str =
    "c772cff219a6fe49b762bd163045d5917214a59d3139661e64e8e1f66f097624";
const IMAGE3_SIGNATURE_SHA256: &str =
    "8a822c1d6beb110f1231128d21d64efa6772d4617e9ff2d7eb39240d501a9786";
const MAIN_RECOVERY_SIGNATURE_SHA256: &str =
    "39003c5f4d0f43f4a41c1f0c09bae0a9989148a6b7a9dd7db2b4f4c63b00bed4";
const SLOT_MAGIC: u32 = 0x5611_2603;
const VERSION: u32 = 0x0261_0000;
const MAX_BYTES: usize = 0x40_0000;

fn classify_companion_signature(data: &[u8]) -> &'static str {
    let digest = Sha256::digest(data)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect::<String>();
    match digest.as_str() {
        MAIN_RECOVERY_SIGNATURE_SHA256 => "image-0-or-1",
        IMAGE2_SIGNATURE_SHA256 => "image-2",
        IMAGE3_SIGNATURE_SHA256 => "image-3",
        _ => "unknown",
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Status {
    pub state: u32,
    pub error: u32,
    pub total_length: u32,
    pub next_packet: u32,
    pub observed_payload_crc: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct I2s0Snapshot {
    pub dao: u32,
    pub dai: u32,
    pub state: u32,
    pub dma1: u32,
    pub dma2: u32,
    pub irq: u32,
    pub txrate: u32,
    pub rxrate: u32,
    pub txbitrate: u32,
    pub rxbitrate: u32,
    pub txmode: u32,
    pub rxmode: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AudioClockSnapshot {
    pub creg6: u32,
    pub base_audio_clk: u32,
    pub ccu1_base_stat: u32,
    pub apb1_i2s_cfg: u32,
    pub apb1_i2s_stat: u32,
    pub ccu2_base_stat: u32,
    pub audio_cfg: u32,
    pub audio_stat: u32,
}

/// Fixed SHARC clock-routing registers.  Addresses are part of ABI SRU1 and
/// are deliberately not supplied by the host (no arbitrary DSP reads).
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct SharcAudioSnapshot {
    /// PCG_CTLA0, SHARC IOP register 0x24c0.
    pub pcg_ctla0: u32,
    /// PCG_CTLA1, SHARC IOP register 0x24c1.
    pub pcg_ctla1: u32,
    /// PCG_SYNC1, SHARC IOP register 0x24c5.
    pub pcg_sync1: u32,
    /// SRU_CLK4, SHARC IOP register 0x2434.
    pub sru_clk4: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Usb0Snapshot {
    pub registers: [u32; 14],
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct GpdmaSnapshot {
    pub enabled_channels: u32,
    pub enabled_observations: [u32; 8],
    pub controller_config: u32,
    pub channels: [[u32; 5]; 8],
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct GpdmaConfig {
    pub enabled: bool,
    pub source_peripheral: u8,
    pub destination_peripheral: u8,
    pub flow_control: u8,
    pub active: bool,
    pub halted: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct GpdmaControl {
    pub transfers_remaining: u16,
    pub source_width: u8,
    pub destination_width: u8,
    pub source_increment: bool,
    pub destination_increment: bool,
}

pub fn decode_gpdma_config(value: u32) -> GpdmaConfig {
    GpdmaConfig {
        enabled: value & 1 != 0,
        source_peripheral: ((value >> 1) & 0x1f) as u8,
        destination_peripheral: ((value >> 6) & 0x1f) as u8,
        flow_control: ((value >> 11) & 7) as u8,
        active: value & (1 << 17) != 0,
        halted: value & (1 << 18) != 0,
    }
}

pub fn decode_gpdma_control(value: u32) -> GpdmaControl {
    GpdmaControl {
        transfers_remaining: (value & 0xfff) as u16,
        source_width: ((value >> 18) & 7) as u8,
        destination_width: ((value >> 21) & 7) as u8,
        source_increment: value & (1 << 26) != 0,
        destination_increment: value & (1 << 27) != 0,
    }
}

pub struct Client<'a> {
    handle: &'a DeviceHandle<GlobalContext>,
    timeout: Duration,
}

impl<'a> Client<'a> {
    pub fn new(handle: &'a DeviceHandle<GlobalContext>, timeout: Duration) -> Self {
        Self { handle, timeout }
    }

    fn input(&self, command: u16, packet: u16, length: usize) -> Result<Vec<u8>> {
        let data = self.input_upto(command, packet, length)?;
        ensure!(
            data.len() == length,
            "slot bridge returned {} of {length} bytes",
            data.len()
        );
        Ok(data)
    }

    fn input_upto(&self, command: u16, packet: u16, length: usize) -> Result<Vec<u8>> {
        ensure!(length <= 64, "bridge EP0 read exceeds 64 bytes");
        let mut data = [0_u8; 64];
        let count = self
            .handle
            .read_control(
                0xc0,
                REQUEST,
                command,
                packet,
                &mut data[..length],
                self.timeout,
            )
            .context("slot bridge EP0 read failed")?;
        Ok(data[..count].to_vec())
    }

    fn output(&self, command: u16, packet: u16, data: &[u8]) -> Result<()> {
        ensure!(data.len() <= 64, "bridge EP0 write exceeds 64 bytes");
        let count = self
            .handle
            .write_control(0x40, REQUEST, command, packet, data, self.timeout)
            .context("slot bridge EP0 write failed")?;
        ensure!(
            count == data.len(),
            "slot bridge accepted {count} of {} bytes",
            data.len()
        );
        Ok(())
    }

    pub fn status(&self) -> Result<Status> {
        let data = self.input(STATUS, 0, 32)?;
        ensure!(&data[..4] == b"TTB3", "slot bridge signature mismatch");
        Ok(Status {
            state: le32(&data, 4)?,
            error: le32(&data, 8)?,
            total_length: le32(&data, 12)?,
            next_packet: le32(&data, 16)?,
            observed_payload_crc: le32(&data, 20)?,
        })
    }

    pub fn i2s0_snapshot(&self) -> Result<I2s0Snapshot> {
        parse_i2s0_snapshot(&self.input(I2S0_SNAPSHOT, 0, 56)?)
    }

    pub fn build_id(&self) -> Result<String> {
        parse_build_id(&self.input(BUILD_ID, 0, 32)?)
    }

    pub fn effect_shadows(&self) -> Result<EffectShadows> {
        parse_effect_shadows(&self.input(EFFECT_SHADOWS, 0, 16)?)
    }

    pub fn audio_ring(&self, page: u16) -> Result<AudioRing> {
        ensure!(page < 2, "audio ring page outside fixed policy");
        parse_audio_ring(&self.input(AUDIO_RING, page, 48)?, page)
    }

    /// Fixed raw records only; no pointer traversal or atomicity guarantee.
    pub fn task_page(&self, page: u16) -> Result<Vec<u32>> {
        let length = task_page_length(page)?;
        parse_task_page(&self.input(TASK_SNAPSHOT, page, length)?, page)
    }

    /// Non-atomic metadata; never follows pointers or authorizes submission.
    pub fn dsp_tx_snapshot(&self) -> Result<Vec<u32>> {
        parse_dsp_tx(&self.input(DSP_TX_SNAPSHOT, 0, 36)?)
    }

    /// Requires the diagnostic image to be executing, not merely staged on SD.
    pub fn flash_metadata_snapshot(&self) -> Result<Vec<u8>> {
        let bytes = self.input(FLASH_METADATA, 0, 20)?;
        crate::flash_metadata::CachedFlashMetadata::decode(&bytes)?;
        Ok(bytes)
    }

    pub fn flash_dump(&self) -> Result<Vec<u8>> {
        crate::flash_dump::acquire(|page| self.input_upto(0x2b, page, 24))
    }

    pub fn ahb_dump(&self) -> Result<Vec<u8>> {
        crate::ahb_dump::acquire(|index| self.input_upto(0x2c, index, 12))
    }

    pub fn service_dump(&self) -> Result<Vec<u8>> {
        crate::service_dump::acquire(|index| self.input_upto(0x2d, index, 12))
    }
    pub fn callback_dump(&self) -> Result<Vec<u8>> {
        crate::callback_dump::acquire(|index| self.input_upto(0x2e, index, 12))
    }

    pub fn audio_clock_snapshot(&self) -> Result<AudioClockSnapshot> {
        parse_audio_clock_snapshot(&self.input(AUDIO_CLOCK_SNAPSHOT, 0, 40)?)
    }

    pub fn sharc_audio_snapshot(&self) -> Result<SharcAudioSnapshot> {
        parse_sharc_audio_snapshot(&self.input(SHARC_AUDIO_SNAPSHOT, 0, 24)?)
    }

    pub fn companion_signature(&self) -> Result<(Vec<u8>, &'static str)> {
        let data = self.input(COMPANION_SIGNATURE, 0, 64)?;
        let image = classify_companion_signature(&data);
        Ok((data, image))
    }

    pub fn usb0_snapshot(&self) -> Result<Usb0Snapshot> {
        parse_usb0_snapshot(&self.input(USB0_SNAPSHOT, 0, 64)?)
    }

    pub fn gpdma_snapshot(&self) -> Result<GpdmaSnapshot> {
        let mut channels = [[0_u32; 5]; 8];
        let mut enabled_observations = [0_u32; 8];
        let mut global = None;
        for (index, channel) in channels.iter_mut().enumerate() {
            let page = parse_gpdma_channel(&self.input(GPDMA_SNAPSHOT, index as u16, 36)?)?;
            ensure!(
                global.is_none_or(|value: (u32, u32)| value.1 == page.1),
                "GPDMA controller configuration changed during paged snapshot"
            );
            enabled_observations[index] = page.0;
            global = Some((page.0, page.1));
            *channel = page.2;
        }
        let (enabled_channels, controller_config) = global.context("missing GPDMA state")?;
        Ok(GpdmaSnapshot {
            enabled_channels,
            enabled_observations,
            controller_config,
            channels,
        })
    }

    fn read_object(&self, command: u16, length: usize) -> Result<Vec<u8>> {
        ensure!(
            (1..=MAX_BYTES).contains(&length),
            "bridge read length is invalid"
        );
        let mut result = Vec::with_capacity(length);
        for (packet, chunk) in (0..length).step_by(64).enumerate() {
            let size = (length - chunk).min(64);
            result.extend_from_slice(&self.input(
                command,
                u16::try_from(packet).context("bridge packet index overflow")?,
                size,
            )?);
        }
        Ok(result)
    }

    pub fn read_active_envelope(&self) -> Result<Vec<u8>> {
        let header = self.read_object(READ_ACTIVE, 512)?;
        validate_header(&header)?;
        let size = usize::try_from(le32(&header, 12)?).context("active size overflow")? + 512;
        let active = self.read_object(READ_ACTIVE, size)?;
        validate_envelope(&active)?;
        Ok(active)
    }

    pub fn read_staged(&self, length: usize) -> Result<Vec<u8>> {
        self.read_object(READ_STAGE, length)
    }

    pub fn stage(&self, envelope: &[u8], expected_active_sha: &[u8; 32]) -> Result<[u8; 32]> {
        validate_envelope(envelope)?;
        let active = self.read_active_envelope()?;
        ensure!(
            Sha256::digest(&active).as_slice() == expected_active_sha,
            "active MainCode envelope SHA-256 does not match confirmation"
        );
        let mut begin = [0_u8; 8];
        begin[..4].copy_from_slice(&(envelope.len() as u32).to_le_bytes());
        begin[4..].copy_from_slice(&active[8..12]);
        self.output(BEGIN, 0, &begin)?;
        ensure!(self.status()?.error == 0, "bridge rejected BEGIN");
        for (packet, data) in envelope.chunks(64).enumerate() {
            self.output(
                WRITE,
                u16::try_from(packet).context("bridge packet overflow")?,
                data,
            )?;
            if packet & 7 == 7 || (packet + 1) * 64 >= envelope.len() {
                let status = self.status()?;
                ensure!(
                    status.error == 0,
                    "bridge rejected packet {packet}: {}",
                    status.error
                );
            }
        }
        self.output(VERIFY, 0, &[])?;
        let status = self.status()?;
        ensure!(
            status.state == 2 && status.error == 0,
            "bridge verification failed: state={} error={}",
            status.state,
            status.error
        );
        let reread = self.read_staged(envelope.len())?;
        ensure!(
            reread == envelope,
            "physical staging reread differs from input"
        );
        Ok(Sha256::digest(&reread).into())
    }

    pub fn commit(&self, expected_staged_sha: &[u8; 32]) -> Result<[u8; 32]> {
        let before = self.status()?;
        ensure!(
            before.state == 2 && before.error == 0,
            "no verified stage is ready"
        );
        let staged = self.read_staged(before.total_length as usize)?;
        validate_envelope(&staged)?;
        ensure!(
            Sha256::digest(&staged).as_slice() == expected_staged_sha,
            "staged physical SHA-256 does not match confirmation"
        );
        self.output(COMMIT, 0, b"CMIT")?;
        let after = self.status()?;
        ensure!(
            after.state == 3 && after.error == 0,
            "bridge commit failed: state={} error={}",
            after.state,
            after.error
        );
        let active = self.read_active_envelope()?;
        let digest: [u8; 32] = Sha256::digest(&active).into();
        ensure!(
            &digest == expected_staged_sha,
            "post-commit active SHA-256 mismatch"
        );
        Ok(digest)
    }
}

fn parse_i2s0_snapshot(data: &[u8]) -> Result<I2s0Snapshot> {
    ensure!(data.len() == 56, "I2S0 snapshot length mismatch");
    ensure!(&data[..4] == b"IS2S", "I2S0 snapshot signature mismatch");
    ensure!(
        le32(data, 4)? == 12,
        "I2S0 snapshot register count mismatch"
    );
    Ok(I2s0Snapshot {
        dao: le32(data, 8)?,
        dai: le32(data, 12)?,
        state: le32(data, 16)?,
        dma1: le32(data, 20)?,
        dma2: le32(data, 24)?,
        irq: le32(data, 28)?,
        txrate: le32(data, 32)?,
        rxrate: le32(data, 36)?,
        txbitrate: le32(data, 40)?,
        rxbitrate: le32(data, 44)?,
        txmode: le32(data, 48)?,
        rxmode: le32(data, 52)?,
    })
}

fn parse_audio_clock_snapshot(data: &[u8]) -> Result<AudioClockSnapshot> {
    ensure!(data.len() == 40, "audio clock snapshot length mismatch");
    ensure!(
        &data[..4] == b"CLK2",
        "audio clock snapshot signature mismatch"
    );
    ensure!(le32(data, 4)? == 8, "audio clock register count mismatch");
    Ok(AudioClockSnapshot {
        creg6: le32(data, 8)?,
        base_audio_clk: le32(data, 12)?,
        ccu1_base_stat: le32(data, 16)?,
        apb1_i2s_cfg: le32(data, 20)?,
        apb1_i2s_stat: le32(data, 24)?,
        ccu2_base_stat: le32(data, 28)?,
        audio_cfg: le32(data, 32)?,
        audio_stat: le32(data, 36)?,
    })
}

fn parse_sharc_audio_snapshot(data: &[u8]) -> Result<SharcAudioSnapshot> {
    ensure!(data.len() == 24, "SHARC audio snapshot length mismatch");
    ensure!(&data[..4] == b"SRU1", "SHARC audio snapshot ABI mismatch");
    ensure!(le32(data, 4)? == 4, "SHARC audio register count mismatch");
    Ok(SharcAudioSnapshot {
        pcg_ctla0: le32(data, 8)?,
        pcg_ctla1: le32(data, 12)?,
        pcg_sync1: le32(data, 16)?,
        sru_clk4: le32(data, 20)?,
    })
}

fn parse_usb0_snapshot(data: &[u8]) -> Result<Usb0Snapshot> {
    ensure!(data.len() == 64, "USB0 snapshot length mismatch");
    ensure!(&data[..4] == b"USB0", "USB0 snapshot signature mismatch");
    ensure!(
        le32(data, 4)? == 14,
        "USB0 snapshot register count mismatch"
    );
    let mut registers = [0_u32; 14];
    for (index, value) in registers.iter_mut().enumerate() {
        *value = le32(data, 8 + index * 4)?;
    }
    Ok(Usb0Snapshot { registers })
}

fn parse_gpdma_channel(data: &[u8]) -> Result<(u32, u32, [u32; 5])> {
    ensure!(data.len() == 36, "GPDMA snapshot length mismatch");
    ensure!(&data[..4] == b"DMA0", "GPDMA snapshot signature mismatch");
    ensure!(
        le32(data, 4)? == 7,
        "GPDMA snapshot register count mismatch"
    );
    let mut channel = [0_u32; 5];
    for (index, value) in channel.iter_mut().enumerate() {
        *value = le32(data, 16 + index * 4)?;
    }
    Ok((le32(data, 8)?, le32(data, 12)?, channel))
}

pub fn envelope(payload: &[u8]) -> Result<Vec<u8>> {
    ensure!(
        payload.len() >= 0x34 && payload.len() + 512 <= MAX_BYTES,
        "MainCode payload length is invalid"
    );
    ensure!(
        le32(payload, 0)? == 0x230b_0c5e,
        "MainCode ARM magic mismatch"
    );
    let mut result = vec![0_u8; 512];
    result[..4].copy_from_slice(&SLOT_MAGIC.to_le_bytes());
    result[4..8].copy_from_slice(&VERSION.to_le_bytes());
    result[8..12].copy_from_slice(&crc32fast::hash(payload).to_le_bytes());
    result[12..16].copy_from_slice(&(payload.len() as u32).to_le_bytes());
    result.extend_from_slice(payload);
    validate_envelope(&result)?;
    Ok(result)
}

pub fn validate_backup(data: &[u8]) -> Result<()> {
    validate_envelope(data)
}

fn validate_header(data: &[u8]) -> Result<()> {
    ensure!(data.len() >= 16, "slot header is truncated");
    ensure!(
        le32(data, 0)? == SLOT_MAGIC && le32(data, 4)? == VERSION,
        "slot header magic/version mismatch"
    );
    Ok(())
}

fn validate_envelope(data: &[u8]) -> Result<()> {
    validate_header(data)?;
    ensure!(
        data.len() >= 512 && data.len() <= MAX_BYTES,
        "slot envelope size is invalid"
    );
    let size = le32(data, 12)? as usize;
    ensure!(size + 512 == data.len(), "slot payload length mismatch");
    ensure!(
        crc32fast::hash(&data[512..]) == le32(data, 8)?,
        "slot payload CRC mismatch"
    );
    ensure!(
        !data[16..512].iter().any(|byte| *byte != 0),
        "slot reserved header is nonzero"
    );
    validate_maincode(&data[512..])
}

fn validate_maincode(payload: &[u8]) -> Result<()> {
    ensure!(payload.len() >= 0x34, "inner MainCode header truncated");
    ensure!(
        le32(payload, 0)? == 0x230b_0c5e,
        "inner MainCode magic mismatch"
    );
    let split = le32(payload, 4)? as usize;
    ensure!(
        (0x34..=payload.len()).contains(&split),
        "inner primary boundary invalid"
    );
    ensure!(
        le32(payload, 0x18)? == 0x1000_0000,
        "inner primary base mismatch"
    );
    ensure!(
        le32(payload, 0x2c)? == 0x1401_0000,
        "inner secondary base mismatch"
    );
    ensure!(
        crc32fast::hash(&payload[0x34..split]) == le32(payload, 8)?,
        "inner primary CRC mismatch"
    );
    if split < payload.len() {
        ensure!(
            crc32fast::hash(&payload[split..]) == le32(payload, 0x24)?,
            "inner secondary CRC mismatch"
        );
    }
    Ok(())
}

fn le32(data: &[u8], offset: usize) -> Result<u32> {
    Ok(u32::from_le_bytes(
        data.get(offset..offset + 4)
            .context("truncated u32")?
            .try_into()?,
    ))
}

#[cfg(test)]
mod tests {
    #[test]
    fn dsp_tx_requires_exact_frame_and_preserves_words() {
        let raw = [0x10008a0cu32, 512, 1, 2, 3, 4, 5, u32::MAX];
        let mut wire = b"DTX1".to_vec();
        for word in raw {
            wire.extend(word.to_le_bytes());
        }
        assert_eq!(super::parse_dsp_tx(&wire).unwrap(), raw);
        for size in 0..36 {
            assert!(super::parse_dsp_tx(&wire[..size]).is_err());
        }
        for i in 0..4 {
            let mut bad = wire.clone();
            bad[i] ^= 1;
            assert!(super::parse_dsp_tx(&bad).is_err());
        }
        wire.push(0);
        assert!(super::parse_dsp_tx(&wire).is_err());
    }
    #[test]
    fn task_pages_validate_all_boundaries_and_preserve_raw_words() {
        for page in 0..=16 {
            let length = super::task_page_length(page).unwrap();
            let mut wire = b"TSK1".to_vec();
            wire.extend(u32::from(page).to_le_bytes());
            let raw: Vec<u32> = (0..(length - 8) / 4)
                .map(|i| 0xdead_beef_u32.wrapping_add(i as u32))
                .collect();
            for word in &raw {
                wire.extend(word.to_le_bytes());
            }
            assert_eq!(super::parse_task_page(&wire, page).unwrap(), raw);
            for size in 0..length {
                assert!(super::parse_task_page(&wire[..size], page).is_err());
            }
            let mut oversized = wire.clone();
            oversized.push(0);
            assert!(super::parse_task_page(&oversized, page).is_err());
            for offset in 0..8 {
                let mut bad = wire.clone();
                bad[offset] ^= 1;
                assert!(super::parse_task_page(&bad, page).is_err());
            }
        }
        for page in 17..=u16::MAX {
            assert!(super::task_page_length(page).is_err());
            assert!(super::parse_task_page(&[], page).is_err());
        }
    }

    fn ring_wire(page: u32, raw: [u32; 10]) -> Vec<u8> {
        let mut wire = b"RNG1".to_vec();
        wire.extend(page.to_le_bytes());
        for value in raw {
            wire.extend(value.to_le_bytes());
        }
        wire
    }

    #[test]
    fn ring_metadata_checks_index_and_counter_wrap_without_claiming_atomicity() {
        for (page, pointer) in [0x20000bb8, 0x20000838].into_iter().enumerate() {
            for (consumer, producer, produced, consumed, occupancy) in [
                (0, 0, 0, 0, 0),
                (7, 7, 200, 32, 168),
                (167, 2, 103, 100, 3),
                (167, 2, 1, u32::MAX - 1, 3),
            ] {
                let raw = [
                    consumer,
                    producer,
                    produced,
                    consumed,
                    168,
                    pointer,
                    u32::MAX,
                    123,
                    456,
                    789,
                ];
                let parsed =
                    super::parse_audio_ring(&ring_wire(page as u32, raw), page as u16).unwrap();
                assert_eq!(parsed.raw, raw);
                assert_eq!(parsed.plausible_occupancy_words, Some(occupancy));
            }
        }
    }

    #[test]
    fn ring_metadata_preserves_inconsistent_observations_but_withholds_occupancy() {
        let valid = [0, 1, 1, 0, 168, 0x20000bb8, 0, 0, 0, 0];
        for (index, value) in [
            (0, 168),
            (1, 168),
            (1, 2),
            (2, 169),
            (3, 2),
            (4, 0),
            (5, 0x20000838),
            (0, u32::MAX),
        ] {
            let mut raw = valid;
            raw[index] = value;
            let parsed = super::parse_audio_ring(&ring_wire(0, raw), 0).unwrap();
            assert_eq!(parsed.raw, raw);
            assert_eq!(parsed.plausible_occupancy_words, None);
        }
    }

    #[test]
    fn ring_metadata_rejects_invalid_frame_and_page() {
        let wire = ring_wire(0, [0; 10]);
        for length in 0..48 {
            assert!(super::parse_audio_ring(&wire[..length], 0).is_err());
        }
        let mut oversized = wire.clone();
        oversized.push(0);
        assert!(super::parse_audio_ring(&oversized, 0).is_err());
        for page in 1..=u16::MAX {
            assert!(super::parse_audio_ring(&wire, page).is_err());
        }
        for index in 0..8 {
            let mut bad = wire.clone();
            bad[index] ^= 1;
            assert!(super::parse_audio_ring(&bad, 0).is_err());
        }
    }

    #[test]
    fn effect_shadows_preserve_raw_values_and_reject_invalid_frames() {
        let data = *b"FXR1\x00\x01\x02\xfe\xff\0\0\0\x78\x56\x34\x12";
        let decoded = super::parse_effect_shadows(&data).unwrap();
        assert_eq!(decoded.fx1_fx2_fx3_fx4_postcomp_raw, [0, 1, 2, 254, 255]);
        assert_eq!(decoded.wah_raw, 0x12345678);
        for length in 0..16 {
            assert!(super::parse_effect_shadows(&data[..length]).is_err());
        }
        let mut oversized = data.to_vec();
        oversized.push(0);
        assert!(super::parse_effect_shadows(&oversized).is_err());
        for index in [0, 1, 2, 3, 9, 10, 11] {
            let mut bad = data;
            bad[index] ^= 1;
            assert!(super::parse_effect_shadows(&bad).is_err());
        }
    }
    #[test]
    fn custom_build_identity_is_strictly_framed() {
        let mut data = [0u8; 32];
        data[..24].copy_from_slice(b"TTID\x01jmainguy-2026083001");
        assert_eq!(super::parse_build_id(&data).unwrap(), "jmainguy-2026083001");
        assert!(super::parse_build_id(&data[..31]).is_err());
        for (index, value) in [(0, b'X'), (4, 2), (5, 0xff), (31, 1)] {
            let mut bad = data;
            bad[index] = value;
            assert!(super::parse_build_id(&bad).is_err());
        }
        let mut bad = data;
        bad[5..].fill(b'a');
        assert!(super::parse_build_id(&bad).is_err());
        bad[5..].fill(0);
        assert!(super::parse_build_id(&bad).is_err());
    }
    use super::*;

    #[test]
    fn envelope_is_fixed_slot_zero_and_crc_checked() {
        let payload = test_payload();
        let wire = envelope(&payload).unwrap();
        assert_eq!(wire.len(), 512 + payload.len());
        assert_eq!(le32(&wire, 0).unwrap(), SLOT_MAGIC);
        assert_eq!(le32(&wire, 4).unwrap(), VERSION);
        assert_eq!(le32(&wire, 12).unwrap(), payload.len() as u32);
        assert_eq!(crc32fast::hash(&payload), le32(&wire, 8).unwrap());
        let mut corrupt = wire;
        corrupt[520] ^= 1;
        assert!(validate_envelope(&corrupt).is_err());
    }

    fn test_payload() -> Vec<u8> {
        let mut payload = vec![0xa5; 0x80];
        payload[..0x34].fill(0);
        for (offset, value) in [
            (0, 0x230b_0c5e_u32),
            (4, 0x60),
            (0x18, 0x1000_0000),
            (0x2c, 0x1401_0000),
        ] {
            payload[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        let primary = crc32fast::hash(&payload[0x34..0x60]);
        let secondary = crc32fast::hash(&payload[0x60..]);
        payload[8..12].copy_from_slice(&primary.to_le_bytes());
        payload[0x24..0x28].copy_from_slice(&secondary.to_le_bytes());
        payload
    }

    #[test]
    fn valid_outer_crc_cannot_hide_invalid_inner_image() {
        for offset in [0, 4, 8, 0x18, 0x24, 0x2c, 0x34, 0x60] {
            let mut wire = envelope(&test_payload()).unwrap();
            wire[512 + offset] ^= 1;
            let repaired_outer = crc32fast::hash(&wire[512..]);
            wire[8..12].copy_from_slice(&repaired_outer.to_le_bytes());
            assert!(validate_envelope(&wire).is_err(), "offset {offset:#x}");
        }
        for split in [0_u32, 0x33, 0x81, u32::MAX] {
            let mut payload = test_payload();
            payload[4..8].copy_from_slice(&split.to_le_bytes());
            assert!(envelope(&payload).is_err());
        }
        for length in 0..0x34 {
            assert!(validate_maincode(&vec![0; length]).is_err());
        }
    }

    #[test]
    fn real_stock_candidate_and_rollback_pass_inner_validation() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        for relative in [
            "evidence/derived/l6ia/image-00-decoded.bin",
            "evidence/derived/firmware/phase6/effect-shadows-v1/image-00-decoded.bin",
            "evidence/derived/firmware/phase6/effect-shadows-v1/rollback-image-00-decoded.bin",
        ] {
            let payload = std::fs::read(root.join(relative)).unwrap();
            validate_envelope(&envelope(&payload).unwrap()).unwrap();
        }
    }

    #[test]
    fn sha_confirmation_is_exactly_32_bytes_at_the_api_boundary() {
        assert_eq!(Sha256::digest(b"stage").len(), 32);
        assert_eq!(MAX_BYTES / 64, usize::from(u16::MAX) + 1);
    }

    #[test]
    fn i2s_snapshot_requires_signature_count_and_exact_length() {
        let mut wire = vec![0_u8; 56];
        wire[..4].copy_from_slice(b"IS2S");
        wire[4..8].copy_from_slice(&12_u32.to_le_bytes());
        for index in 0..12 {
            wire[8 + index * 4..12 + index * 4].copy_from_slice(&(index as u32 + 1).to_le_bytes());
        }
        let parsed = parse_i2s0_snapshot(&wire).unwrap();
        assert_eq!(parsed.dao, 1);
        assert_eq!(parsed.rxmode, 12);
        wire[0] ^= 1;
        assert!(parse_i2s0_snapshot(&wire).is_err());
    }

    #[test]
    fn clock_snapshot_requires_signature_count_and_exact_length() {
        let mut wire = vec![0_u8; 40];
        wire[..4].copy_from_slice(b"CLK2");
        wire[4..8].copy_from_slice(&8_u32.to_le_bytes());
        for index in 0..8 {
            wire[8 + index * 4..12 + index * 4].copy_from_slice(&(index as u32).to_le_bytes());
        }
        let parsed = parse_audio_clock_snapshot(&wire).unwrap();
        assert_eq!(parsed.creg6, 0);
        assert_eq!(parsed.audio_stat, 7);
        wire[4] = 9;
        assert!(parse_audio_clock_snapshot(&wire).is_err());
    }

    #[test]
    fn sharc_audio_snapshot_is_fixed_named_and_exact() {
        let mut wire = Vec::from(*b"SRU1");
        wire.extend_from_slice(&4_u32.to_le_bytes());
        for value in [0xc000_0200_u32, 0xc040_0008, 0, 0] {
            wire.extend_from_slice(&value.to_le_bytes());
        }
        let parsed = parse_sharc_audio_snapshot(&wire).unwrap();
        assert_eq!(parsed.pcg_ctla0, 0xc000_0200);
        assert_eq!(parsed.pcg_ctla1, 0xc040_0008);
        assert_eq!(parsed.pcg_sync1, 0);
        assert_eq!(parsed.sru_clk4, 0);

        let mut wrong_magic = wire.clone();
        wrong_magic[3] = b'2';
        assert!(parse_sharc_audio_snapshot(&wrong_magic).is_err());
        let mut wrong_count = wire.clone();
        wrong_count[4..8].copy_from_slice(&5_u32.to_le_bytes());
        assert!(parse_sharc_audio_snapshot(&wrong_count).is_err());
        assert!(parse_sharc_audio_snapshot(&wire[..20]).is_err());
        let mut trailing = wire;
        trailing.push(0);
        assert!(parse_sharc_audio_snapshot(&trailing).is_err());
    }

    #[test]
    fn companion_signature_classifies_only_exact_known_code_prefixes() {
        fn decode(value: &str) -> Vec<u8> {
            value
                .as_bytes()
                .chunks_exact(2)
                .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).unwrap(), 16).unwrap())
                .collect()
        }
        let image2 = decode(concat!(
            "002501103a010810c1010810c1010810c1010810c1010810c101081000d1ce8f",
            "000000000000000000000000c1010810c10108100000000051020810dd110110"
        ));
        let image3 = decode(concat!(
            "f02401103a010810c1010810c1010810c1010810c1010810c101081010d1ce8f",
            "000000000000000000000000c1010810c10108100000000051020810cd110110"
        ));
        let main_or_recovery = decode(concat!(
            "38b5072404f00105012029468ef7a2fe022029468ef79efe032029468ef79afe04",
            "2029468ef796fe01208ef7bbfe044896f73cfc013ce5d290f71efd002038bd"
        ));
        assert_eq!(
            classify_companion_signature(&main_or_recovery),
            "image-0-or-1"
        );
        assert_eq!(classify_companion_signature(&image2), "image-2");
        assert_eq!(classify_companion_signature(&image3), "image-3");
        let mut changed = image2;
        changed[63] ^= 1;
        assert_eq!(classify_companion_signature(&changed), "unknown");
    }

    #[test]
    fn usb_and_dma_snapshots_require_exact_signatures_counts_and_lengths() {
        let mut usb = vec![0_u8; 64];
        usb[..4].copy_from_slice(b"USB0");
        usb[4..8].copy_from_slice(&14_u32.to_le_bytes());
        for index in 0..14 {
            usb[8 + index * 4..12 + index * 4]
                .copy_from_slice(&(0x100_u32 + index as u32).to_le_bytes());
        }
        let parsed_usb = parse_usb0_snapshot(&usb).unwrap();
        assert_eq!(parsed_usb.registers[0], 0x100);
        assert_eq!(parsed_usb.registers[13], 0x10d);

        let mut dma = vec![0_u8; 36];
        dma[..4].copy_from_slice(b"DMA0");
        dma[4..8].copy_from_slice(&7_u32.to_le_bytes());
        for index in 0..7 {
            dma[8 + index * 4..12 + index * 4].copy_from_slice(&(index as u32).to_le_bytes());
        }
        let parsed_dma = parse_gpdma_channel(&dma).unwrap();
        assert_eq!(parsed_dma.0, 0);
        assert_eq!(parsed_dma.1, 1);
        assert_eq!(parsed_dma.2[4], 6);
        usb[0] ^= 1;
        dma[4] = 11;
        assert!(parse_usb0_snapshot(&usb).is_err());
        assert!(parse_gpdma_channel(&dma).is_err());
    }

    #[test]
    fn gpdma_bitfield_decoder_matches_um10430_tables_271_and_272() {
        let config = decode_gpdma_config(1 | (9 << 1) | (10 << 6) | (5 << 11) | (1 << 17));
        assert_eq!(
            config,
            GpdmaConfig {
                enabled: true,
                source_peripheral: 9,
                destination_peripheral: 10,
                flow_control: 5,
                active: true,
                halted: false,
            }
        );
        let control = decode_gpdma_control(64 | (2 << 18) | (2 << 21) | (1 << 26));
        assert_eq!(control.transfers_remaining, 64);
        assert_eq!(control.source_width, 2);
        assert_eq!(control.destination_width, 2);
        assert!(control.source_increment);
        assert!(!control.destination_increment);
    }
}
