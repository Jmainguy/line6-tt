use std::{fs, path::Path, thread, time::Duration};

use anyhow::{Context, Result, ensure};
use rusb::{DeviceHandle, GlobalContext};
use sha2::{Digest, Sha256};

pub const REQUEST: u8 = 0x69;
pub const PACKET_SIZE: usize = 64;
pub const BODY_SIZE: usize = 48;
pub const PRIMARY_BASE: u32 = 0x1000_8ee0;
pub const PRIMARY_LENGTH: usize = 56_380;
pub const SECONDARY_BASE: u32 = 0x1401_0000;
pub const SECONDARY_LENGTH: usize = 118_788;
pub const BLOCK_COUNT: u16 = 3_650;
const SNAPSHOT_MAGIC: &[u8; 4] = b"TTS1";

pub mod command {
    pub const PING: u16 = 1;
    pub const GET_CAPABILITIES: u16 = 2;
    pub const GET_FIRMWARE_INFO: u16 = 3;
    pub const GET_HEALTH: u16 = 4;
    pub const READ_ALLOWED_MEMORY: u16 = 5;
    pub const RESET_MONITOR: u16 = 6;
    pub const RESET_DEVICE: u16 = 7;
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Response {
    pub command: u8,
    pub status: u8,
    pub flags: u8,
    pub sequence: u16,
    pub body: Vec<u8>,
}

impl Response {
    pub fn decode(packet: &[u8]) -> Result<Self> {
        ensure!(
            (16..=PACKET_SIZE).contains(&packet.len()),
            "monitor response length is outside 16..64"
        );
        ensure!(&packet[..4] == b"TTM1", "monitor response magic mismatch");
        ensure!(
            packet[4] == 1,
            "unsupported monitor protocol version {}",
            packet[4]
        );
        let body_length = usize::from(u16::from_le_bytes([packet[10], packet[11]]));
        ensure!(
            12 + body_length + 4 == packet.len(),
            "monitor body length does not match packet"
        );
        let stored = u32::from_le_bytes(packet[packet.len() - 4..].try_into()?);
        ensure!(
            crc32fast::hash(&packet[..packet.len() - 4]) == stored,
            "monitor response CRC mismatch"
        );
        Ok(Self {
            command: packet[5],
            status: packet[6],
            flags: packet[7],
            sequence: u16::from_le_bytes([packet[8], packet[9]]),
            body: packet[12..12 + body_length].to_vec(),
        })
    }
}

pub trait Transport {
    fn input(&mut self, command: u16, sequence: u16) -> Result<Vec<u8>>;
    fn reset_device(&mut self) -> Result<()>;
}

pub struct UsbTransport<'a> {
    pub handle: &'a DeviceHandle<GlobalContext>,
    pub timeout: Duration,
}

impl Transport for UsbTransport<'_> {
    fn input(&mut self, command: u16, sequence: u16) -> Result<Vec<u8>> {
        let mut packet = [0_u8; PACKET_SIZE];
        let count = self
            .handle
            .read_control(0xc0, REQUEST, command, sequence, &mut packet, self.timeout)
            .context("monitor EP0 read failed")?;
        ensure!(
            count <= PACKET_SIZE,
            "monitor returned an oversized response"
        );
        Ok(packet[..count].to_vec())
    }

    fn reset_device(&mut self) -> Result<()> {
        let count = self
            .handle
            .write_control(
                0x40,
                REQUEST,
                command::RESET_DEVICE,
                0x5253,
                &[],
                self.timeout,
            )
            .context("confirmed monitor reset request failed before disconnect")?;
        ensure!(count == 0, "reset request unexpectedly transferred data");
        Ok(())
    }
}

pub struct Client<T> {
    transport: T,
    transcript: Vec<String>,
}

impl<T: Transport> Client<T> {
    pub fn new(transport: T) -> Self {
        Self {
            transport,
            transcript: Vec::new(),
        }
    }

