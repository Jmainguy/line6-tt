//! Bounded acquisition; transport errors stop immediately without retry.
use anyhow::{Result, ensure};

pub const PAGES: u16 = 32768;
pub const BYTES: usize = 524288;

pub fn decode_page(wire: &[u8], expected: u16) -> Result<&[u8]> {
    ensure!(expected < PAGES, "flash page outside fixed policy");
    if wire.len() == 12 && &wire[..4] == b"FRS1" {
        anyhow::bail!(
            "flash read rejected at page {expected}: spifi_status=0x{:08x} cached_capacity={} raw={:02x?}",
            u32::from_le_bytes(wire[4..8].try_into().unwrap()),
            u32::from_le_bytes(wire[8..12].try_into().unwrap()),
            wire
        );
    }
    ensure!(wire.len() == 24, "flash page must be exactly 24 bytes");
    ensure!(&wire[..4] == b"FRP1", "flash page ABI mismatch");
    ensure!(
        u32::from_le_bytes(wire[4..8].try_into().unwrap()) == u32::from(expected),
        "flash page index mismatch"
    );
    Ok(&wire[8..])
}

pub fn acquire(mut fetch: impl FnMut(u16) -> Result<Vec<u8>>) -> Result<Vec<u8>> {
    let mut result = Vec::with_capacity(BYTES);
    for page in 0..PAGES {
        let wire = fetch(page)?;
        result.extend_from_slice(decode_page(&wire, page)?);
    }
    ensure!(result.len() == BYTES, "flash dump size mismatch");
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn wire(page: u16) -> Vec<u8> {
        let mut bytes = b"FRP1".to_vec();
        bytes.extend_from_slice(&u32::from(page).to_le_bytes());
        bytes.extend_from_slice(&[page as u8; 16]);
        bytes
    }
    #[test]
    fn status_rejection_is_not_dump_data() {
        let mut response = b"FRS1".to_vec();
        response.extend_from_slice(&0x01000004u32.to_le_bytes());
        response.extend_from_slice(&524288u32.to_le_bytes());
        let error = decode_page(&response, 0).unwrap_err().to_string();
        assert!(error.contains("spifi_status=0x01000004"));
        assert!(error.contains("cached_capacity=524288"));
    }
    #[test]
    fn full_extent_and_order() {
        let mut next = 0;
        let result = acquire(|page| {
            assert_eq!(page, next);
            next += 1;
            Ok(wire(page))
        })
        .unwrap();
        assert_eq!(next, PAGES);
        assert_eq!(result.len(), BYTES);
        assert_eq!(&result[BYTES - 16..], &[255; 16]);
    }
    #[test]
    fn malformed_or_replayed_frames_stop_without_retry() {
        for fault in 0..4 {
            let mut count = 0;
            assert!(
                acquire(|page| {
                    count += 1;
                    let mut response = wire(page);
                    if page == 3 {
                        match fault {
                            0 => anyhow::bail!("transport error"),
                            1 => {
                                response.pop();
                            }
                            2 => response[0] = 0,
                            _ => response = wire(2),
                        }
                    }
                    Ok(response)
                })
                .is_err()
            );
            assert_eq!(count, 4);
        }
        assert!(decode_page(&wire(32767), PAGES).is_err());
    }
}
