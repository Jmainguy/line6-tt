//! Fixed service SRAM acquisition. Numeric words are not trusted pointers.
use anyhow::{Result, ensure};

pub const WORDS: u16 = 601;
pub const BYTES: usize = 2404;

pub fn decode(wire: &[u8], expected: u16) -> Result<&[u8]> {
    ensure!(expected < WORDS, "service word outside policy");
    ensure!(wire.len() == 12, "service response must be 12 bytes");
    ensure!(&wire[..4] == b"SWV1", "service diagnostic ABI mismatch");
    ensure!(
        u32::from_le_bytes(wire[4..8].try_into().unwrap()) == u32::from(expected),
        "service index mismatch"
    );
    Ok(&wire[8..12])
}

pub fn acquire(mut fetch: impl FnMut(u16) -> Result<Vec<u8>>) -> Result<Vec<u8>> {
    let mut result = Vec::with_capacity(BYTES);
    for index in 0..WORDS {
        result.extend_from_slice(decode(&fetch(index)?, index)?);
    }
    ensure!(result.len() == BYTES, "service acquisition length mismatch");
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn response(index: u16) -> Vec<u8> {
        let address = if index < 128 {
            0x10004368u32 + u32::from(index) * 4
        } else {
            0x10006940u32 + u32::from(index - 128) * 4
        };
        [
            b"SWV1".as_slice(),
            &u32::from(index).to_le_bytes(),
            &address.to_le_bytes(),
        ]
        .concat()
    }
    #[test]
    fn exact_order_and_two_range_boundaries() {
        let mut next = 0;
        let result = acquire(|index| {
            assert_eq!(index, next);
            next += 1;
            Ok(response(index))
        })
        .unwrap();
        assert_eq!(next, WORDS);
        assert_eq!(result.len(), BYTES);
        for (offset, address) in [
            (0, 0x10004368u32),
            (508, 0x10004564),
            (512, 0x10006940),
            (2400, 0x100070a0),
        ] {
            assert_eq!(&result[offset..offset + 4], &address.to_le_bytes());
        }
    }
    #[test]
    fn malformed_response_and_transport_stop_without_retry() {
        for fault in 0..5 {
            let mut calls = 0;
            assert!(
                acquire(|index| {
                    calls += 1;
                    let mut wire = response(index);
                    if index == 128 {
                        match fault {
                            0 => anyhow::bail!("transport failed"),
                            1 => {
                                wire.pop();
                            }
                            2 => wire.push(0),
                            3 => wire[0] = 0,
                            _ => wire = response(127),
                        }
                    }
                    Ok(wire)
                })
                .is_err()
            );
            assert_eq!(calls, 129);
        }
        assert!(decode(&response(WORDS), WORDS).is_err());
        assert!(decode(&[], 0).is_err());
    }
}