    pub fn exchange(&mut self, command: u16, sequence: u16) -> Result<Response> {
        ensure!(
            command <= u16::from(u8::MAX),
            "monitor command is outside v1 range"
        );
        let raw = self.transport.input(command, sequence)?;
        self.transcript.push(format!(
            "direction=in request=0x69 command={} sequence={} bytes={} raw={}",
            command,
            sequence,
            raw.len(),
            hex(&raw)
        ));
        let response = Response::decode(&raw)?;
        ensure!(
            response.command == command as u8,
            "stale monitor command response"
        );
        ensure!(
            response.sequence == sequence,
            "stale monitor sequence response"
        );
        ensure!(
            response.status == 0,
            "monitor device status {}",
            response.status
        );
        Ok(response)
    }

    pub fn ping(&mut self, sequence: u16) -> Result<()> {
        ensure!(
            self.exchange(command::PING, sequence)?.body == b"PING",
            "monitor ping payload mismatch"
        );
        Ok(())
    }

    pub fn capabilities(&mut self) -> Result<(u32, u16, u16, u32)> {
        let body = self.exchange(command::GET_CAPABILITIES, 0)?.body;
        ensure!(
            body.len() == 12,
            "capabilities payload has unexpected length"
        );
        Ok((
            le32(&body, 0)?,
            le16(&body, 4)?,
            le16(&body, 6)?,
            le32(&body, 8)?,
        ))
    }

    pub fn firmware_info(&mut self) -> Result<[u32; 5]> {
        let body = self.exchange(command::GET_FIRMWARE_INFO, 0)?.body;
        ensure!(
            body.len() == 20,
            "firmware-info payload has unexpected length"
        );
        Ok([
            le32(&body, 0)?,
            le32(&body, 4)?,
            le32(&body, 8)?,
            le32(&body, 12)?,
            le32(&body, 16)?,
        ])
    }

    pub fn health(&mut self, sequence: u16) -> Result<[u32; 4]> {
        let body = self.exchange(command::GET_HEALTH, sequence)?.body;
        ensure!(body.len() == 16, "health payload has unexpected length");
        Ok([
            le32(&body, 0)?,
            le32(&body, 4)?,
            le32(&body, 8)?,
            le32(&body, 12)?,
        ])
    }

    fn block(&mut self, index: u16) -> Result<Vec<u8>> {
        Ok(self.exchange(command::READ_ALLOWED_MEMORY, index)?.body)
    }

    pub fn read(&mut self, address: u32, length: usize) -> Result<Vec<u8>> {
        ensure!(length != 0, "monitor read length must be nonzero");
        let logical = logical_offset(address)?;
        let end = logical
            .checked_add(length)
            .context("monitor read range overflow")?;
        ensure!(
            end <= PRIMARY_LENGTH + SECONDARY_LENGTH,
            "monitor read exceeds allowed firmware ranges"
        );
        if address < SECONDARY_BASE {
            ensure!(
                end <= PRIMARY_LENGTH,
                "monitor read cannot cross the unmapped physical gap"
            );
        }
        let first_block = logical / BODY_SIZE;
        let last_block = (end - 1) / BODY_SIZE;
        let mut joined = Vec::new();
        for block in first_block..=last_block {
            joined.extend_from_slice(
                &self.block(u16::try_from(block).context("block index overflow")?)?,
            );
        }
        let start = logical % BODY_SIZE;
        ensure!(
            start + length <= joined.len(),
            "monitor returned a short memory range"
        );
        Ok(joined[start..start + length].to_vec())
    }

    pub fn snapshot(&mut self) -> Result<Snapshot> {
        let mut data = Vec::with_capacity(PRIMARY_LENGTH + SECONDARY_LENGTH);
        for block in 0..BLOCK_COUNT {
            data.extend_from_slice(&self.block(block)?);
        }
        data.truncate(PRIMARY_LENGTH + SECONDARY_LENGTH);
        ensure!(
            data.len() == PRIMARY_LENGTH + SECONDARY_LENGTH,
            "monitor snapshot is short"
        );
        Snapshot::from_data(data)
    }

    pub fn reset_monitor(&mut self) -> Result<()> {
        self.exchange(command::RESET_MONITOR, 0).map(|_| ())
    }

