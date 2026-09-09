use std::time::Duration;

use anyhow::{Context, Result, ensure};
use rusb::{DeviceHandle, GlobalContext};
use sha2::{Digest, Sha256};

const REQUEST: u8 = 0x69;
const INFO: u16 = 0x30;
const BEGIN: u16 = 0x31;
const CHUNK: u16 = 0x32;
const VERIFY: u16 = 0x33;
const START: u16 = 0x34;
const STATUS: u16 = 0x35;
const COMMAND: u16 = 0x36;
const STOP: u16 = 0x37;
const COMMAND_OUT: u16 = 0x38;
const FEATURE_COMMAND_OUT: u32 = 1;
const MAGIC: u32 = 0x3154_4741;
const ABI: u32 = 1;
const ENTRY_OFFSET: u32 = 32;
const CONFIRM: u32 = 0x3144_4f47;
const MAX_CHUNK: usize = 64;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Info {
    pub abi: u32,
    pub window_start: u32,
    pub window_end: u32,
    pub entry_offset: u32,
    pub max_chunk: u32,
    pub state_bytes: u32,
    pub features: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Status {
    pub state: u32,
    pub error: u32,
    pub image_length: u32,
    pub received: u32,
    pub expected_crc: u32,
    pub observed_crc: u32,
    pub generation: u32,
    pub agent_state: u32,
    pub heartbeat: u32,
    pub last_status: u32,
    pub last_fault: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct PulseResult {
    pub original: u32,
    pub requested: u32,
    pub set_status: i32,
    pub set_shadow: u32,
    pub restore_status: i32,
    pub restored_shadow: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct BooleanGroupResult {
    pub original_mask: u32,
    pub set_verified_mask: u32,
    pub restore_verified_mask: u32,
    pub first_set_error: i32,
    pub first_restore_error: i32,
    pub ticks: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct RootOutputPulseResult {
    pub selector: u16,
    pub original: u32,
    pub requested: u32,
    pub write_status: i32,
    pub applied: u32,
    pub restore_status: i32,
    pub restored: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct ModelPulseResult {
    pub original_global: u32,
    pub original_ordinal: u32,
    pub bypass_global: u32,
    pub applied_global: u32,
    pub final_global: u32,
    pub apply_status: i32,
    pub restore_status: i32,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct DiscoverySnapshot {
    pub effects: [u8; 12],
    pub i2s: [u32; 12],
    pub playback_ring: [u32; 10],
    pub capture_ring: [u32; 10],
    pub root_pointer: u32,
    pub dsp_tx: [u32; 8],
    pub preset: [u32; 3],
}

impl DiscoverySnapshot {
    pub fn encode(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(200);
        out.extend_from_slice(b"ADS2");
        out.extend_from_slice(&2_u32.to_le_bytes());
        out.extend_from_slice(&self.effects);
        for values in [
            &self.i2s[..],
            &self.playback_ring[..],
            &self.capture_ring[..],
        ] {
            for value in values {
                out.extend_from_slice(&value.to_le_bytes());
            }
        }
        out.extend_from_slice(&self.root_pointer.to_le_bytes());
        for value in self.dsp_tx {
            out.extend_from_slice(&value.to_le_bytes());
        }
        for value in self.preset {
            out.extend_from_slice(&value.to_le_bytes());
        }
        let crc = crc32fast::hash(&out);
        out.extend_from_slice(&crc.to_le_bytes());
        out
    }

    pub fn decode(bytes: &[u8]) -> Result<Self> {
        let v1 = bytes.len() == 188 && &bytes[..4] == b"ADS1" && le32(bytes, 4)? == 1;
        let v2 = bytes.len() == 200 && &bytes[..4] == b"ADS2" && le32(bytes, 4)? == 2;
        ensure!(v1 || v2, "discovery file ABI mismatch");
        let payload_end = bytes.len() - 4;
        ensure!(
            crc32fast::hash(&bytes[..payload_end]) == le32(bytes, payload_end)?,
            "discovery file CRC mismatch"
        );
        let mut effects = [0u8; 12];
        effects.copy_from_slice(&bytes[8..20]);
        let mut offset = 20;
        fn words<const N: usize>(bytes: &[u8], offset: &mut usize) -> Result<[u32; N]> {
            let mut out = [0u32; N];
            for value in &mut out {
                *value = le32(bytes, *offset)?;
                *offset += 4;
            }
            Ok(out)
        }
        let i2s = words(bytes, &mut offset)?;
        let playback_ring = words(bytes, &mut offset)?;
        let capture_ring = words(bytes, &mut offset)?;
        let root_pointer = le32(bytes, offset)?;
        offset += 4;
        let dsp_tx = words(bytes, &mut offset)?;
        let preset = if v2 {
            words(bytes, &mut offset)?
        } else {
            [u32::MAX; 3]
        };
        ensure!(offset == payload_end, "discovery file layout mismatch");
        Ok(Self {
            effects,
            i2s,
            playback_ring,
            capture_ring,
            root_pointer,
            dsp_tx,
            preset,
        })
    }

    pub fn differences(&self, other: &Self) -> Vec<String> {
        let mut out = Vec::new();
        for (i, (a, b)) in self.effects.iter().zip(other.effects).enumerate() {
            if *a != b {
                out.push(format!("effects[{i}]:0x{a:02x}->0x{b:02x}"));
            }
        }
        for (name, a, b) in [
            ("i2s", &self.i2s[..], &other.i2s[..]),
            (
                "playback_ring",
                &self.playback_ring[..],
                &other.playback_ring[..],
            ),
            (
                "capture_ring",
                &self.capture_ring[..],
                &other.capture_ring[..],
            ),
            ("dsp_tx", &self.dsp_tx[..], &other.dsp_tx[..]),
        ] {
            for (i, (x, y)) in a.iter().zip(b).enumerate() {
                if x != y {
                    out.push(format!("{name}[{i}]:0x{x:08x}->0x{y:08x}"));
                }
            }
        }
        if self.root_pointer != other.root_pointer {
            out.push(format!(
                "root_pointer:0x{:08x}->0x{:08x}",
                self.root_pointer, other.root_pointer
            ));
        }
        for (i, (a, b)) in self.preset.iter().zip(other.preset).enumerate() {
            if *a != u32::MAX && b != u32::MAX && *a != b {
                out.push(format!("preset[{i}]:0x{a:08x}->0x{b:08x}"));
            }
        }
        out
    }
}

pub trait Transport {
    fn input(&mut self, command: u16, index: u16, length: usize) -> Result<Vec<u8>>;
    fn output(&mut self, command: u16, index: u16, data: &[u8]) -> Result<()>;
}

pub struct UsbTransport<'a> {
    handle: &'a DeviceHandle<GlobalContext>,
    timeout: Duration,
}

impl<'a> UsbTransport<'a> {
    pub fn new(handle: &'a DeviceHandle<GlobalContext>, timeout: Duration) -> Self {
        Self { handle, timeout }
    }
}

impl Transport for UsbTransport<'_> {
    fn input(&mut self, command: u16, index: u16, length: usize) -> Result<Vec<u8>> {
        ensure!(length <= MAX_CHUNK, "agent read exceeds EP0 packet");
        let mut bytes = [0_u8; MAX_CHUNK];
        let count = self
            .handle
            .read_control(
                0xc0,
                REQUEST,
                command,
                index,
                &mut bytes[..length],
                self.timeout,
            )
            .with_context(|| {
                format!(
                    "agent-loader EP0 read failed (command=0x{command:04x}, index={index}, length={length})"
                )
            })?;
        Ok(bytes[..count].to_vec())
    }

    fn output(&mut self, command: u16, index: u16, data: &[u8]) -> Result<()> {
        ensure!(data.len() <= MAX_CHUNK, "agent write exceeds EP0 packet");
        let count = self
            .handle
            .write_control(0x40, REQUEST, command, index, data, self.timeout)
            .with_context(|| {
                format!(
                    "agent-loader EP0 write failed (command=0x{command:04x}, index={index}, length={})",
                    data.len()
                )
            })?;
        ensure!(
            count == data.len(),
            "agent loader accepted {count} of {} bytes",
            data.len()
        );
        Ok(())
    }
}

pub struct Client<T> {
    transport: T,
}

impl<T: Transport> Client<T> {
    pub fn new(transport: T) -> Self {
        Self { transport }
    }

    fn exact_input(&mut self, command: u16, index: u16, length: usize) -> Result<Vec<u8>> {
        let bytes = self.transport.input(command, index, length)?;
        ensure!(
            bytes.len() == length,
            "agent loader returned {} of {length} bytes",
            bytes.len()
        );
        Ok(bytes)
    }

    pub fn info(&mut self) -> Result<Info> {
        let bytes = self.exact_input(INFO, 0, 32)?;
        ensure!(
            &bytes[..4] == b"TTL1" && le32(&bytes, 4)? == ABI,
            "loader ABI mismatch"
        );
        let info = Info {
            abi: le32(&bytes, 4)?,
            window_start: le32(&bytes, 8)?,
            window_end: le32(&bytes, 12)?,
            entry_offset: le32(&bytes, 16)?,
            max_chunk: le32(&bytes, 20)?,
            state_bytes: le32(&bytes, 24)?,
            features: le32(&bytes, 28)?,
        };
        ensure!(
            info.window_start == 0x2000_2400 && info.window_end == 0x2000_4000,
            "loader window differs from pinned ABI"
        );
        ensure!(
            info.entry_offset == ENTRY_OFFSET && info.max_chunk == MAX_CHUNK as u32,
            "loader bounds differ from pinned ABI"
        );
        Ok(info)
    }

    pub fn status(&mut self) -> Result<Status> {
        let b = self.exact_input(STATUS, 0, 48)?;
        ensure!(&b[..4] == b"ATS1", "agent status ABI mismatch");
        Ok(Status {
            state: le32(&b, 4)?,
            error: le32(&b, 8)?,
            image_length: le32(&b, 12)?,
            received: le32(&b, 16)?,
            expected_crc: le32(&b, 20)?,
            observed_crc: le32(&b, 24)?,
            generation: le32(&b, 28)?,
            agent_state: le32(&b, 32)?,
            heartbeat: le32(&b, 36)?,
            last_status: le32(&b, 40)?,
            last_fault: le32(&b, 44)?,
        })
    }

    pub fn upload(&mut self, image: &[u8]) -> Result<[u8; 32]> {
        self.info()?;
        validate_image(image)?;
        let crc = crc32fast::hash(image);
        let mut begin = Vec::with_capacity(16);
        begin.extend_from_slice(&MAGIC.to_le_bytes());
        begin.extend_from_slice(&(image.len() as u32).to_le_bytes());
        begin.extend_from_slice(&crc.to_le_bytes());
        begin.extend_from_slice(&ABI.to_le_bytes());
        self.transport.output(BEGIN, 0, &begin)?;
        for (packet, chunk) in image.chunks(MAX_CHUNK).enumerate() {
            self.transport
                .output(CHUNK, u16::try_from(packet)?, chunk)?;
        }
        self.transport.output(VERIFY, 0, &[])?;
        let status = self.status()?;
        ensure!(
            status.state == 2
                && status.error == 0
                && status.image_length as usize == image.len()
                && status.received as usize == image.len()
                && status.expected_crc == crc
                && status.observed_crc == crc,
            "agent verification failed: {status:?}"
        );
        Ok(Sha256::digest(image).into())
    }

    pub fn start(&mut self) -> Result<Status> {
        self.transport.output(START, 0, &CONFIRM.to_le_bytes())?;
        let status = self.status()?;
        ensure!(
            status.state == 3 && status.error == 0 && status.agent_state == 2,
            "agent did not become active: {status:?}"
        );
        Ok(status)
    }

    pub fn command(&mut self, command: u16, max_reply: usize) -> Result<Vec<u8>> {
        ensure!(max_reply <= MAX_CHUNK, "agent reply exceeds EP0 packet");
        self.transport.input(COMMAND, command, max_reply)
    }

    pub fn command_output(&mut self, command: u16, data: &[u8]) -> Result<()> {
        ensure!(
            data.len() <= MAX_CHUNK,
            "agent command payload exceeds EP0 packet"
        );
        let info = self.info()?;
        ensure!(
            info.features & FEATURE_COMMAND_OUT != 0,
            "installed loader does not support agent command OUT"
        );
        self.transport.output(COMMAND_OUT, command, data)
    }

    /// Send a command after the caller has already pinned `info().features`
    /// for one uninterrupted loader generation. This avoids an extra EP0 IN
    /// transaction for every chunk of a bounded streaming operation.
    pub fn command_output_after_v2_check(&mut self, command: u16, data: &[u8]) -> Result<()> {
        ensure!(
            data.len() <= MAX_CHUNK,
            "agent command payload exceeds EP0 packet"
        );
        self.transport.output(COMMAND_OUT, command, data)
    }

    fn reader_value(&mut self, selector: u16) -> Result<u32> {
        ensure!(selector < 15, "reader selector must be 0..14");
        let request = self.command(0x100 + selector, 16)?;
        ensure!(
            request.len() == 16
                && &request[..4] == b"RQP1"
                && le32(&request, 4)? == 1
                && le32(&request, 8)? as i32 == 16,
            "reader request was not published"
        );
        let request_id = le32(&request, 12)?;
        for _ in 0..100 {
            let result = self.command(0x110, 20)?;
            ensure!(
                result.len() == 20 && &result[..4] == b"RQR1" && le32(&result, 8)? == request_id,
                "reader result correlation mismatch"
            );
            match le32(&result, 4)? {
                1 | 2 => std::thread::sleep(Duration::from_millis(10)),
                3 => {
                    ensure!(
                        le32(&result, 12)? as i32 == 0 && le32(&result, 16)? <= 1,
                        "reader returned an error or non-boolean scalar"
                    );
                    return le32(&result, 16);
                }
                phase => anyhow::bail!("reader entered terminal phase {phase}"),
            }
        }
        anyhow::bail!("reader result did not complete within one second")
    }

    pub fn pulse_root_output(&mut self, selector: u16) -> Result<RootOutputPulseResult> {
        ensure!(selector < 15, "writable control selector must be 0..14");
        let original = self.reader_value(selector)?;
        let status = self.status()?;
        ensure!(
            status.state == 3 && status.error == 0,
            "reader agent is not active"
        );
        let arm = self.command(0x118, 12)?;
        ensure!(
            arm.len() == 12
                && &arm[..4] == b"RQA1"
                && le32(&arm, 4)? == status.generation
                && le32(&arm, 8)? == (status.generation ^ 0xa5c3_1f27),
            "reader write challenge mismatch"
        );
        let write = match self.command(0x120 + selector, 16) {
            Ok(reply) => reply,
            Err(error) => {
                let _ = self.command(0x130, 16);
                return Err(error).context("output write command failed; restore attempted");
            }
        };
        ensure!(
            write.len() == 16 && &write[..4] == b"RQW1",
            "reader write reply mismatch"
        );
        let write_status = le32(&write, 4)? as i32;
        let journaled = le32(&write, 8)?;
        let requested = le32(&write, 12)?;
        ensure!(
            journaled == original && requested == 1 - original,
            "reader write journal mismatch"
        );

        let applied_result = self.reader_value(selector);
        let restore = self.command(0x130, 16);
        let restored_result = self.reader_value(selector);
        let applied = applied_result.context("output write readback failed")?;
        let restore = restore.context("output restore command failed")?;
        ensure!(
            restore.len() == 16 && &restore[..4] == b"RQX1",
            "reader restore reply mismatch"
        );
        let restore_status = le32(&restore, 4)? as i32;
        ensure!(
            le32(&restore, 8)? == u32::from(selector) && le32(&restore, 12)? == original,
            "reader restore journal mismatch"
        );
        let restored = restored_result.context("output restore readback failed")?;
        ensure!(
            write_status >= 0
                && applied == requested
                && restore_status >= 0
                && restored == original,
            "output write/restore verification failed"
        );
        Ok(RootOutputPulseResult {
            selector,
            original,
            requested,
            write_status,
            applied,
            restore_status,
            restored,
        })
    }

    pub fn run_model_pulse(&mut self, image: &[u8]) -> Result<ModelPulseResult> {
        self.upload(image)?;
        let started = self.start()?;
        let result = (|| -> Result<ModelPulseResult> {
            let caps = self.command(1, 24)?;
            ensure!(
                caps.len() == 24
                    && &caps[..4] == b"P8W1"
                    && le32(&caps, 4)? == 0x2000d480
                    && le32(&caps, 8)? == 0x380,
                "model worker capability mismatch"
            );
            let challenge = self.command(0x150, 12)?;
            ensure!(
                challenge.len() == 12
                    && &challenge[..4] == b"MWA1"
                    && le32(&challenge, 4)? == started.generation
                    && le32(&challenge, 8)? == (started.generation ^ 0xa5c3_1f27),
                "model worker challenge mismatch"
            );
            let queued = self.command(0x151, 8)?;
            ensure!(
                queued.len() == 8 && &queued[..4] == b"MWQ1" && le32(&queued, 4)? == 0,
                "model worker was not queued"
            );
            let mut status = [0u32; 15];
            for _ in 0..150 {
                let wire = self.command(0x152, 64)?;
                ensure!(
                    wire.len() == 64 && &wire[..4] == b"MWS1",
                    "model worker status mismatch"
                );
                for (index, value) in status.iter_mut().enumerate() {
                    *value = le32(&wire, 4 + index * 4)?;
                }
                if status[1] == 4 || status[1] == 5 {
                    break;
                }
                std::thread::sleep(Duration::from_millis(20));
            }
            ensure!(
                status[1] == 4,
                "model worker did not complete: phase={}",
                status[1]
            );
            let value = ModelPulseResult {
                original_global: status[5],
                original_ordinal: status[6],
                bypass_global: status[8],
                applied_global: status[9],
                final_global: status[10],
                apply_status: status[13] as i32,
                restore_status: status[14] as i32,
            };
            ensure!(
                value.original_global != 0
                    && value.original_ordinal < 84
                    && value.bypass_global == 66
                    && value.applied_global == 66
                    && value.final_global == value.original_global
                    && value.apply_status >= 0
                    && value.restore_status >= 0,
                "model rollback verification failed: {value:?}"
            );
            Ok(value)
        })();
        match result {
            Ok(value) => {
                self.stop()?;
                Ok(value)
            }
            /* Do not issue loader STOP after an uncertain model-worker
             * failure. STOP clears the uploaded SRAM window even when the
             * worker command refuses teardown; a queued task could then jump
             * into erased or replacement bytes. Preserve the session for the
             * explicit status command and require an observed terminal phase
             * (or a device reboot) before teardown. */
            Err(error) => Err(error.context(
                "model-worker session retained for agent-model-status; do not upload another image until phase is terminal or the TT is rebooted",
            )),
        }
    }

    pub fn run_fx1_pulse(&mut self, image: &[u8]) -> Result<PulseResult> {
        self.upload(image)?;
        let started = self.start()?;
        let result = (|| -> Result<PulseResult> {
            let caps = self.command(1, 24)?;
            ensure!(
                (caps.len() == 16 || caps.len() == 24)
                    && (&caps[..4] == b"P8C1" || &caps[..4] == b"P8C2")
                    && le32(&caps, 4)? == ABI
                    && le32(&caps, 8)? == 0x240
                    && le32(&caps, 12)? == 64,
                "Phase 8 capability mismatch"
            );
            let challenge = self.command(19, 12)?;
            ensure!(
                challenge.len() == 12
                    && &challenge[..4] == b"CHL1"
                    && le32(&challenge, 4)? == started.generation
                    && le32(&challenge, 8)? == (started.generation ^ 0xa5c3_1f27),
                "Phase 8 challenge mismatch"
            );
            let wire = self.command(20, 32)?;
            ensure!(
                wire.len() == 32 && &wire[..4] == b"P8R2",
                "Phase 8 pulse reply mismatch"
            );
            let operation_status = le32(&wire, 4)?;
            let result = PulseResult {
                original: le32(&wire, 8)?,
                requested: le32(&wire, 12)?,
                set_status: le32(&wire, 16)? as i32,
                set_shadow: le32(&wire, 20)?,
                restore_status: le32(&wire, 24)? as i32,
                restored_shadow: le32(&wire, 28)?,
            };
            ensure!(
                operation_status == 0
                    && result.original <= 1
                    && result.requested == 1 - result.original
                    && result.set_status >= 0
                    && result.set_shadow == result.requested
                    && result.restore_status >= 0
                    && result.restored_shadow == result.original,
                "Phase 8 rollback verification failed: {result:?}"
            );
            Ok(result)
        })();
        let stopped = self.stop();
        match result {
            Ok(value) => {
                stopped?;
                Ok(value)
            }
            Err(error) => {
                stopped?;
                Err(error)
            }
        }
    }

    pub fn run_effect_group_disable(&mut self, image: &[u8]) -> Result<BooleanGroupResult> {
        self.upload(image)?;
        let started = self.start()?;
        let result = (|| -> Result<BooleanGroupResult> {
            let caps = self.command(1, 24)?;
            ensure!(
                caps.len() == 24
                    && &caps[..4] == b"P8C2"
                    && le32(&caps, 4)? == ABI
                    && le32(&caps, 8)? == 0x240
                    && le32(&caps, 12)? == 64
                    && le32(&caps, 16)? == 5
                    && le32(&caps, 20)? == 0x1f,
                "Phase 8 group capability mismatch"
            );
            let challenge = self.command(19, 12)?;
            ensure!(
                challenge.len() == 12
                    && &challenge[..4] == b"CHL1"
                    && le32(&challenge, 4)? == started.generation
                    && le32(&challenge, 8)? == (started.generation ^ 0xa5c3_1f27),
                "Phase 8 group challenge mismatch"
            );
            let wire = self.command(21, 36)?;
            ensure!(
                wire.len() == 36 && &wire[..4] == b"P8G1",
                "Phase 8 group reply mismatch"
            );
            let operation_status = le32(&wire, 4)?;
            ensure!(le32(&wire, 8)? == 5, "Phase 8 group count mismatch");
            let value = BooleanGroupResult {
                original_mask: le32(&wire, 12)?,
                set_verified_mask: le32(&wire, 16)?,
                restore_verified_mask: le32(&wire, 20)?,
                first_set_error: le32(&wire, 24)? as i32,
                first_restore_error: le32(&wire, 28)? as i32,
                ticks: le32(&wire, 32)?,
            };
            ensure!(
                operation_status == 0
                    && value.original_mask <= 0x1f
                    && value.set_verified_mask == 0x1f
                    && value.restore_verified_mask == 0x1f
                    && value.first_set_error == 0
                    && value.first_restore_error == 0
                    && value.ticks == 64,
                "Phase 8 group rollback verification failed: {value:?}"
            );
            Ok(value)
        })();
        let stopped = self.stop();
        match result {
            Ok(value) => {
                stopped?;
                Ok(value)
            }
            Err(error) => {
                stopped?;
                Err(error)
            }
        }
    }

    pub fn stop(&mut self) -> Result<Status> {
        self.transport.output(STOP, 0, &CONFIRM.to_le_bytes())?;
        let status = self.status()?;
        ensure!(
            status.state == 0 && status.error == 0 && status.agent_state == 0,
            "agent did not stop cleanly: {status:?}"
        );
        Ok(status)
    }

    pub fn run_noop_acceptance(&mut self, image: &[u8]) -> Result<([u8; 32], Status)> {
        let digest = self.upload(image)?;
        self.start()?;
        let caps = self.command(1, 16)?;
        ensure!(
            caps.len() == 16 && &caps[..4] == b"NOP1" && le32(&caps, 4)? == ABI,
            "no-op capabilities mismatch"
        );
        let first = self.command(2, 8)?;
        let second = self.command(2, 8)?;
        ensure!(
            &first[..4] == b"HBT1"
                && &second[..4] == b"HBT1"
                && le32(&second, 4)? == le32(&first, 4)?.wrapping_add(1),
            "no-op heartbeat did not advance"
        );
        Ok((digest, self.stop()?))
    }

    /// Exercise only volatile failure paths and finish in verified idle state.
    pub fn run_failure_acceptance(&mut self, image: &[u8]) -> Result<Status> {
        self.info()?;
        validate_image(image)?;
        let crc = crc32fast::hash(image);
        let mut begin = Vec::with_capacity(16);
        begin.extend_from_slice(&MAGIC.to_le_bytes());
        begin.extend_from_slice(&(image.len() as u32).to_le_bytes());
        begin.extend_from_slice(&(crc ^ 1).to_le_bytes());
        begin.extend_from_slice(&ABI.to_le_bytes());
        self.transport.output(BEGIN, 0, &begin)?;
        for (packet, chunk) in image.chunks(MAX_CHUNK).enumerate() {
            self.transport
                .output(CHUNK, u16::try_from(packet)?, chunk)?;
        }
        self.transport.output(VERIFY, 0, &[])?;
        let corrupt = self.status()?;
        ensure!(
            corrupt.state == 1 && corrupt.error == 3 && corrupt.observed_crc == crc,
            "corrupt upload did not fail closed: {corrupt:?}"
        );
        self.stop()?;

        begin[8..12].copy_from_slice(&crc.to_le_bytes());
        self.transport.output(BEGIN, 0, &begin)?;
        self.transport
            .output(CHUNK, 0, &image[..MAX_CHUNK.min(image.len())])?;
        let partial = self.status()?;
        ensure!(
            partial.state == 1
                && partial.error == 0
                && partial.received == MAX_CHUNK.min(image.len()) as u32,
            "partial upload state mismatch: {partial:?}"
        );
        self.stop()?;

        self.upload(image)?;
        self.start()?;
        ensure!(
            self.command(u16::MAX, 8)?.is_empty(),
            "rejecting agent command returned data"
        );
        let rejected = self.status()?;
        ensure!(
            rejected.state == 3 && rejected.error == 6 && rejected.last_status == 2,
            "agent command rejection was not contained: {rejected:?}"
        );
        self.stop()
    }

    pub fn run_readonly_discovery(&mut self, image: &[u8]) -> Result<DiscoverySnapshot> {
        self.upload(image)?;
        self.start()?;
        let snapshot = (|| -> Result<DiscoverySnapshot> {
            let caps = self.command(1, 16)?;
            ensure!(
                caps.len() == 16 && &caps[..4] == b"DSC1" && le32(&caps, 4)? == ABI,
                "discovery capabilities mismatch"
            );
            let effects_wire = self.command(10, 16)?;
            ensure!(
                effects_wire.len() == 16
                    && &effects_wire[..4] == b"FXR2"
                    && effects_wire[9..12] == [0; 3],
                "effect snapshot mismatch"
            );
            let mut effects = [0_u8; 12];
            effects.copy_from_slice(&effects_wire[4..]);
            let i2s_wire = self.command(11, 56)?;
            ensure!(
                i2s_wire.len() == 56 && &i2s_wire[..4] == b"I2S3" && le32(&i2s_wire, 4)? == 12,
                "I2S snapshot mismatch"
            );
            let mut i2s = [0_u32; 12];
            for (i, v) in i2s.iter_mut().enumerate() {
                *v = le32(&i2s_wire, 8 + i * 4)?;
            }
            let playback_wire = self.command(12, 48)?;
            let capture_wire = self.command(13, 48)?;
            let playback_ring = decode_ring(&playback_wire, 0)?;
            let capture_ring = decode_ring(&capture_wire, 1)?;
            let controls = self.command(14, 32)?;
            ensure!(
                controls.len() == 32
                    && &controls[..4] == b"CTL1"
                    && le32(&controls, 4)? == 5
                    && controls[8..28]
                        == [
                            0x99, 3, 2, 1, 0x9a, 3, 5, 1, 0x9b, 3, 6, 1, 0x61, 2, 7, 1, 0x5f, 2, 3,
                            2
                        ],
                "priority-control catalog mismatch"
            );
            let root_pointer = le32(&controls, 28)?;
            let tx = self.command(15, 36)?;
            ensure!(
                tx.len() == 36 && &tx[..4] == b"DTX2",
                "DSP TX snapshot mismatch"
            );
            let mut dsp_tx = [0_u32; 8];
            for (i, v) in dsp_tx.iter_mut().enumerate() {
                *v = le32(&tx, 4 + i * 4)?;
            }
            let preset_wire = self.command(16, 16)?;
            ensure!(
                preset_wire.len() == 16 && &preset_wire[..4] == b"PST1",
                "preset snapshot mismatch"
            );
            let preset = [
                le32(&preset_wire, 4)?,
                le32(&preset_wire, 8)?,
                le32(&preset_wire, 12)?,
            ];
            Ok(DiscoverySnapshot {
                effects,
                i2s,
                playback_ring,
                capture_ring,
                root_pointer,
                dsp_tx,
                preset,
            })
        })();
        let stopped = self.stop();
        match snapshot {
            Ok(value) => {
                stopped?;
                Ok(value)
            }
            Err(error) => {
                stopped?;
                Err(error)
            }
        }
    }
}

fn decode_ring(bytes: &[u8], expected: u32) -> Result<[u32; 10]> {
    ensure!(
        bytes.len() == 48 && &bytes[..4] == b"RNG2" && le32(bytes, 4)? == expected,
        "audio-ring snapshot mismatch"
    );
    let mut values = [0_u32; 10];
    for (i, v) in values.iter_mut().enumerate() {
        *v = le32(bytes, 8 + i * 4)?;
    }
    Ok(values)
}

fn validate_image(image: &[u8]) -> Result<()> {
    ensure!(
        image.len() >= 34 && image.len() <= 0x1c00,
        "agent image length outside fixed window"
    );
    ensure!(
        le32(image, 0)? == MAGIC && le32(image, 4)? == ABI,
        "agent image magic/ABI mismatch"
    );
    ensure!(
        le32(image, 8)? as usize == image.len() && le32(image, 12)? == ENTRY_OFFSET,
        "agent image length/entry mismatch"
    );
    ensure!(
        image[20..32].iter().all(|byte| *byte == 0),
        "agent reserved header bytes nonzero"
    );
    Ok(())
}

fn le32(bytes: &[u8], offset: usize) -> Result<u32> {
    Ok(u32::from_le_bytes(
        bytes
            .get(offset..offset + 4)
            .context("truncated agent record")?
            .try_into()?,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::VecDeque;

    #[derive(Default)]
    struct Mock {
        inputs: VecDeque<(u16, u16, usize, Vec<u8>)>,
        outputs: Vec<(u16, u16, Vec<u8>)>,
    }
    impl Transport for Mock {
        fn input(&mut self, c: u16, i: u16, n: usize) -> Result<Vec<u8>> {
            let expected = self.inputs.pop_front().context("unexpected input")?;
            ensure!(
                (c, i, n) == (expected.0, expected.1, expected.2),
                "input mismatch"
            );
            Ok(expected.3)
        }
        fn output(&mut self, c: u16, i: u16, d: &[u8]) -> Result<()> {
            self.outputs.push((c, i, d.to_vec()));
            Ok(())
        }
    }

    fn info() -> Vec<u8> {
        info_with_features(0)
    }

    fn info_with_features(features: u32) -> Vec<u8> {
        let mut b = b"TTL1".to_vec();
        for v in [1_u32, 0x20002400, 0x20004000, 32, 64, 56, features] {
            b.extend(v.to_le_bytes());
        }
        b
    }
    fn status(state: u32, len: u32, crc: u32, agent: u32) -> Vec<u8> {
        let mut b = b"ATS1".to_vec();
        for v in [state, 0, len, len, crc, crc, 1, agent, 1, 0, 0] {
            b.extend(v.to_le_bytes());
        }
        b
    }
    fn image() -> Vec<u8> {
        let mut b = vec![0u8; 96];
        b[0..4].copy_from_slice(&MAGIC.to_le_bytes());
        b[4..8].copy_from_slice(&ABI.to_le_bytes());
        b[8..12].copy_from_slice(&96u32.to_le_bytes());
        b[12..16].copy_from_slice(&32u32.to_le_bytes());
        b
    }

    fn pulse_reply(original: u32) -> Vec<u8> {
        let requested = 1 - original;
        let mut b = b"P8R2".to_vec();
        for v in [0, original, requested, 0, requested, 0, original] {
            b.extend(v.to_le_bytes());
        }
        b
    }

    fn group_reply(original_mask: u32) -> Vec<u8> {
        let mut b = b"P8G1".to_vec();
        for v in [0, 5, original_mask, 0x1f, 0x1f, 0, 0, 64] {
            b.extend(v.to_le_bytes());
        }
        b
    }

    fn model_status(phase: u32, original: u32, applied: u32, final_model: u32) -> Vec<u8> {
        let mut b = b"MWS1".to_vec();
        for v in [
            1,
            phase,
            13,
            0x100044a8,
            0x00315030,
            original,
            57,
            64,
            66,
            applied,
            final_model,
            0,
            13,
            0,
            0,
        ] {
            b.extend(v.to_le_bytes());
        }
        b
    }

    fn model_pulse_mock(terminal: Vec<u8>, include_stop_status: bool) -> Mock {
        let image = image();
        let crc = crc32fast::hash(&image);
        let mut caps = b"P8W1".to_vec();
        for v in [0x2000d480_u32, 0x380, 0x100044a8, 0x00315030, 1] {
            caps.extend(v.to_le_bytes());
        }
        let mut challenge = b"MWA1".to_vec();
        challenge.extend(1_u32.to_le_bytes());
        challenge.extend((1_u32 ^ 0xa5c3_1f27).to_le_bytes());
        let mut queued = b"MWQ1".to_vec();
        queued.extend(0_u32.to_le_bytes());
        let mut inputs = VecDeque::from([
            (INFO, 0, 32, info()),
            (STATUS, 0, 48, status(2, 96, crc, 0)),
            (STATUS, 0, 48, status(3, 96, crc, 2)),
            (COMMAND, 1, 24, caps),
            (COMMAND, 0x150, 12, challenge),
            (COMMAND, 0x151, 8, queued),
            (COMMAND, 0x152, 64, terminal),
        ]);
        if include_stop_status {
            inputs.push_back((STATUS, 0, 48, status(0, 96, crc, 0)));
        }
        Mock {
            inputs,
            outputs: vec![],
        }
    }

    #[test]
    fn upload_is_sequential_and_status_verified() {
        let image = image();
        let crc = crc32fast::hash(&image);
        let mock = Mock {
            inputs: VecDeque::from([
                (INFO, 0, 32, info()),
                (STATUS, 0, 48, status(2, 96, crc, 0)),
            ]),
            outputs: vec![],
        };
        let mut client = Client::new(mock);
        client.upload(&image).unwrap();
        assert_eq!(
            client
                .transport
                .outputs
                .iter()
                .map(|x| (x.0, x.1, x.2.len()))
                .collect::<Vec<_>>(),
            [
                (BEGIN, 0, 16),
                (CHUNK, 0, 64),
                (CHUNK, 1, 32),
                (VERIFY, 0, 0)
            ]
        );
    }

    #[test]
    fn command_output_requires_advertised_v2_feature() {
        let mock = Mock {
            inputs: VecDeque::from([(INFO, 0, 32, info_with_features(FEATURE_COMMAND_OUT))]),
            outputs: vec![],
        };
        let mut client = Client::new(mock);
        client.command_output(0x234, b"payload").unwrap();
        assert_eq!(
            client.transport.outputs,
            [(COMMAND_OUT, 0x234, b"payload".to_vec())]
        );

        let mock = Mock {
            inputs: VecDeque::from([(INFO, 0, 32, info())]),
            outputs: vec![],
        };
        let mut client = Client::new(mock);
        assert!(client.command_output(0x234, b"payload").is_err());
        assert!(client.transport.outputs.is_empty());
    }

    #[test]
    fn fx1_pulse_requires_challenge_and_stops_after_verified_rollback() {
        let image = image();
        let crc = crc32fast::hash(&image);
        let mut caps = b"P8C1".to_vec();
        for v in [ABI, 0x240, 64] {
            caps.extend(v.to_le_bytes());
        }
        let mut challenge = b"CHL1".to_vec();
        challenge.extend(1_u32.to_le_bytes());
        challenge.extend((1_u32 ^ 0xa5c3_1f27).to_le_bytes());
        let mock = Mock {
            inputs: VecDeque::from([
                (INFO, 0, 32, info()),
                (STATUS, 0, 48, status(2, 96, crc, 0)),
                (STATUS, 0, 48, status(3, 96, crc, 2)),
                (COMMAND, 1, 24, caps),
                (COMMAND, 19, 12, challenge),
                (COMMAND, 20, 32, pulse_reply(0)),
                (STATUS, 0, 48, status(0, 96, crc, 0)),
            ]),
            outputs: vec![],
        };
        let mut client = Client::new(mock);
        assert_eq!(
            client.run_fx1_pulse(&image).unwrap(),
            PulseResult {
                original: 0,
                requested: 1,
                set_status: 0,
                set_shadow: 1,
                restore_status: 0,
                restored_shadow: 0,
            }
        );
        assert!(client.transport.inputs.is_empty());
        assert_eq!(client.transport.outputs.last().unwrap().0, STOP);
    }

    #[test]
    fn fx1_pulse_stops_when_challenge_is_wrong() {
        let image = image();
        let crc = crc32fast::hash(&image);
        let mut caps = b"P8C1".to_vec();
        for v in [ABI, 0x240, 64] {
            caps.extend(v.to_le_bytes());
        }
        let mock = Mock {
            inputs: VecDeque::from([
                (INFO, 0, 32, info()),
                (STATUS, 0, 48, status(2, 96, crc, 0)),
                (STATUS, 0, 48, status(3, 96, crc, 2)),
                (COMMAND, 1, 24, caps),
                (COMMAND, 19, 12, b"bad challenge".to_vec()),
                (STATUS, 0, 48, status(0, 96, crc, 0)),
            ]),
            outputs: vec![],
        };
        let mut client = Client::new(mock);
        assert!(client.run_fx1_pulse(&image).is_err());
        assert!(client.transport.inputs.is_empty());
        assert_eq!(client.transport.outputs.last().unwrap().0, STOP);
    }

    #[test]
    fn model_pulse_stops_only_after_verified_rollback() {
        let mock = model_pulse_mock(model_status(4, 59, 66, 59), true);
        let mut client = Client::new(mock);
        let result = client.run_model_pulse(&image()).unwrap();
        assert_eq!(result.original_global, 59);
        assert_eq!(result.final_global, 59);
        assert!(client.transport.inputs.is_empty());
        assert_eq!(client.transport.outputs.last().unwrap().0, STOP);
    }

    #[test]
    fn model_pulse_retains_image_after_worker_failure() {
        let mock = model_pulse_mock(model_status(5, 59, 59, 59), false);
        let mut client = Client::new(mock);
        let error = client.run_model_pulse(&image()).unwrap_err().to_string();
        assert!(error.contains("session retained"));
        assert!(client.transport.inputs.is_empty());
        assert!(
            client
                .transport
                .outputs
                .iter()
                .all(|output| output.0 != STOP)
        );
    }

    #[test]
    fn effect_group_requires_challenge_and_full_reverse_rollback() {
        let image = image();
        let crc = crc32fast::hash(&image);
        let mut caps = b"P8C2".to_vec();
        for v in [ABI, 0x240, 64, 5, 0x1f] {
            caps.extend(v.to_le_bytes());
        }
        let mut challenge = b"CHL1".to_vec();
        challenge.extend(1_u32.to_le_bytes());
        challenge.extend((1_u32 ^ 0xa5c3_1f27).to_le_bytes());
        let mock = Mock {
            inputs: VecDeque::from([
                (INFO, 0, 32, info()),
                (STATUS, 0, 48, status(2, 96, crc, 0)),
                (STATUS, 0, 48, status(3, 96, crc, 2)),
                (COMMAND, 1, 24, caps),
                (COMMAND, 19, 12, challenge),
                (COMMAND, 21, 36, group_reply(0x0d)),
                (STATUS, 0, 48, status(0, 96, crc, 0)),
            ]),
            outputs: vec![],
        };
        let mut client = Client::new(mock);
        assert_eq!(
            client.run_effect_group_disable(&image).unwrap(),
            BooleanGroupResult {
                original_mask: 0x0d,
                set_verified_mask: 0x1f,
                restore_verified_mask: 0x1f,
                first_set_error: 0,
                first_restore_error: 0,
                ticks: 64,
            }
        );
        assert!(client.transport.inputs.is_empty());
        assert_eq!(client.transport.outputs.last().unwrap().0, STOP);
    }

    #[test]
    fn image_policy_rejects_noncanonical_headers() {
        let mut b = image();
        b[20] = 1;
        assert!(validate_image(&b).is_err());
        let mut b = image();
        b[12] = 31;
        assert!(validate_image(&b).is_err());
        let mut b = image();
        b[8] = 95;
        assert!(validate_image(&b).is_err());
    }

    #[test]
    fn discovery_file_round_trip_and_diff_are_exact() {
        let first = DiscoverySnapshot {
            effects: [1; 12],
            i2s: [2; 12],
            playback_ring: [3; 10],
            capture_ring: [4; 10],
            root_pointer: 5,
            dsp_tx: [6; 8],
            preset: [7, 8, 9],
        };
        let encoded = first.encode();
        assert_eq!(encoded.len(), 200);
        assert_eq!(DiscoverySnapshot::decode(&encoded).unwrap(), first);
        let mut second = first.clone();
        second.effects[4] = 9;
        second.i2s[2] = 10;
        second.root_pointer = 11;
        second.preset[0] = 12;
        assert_eq!(
            first.differences(&second),
            [
                "effects[4]:0x01->0x09",
                "i2s[2]:0x00000002->0x0000000a",
                "root_pointer:0x00000005->0x0000000b",
                "preset[0]:0x00000007->0x0000000c"
            ]
        );
        let mut corrupt = encoded;
        corrupt[20] ^= 1;
        assert!(DiscoverySnapshot::decode(&corrupt).is_err());
    }
}
