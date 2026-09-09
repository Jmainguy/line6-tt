//! Fixed AHB-tail acquisition, without retry or arbitrary address input.
use anyhow::{Result, ensure};

pub const WORDS: u16 = 2007;
pub const BYTES: usize = 8028;

pub fn decode(wire: &[u8], expected: u16) -> Result<&[u8]> {
    ensure!(expected < WORDS, "AHB word outside policy");
    ensure!(wire.len() == 12, "AHB response must be 12 bytes");
    ensure!(&wire[..4] == b"AHW1", "AHB diagnostic ABI mismatch");
    ensure!(
        u32::from_le_bytes(wire[4..8].try_into().unwrap()) == u32::from(expected),
        "AHB index mismatch"
    );
    Ok(&wire[8..12])
}

pub fn acquire(mut fetch: impl FnMut(u16) -> Result<Vec<u8>>) -> Result<Vec<u8>> {
    let mut result = Vec::with_capacity(BYTES);
    for index in 0..WORDS {
        let wire = fetch(index)?;
        result.extend_from_slice(decode(&wire, index)?);
    }
    ensure!(result.len() == BYTES, "AHB acquisition length mismatch");
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn response(index: u16) -> Vec<u8> {
        [
            b"AHW1".as_slice(),
            &u32::from(index).to_le_bytes(),
            &(0x200020a4u32 + u32::from(index) * 4).to_le_bytes(),
        ]
        .concat()
    }
    #[test]
    fn exact_extent_and_order() {
        let mut next = 0;
        let result = acquire(|index| {
            assert_eq!(index, next);
            next += 1;
            Ok(response(index))
        })
        .unwrap();
        assert_eq!(next, WORDS);
        assert_eq!(result.len(), BYTES);
        assert_eq!(&result[BYTES - 4..], &0x20003ffcu32.to_le_bytes());
    }
    #[test]
    fn malformed_or_transport_error_stops_without_retry() {
        for fault in 0..5 {
            let mut calls = 0;
            assert!(
                acquire(|index| {
                    calls += 1;
                    let mut wire = response(index);
                    if index == 3 {
                        match fault {
                            0 => anyhow::bail!("transport failed"),
                            1 => {
                                wire.pop();
                            }
                            2 => wire.push(0),
                            3 => wire[0] = 0,
                            _ => wire = response(2),
                        }
                    }
                    Ok(wire)
                })
                .is_err()
            );
            assert_eq!(calls, 4);
        }
        assert!(decode(&response(WORDS), WORDS).is_err());
        assert!(decode(&[], 0).is_err());
    }
}