    pub fn reset_device(&mut self) -> Result<()> {
        self.transcript
            .push("direction=out request=0x69 command=7 confirmation=0x5253 bytes=0".to_owned());
        self.transport.reset_device()
    }

    pub fn write_transcript(&self, path: &Path) -> Result<()> {
        fs::write(path, self.transcript.join("\n") + "\n")
            .with_context(|| format!("write monitor transcript {}", path.display()))
    }

    pub fn watch_health(&mut self, count: usize, interval: Duration) -> Result<Vec<[u32; 4]>> {
        ensure!(count != 0, "watch count must be nonzero");
        let mut result = Vec::with_capacity(count);
        for index in 0..count {
            result.push(
                self.health(u16::try_from(index).context("watch count exceeds sequence range")?)?,
            );
            if index + 1 != count {
                thread::sleep(interval);
            }
        }
        Ok(result)
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Snapshot {
    pub data: Vec<u8>,
    pub primary_sha256: [u8; 32],
    pub secondary_sha256: [u8; 32],
}

impl Snapshot {
    pub fn from_data(data: Vec<u8>) -> Result<Self> {
        ensure!(
            data.len() == PRIMARY_LENGTH + SECONDARY_LENGTH,
            "snapshot data has wrong length"
        );
        let primary_sha256 = Sha256::digest(&data[..PRIMARY_LENGTH]).into();
        let secondary_sha256 = Sha256::digest(&data[PRIMARY_LENGTH..]).into();
        Ok(Self {
            data,
            primary_sha256,
            secondary_sha256,
        })
    }

    pub fn encode(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(80 + self.data.len());
        out.extend_from_slice(SNAPSHOT_MAGIC);
        out.extend_from_slice(&1_u32.to_le_bytes());
        out.extend_from_slice(&(PRIMARY_LENGTH as u32).to_le_bytes());
        out.extend_from_slice(&(SECONDARY_LENGTH as u32).to_le_bytes());
        out.extend_from_slice(&self.primary_sha256);
        out.extend_from_slice(&self.secondary_sha256);
        out.extend_from_slice(&self.data);
        out
    }

    pub fn decode(raw: &[u8]) -> Result<Self> {
        ensure!(
            raw.len() == 80 + PRIMARY_LENGTH + SECONDARY_LENGTH,
            "snapshot file length mismatch"
        );
        ensure!(
            &raw[..4] == SNAPSHOT_MAGIC && le32(raw, 4)? == 1,
            "unsupported snapshot format"
        );
        ensure!(
            le32(raw, 8)? as usize == PRIMARY_LENGTH && le32(raw, 12)? as usize == SECONDARY_LENGTH,
            "snapshot range lengths mismatch"
        );
        let snapshot = Self::from_data(raw[80..].to_vec())?;
        ensure!(
            raw[16..48] == snapshot.primary_sha256 && raw[48..80] == snapshot.secondary_sha256,
            "snapshot SHA-256 mismatch"
        );
        Ok(snapshot)
    }

    pub fn write(&self, path: &Path) -> Result<()> {
        fs::write(path, self.encode()).with_context(|| format!("write snapshot {}", path.display()))
    }

    pub fn read(path: &Path) -> Result<Self> {
        Self::decode(&fs::read(path).with_context(|| format!("read snapshot {}", path.display()))?)
    }

    pub fn diff(&self, other: &Self) -> Vec<(u32, u8, u8)> {
        self.data
            .iter()
            .zip(&other.data)
            .enumerate()
            .filter(|(_, (left, right))| left != right)
            .map(|(index, (&left, &right))| {
                let address = if index < PRIMARY_LENGTH {
                    PRIMARY_BASE + index as u32
                } else {
                    SECONDARY_BASE + (index - PRIMARY_LENGTH) as u32
                };
                (address, left, right)
            })
            .collect()
    }
}

fn logical_offset(address: u32) -> Result<usize> {
    if (PRIMARY_BASE..PRIMARY_BASE + PRIMARY_LENGTH as u32).contains(&address) {
        return Ok((address - PRIMARY_BASE) as usize);
    }
    if (SECONDARY_BASE..SECONDARY_BASE + SECONDARY_LENGTH as u32).contains(&address) {
        return Ok(PRIMARY_LENGTH + (address - SECONDARY_BASE) as usize);
    }
    anyhow::bail!("address 0x{address:08x} is outside monitor allowlist")
}

fn le16(data: &[u8], offset: usize) -> Result<u16> {
    Ok(u16::from_le_bytes(
        data.get(offset..offset + 2)
            .context("truncated u16")?
            .try_into()?,
    ))
}

fn le32(data: &[u8], offset: usize) -> Result<u32> {
    Ok(u32::from_le_bytes(
        data.get(offset..offset + 4)
            .context("truncated u32")?
            .try_into()?,
    ))
}

fn hex(data: &[u8]) -> String {
    data.iter().map(|byte| format!("{byte:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::VecDeque;

    struct Mock {
        replies: VecDeque<Result<Vec<u8>>>,
        reset: Result<()>,
    }
    impl Transport for Mock {
        fn input(&mut self, _: u16, _: u16) -> Result<Vec<u8>> {
            self.replies.pop_front().context("mock timeout")?
        }
        fn reset_device(&mut self) -> Result<()> {
            self.reset
                .as_ref()
                .map(|_| ())
                .map_err(|e| anyhow::anyhow!("{e}"))
        }
    }

    fn vector(hex: &str) -> Vec<u8> {
        (0..hex.len())
            .step_by(2)
            .map(|i| u8::from_str_radix(&hex[i..i + 2], 16).unwrap())
            .collect()
    }
    fn client(reply: Result<Vec<u8>>) -> Client<Mock> {
        Client::new(Mock {
            replies: VecDeque::from([reply]),
            reset: Ok(()),
        })
    }

    #[test]
    fn decodes_pinned_ping_and_records_transcript() {
        let mut client = client(Ok(vector("54544d31010100002a00040050494e47955d9243")));
        client.ping(42).unwrap();
        assert!(client.transcript[0].contains("sequence=42"));
    }

    #[test]
    fn rejects_fragment_timeout_stale_crc_oversize_and_device_error() {
        let good = vector("54544d31010100002a00040050494e47955d9243");
        assert!(client(Ok(good[..10].to_vec())).ping(42).is_err());
        assert!(client(Err(anyhow::anyhow!("timeout"))).ping(42).is_err());
        assert!(client(Ok(good.clone())).ping(41).is_err());
        let mut bad_crc = good.clone();
        bad_crc[12] ^= 1;
        assert!(client(Ok(bad_crc)).ping(42).is_err());
        assert!(client(Ok(vec![0; 65])).ping(42).is_err());
        let mut device = good;
        device[6] = 5;
        let crc = crc32fast::hash(&device[..16]);
        device[16..].copy_from_slice(&crc.to_le_bytes());
        assert!(client(Ok(device)).ping(42).is_err());
    }

    #[test]
    fn snapshots_round_trip_and_diff_addresses_skip_physical_gap() {
        let mut data = vec![0; PRIMARY_LENGTH + SECONDARY_LENGTH];
        let first = Snapshot::from_data(data.clone()).unwrap();
        data[PRIMARY_LENGTH] = 9;
        let second = Snapshot::from_data(data).unwrap();
        let encoded = second.encode();
        assert_eq!(Snapshot::decode(&encoded).unwrap(), second);
        assert_eq!(first.diff(&second), vec![(SECONDARY_BASE, 0, 9)]);
        let mut corrupt = encoded;
        corrupt[100] ^= 1;
        assert!(Snapshot::decode(&corrupt).is_err());
    }

    #[test]
    fn read_policy_rejects_gap_and_overrun_before_transport() {
        let mut client = Client::new(Mock {
            replies: VecDeque::new(),
            reset: Ok(()),
        });
        assert!(client.read(0x1002_0000, 1).is_err());
        assert!(
            client
                .read(SECONDARY_BASE + SECONDARY_LENGTH as u32 - 1, 2)
                .is_err()
        );
        assert!(client.read(PRIMARY_BASE, 0).is_err());
    }
}
