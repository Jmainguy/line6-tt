//! Fixed callback-table words. Values are never treated as callable pointers.
use anyhow::{Result, ensure};

pub const WORDS: u16 = 17;

pub fn decode(wire: &[u8], expected: u16) -> Result<u32> {
    ensure!(expected < WORDS, "callback index outside fixed policy");
    ensure!(wire.len() == 12, "callback response must be 12 bytes");
    ensure!(&wire[..4] == b"CBR1", "callback diagnostic ABI mismatch");
    ensure!(
        u32::from_le_bytes(wire[4..8].try_into().unwrap()) == u32::from(expected),
        "callback response index mismatch"
    );
    let value = u32::from_le_bytes(wire[8..12].try_into().unwrap());
    ensure!(
        expected != 0 || value <= 255,
        "callback count is not a byte"
    );
    Ok(value)
}

pub fn acquire(mut fetch: impl FnMut(u16) -> Result<Vec<u8>>) -> Result<Vec<u8>> {
    let mut bytes = Vec::with_capacity(68);
    // Read all fixed slots even if count is corrupt. Count never controls a
    // read address, allocation or number of USB requests.
    for index in 0..WORDS {
        bytes.extend_from_slice(&decode(&fetch(index)?, index)?.to_le_bytes());
    }
    Ok(bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn response(index: u16, value: u32) -> Vec<u8> {
        [
            b"CBR1".as_slice(),
            &u32::from(index).to_le_bytes(),
            &value.to_le_bytes(),
        ]
        .concat()
    }
    #[test]
    fn count_never_controls_fixed_acquisition() {
        for count in [0, 1, 8, 9, 255] {
            let mut next = 0;
            let bytes = acquire(|index| {
                assert_eq!(index, next);
                next += 1;
                Ok(response(index, if index == 0 { count } else { 0xdeadbeef }))
            })
            .unwrap();
            assert_eq!(next, WORDS);
            assert_eq!(bytes.len(), 68);
            assert_eq!(&bytes[..4], &count.to_le_bytes());
            for value in bytes[4..].chunks_exact(4) {
                assert_eq!(value, &0xdeadbeefu32.to_le_bytes());
            }
        }
    }
    #[test]
    fn malformed_and_transport_fail_without_retry() {
        for bad_index in [0, 8, 16] {
            for fault in 0..5 {
                let mut calls = 0;
                assert!(
                    acquire(|index| {
                        calls += 1;
                        let mut wire = response(index, 1);
                        if index == bad_index {
                            match fault {
                                0 => anyhow::bail!("transport failed"),
                                1 => {
                                    wire.pop();
                                }
                                2 => wire.push(0),
                                3 => wire[0] = 0,
                                _ => wire[4] ^= 1,
                            }
                        }
                        Ok(wire)
                    })
                    .is_err()
                );
                assert_eq!(calls, bad_index + 1);
            }
        }
        assert!(decode(&[], 0).is_err());
        assert!(decode(&response(17, 0), 17).is_err());
        assert!(decode(&response(0, 256), 0).is_err());
    }
}
