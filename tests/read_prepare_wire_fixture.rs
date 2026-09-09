#[path = "../src/dsp_read.rs"]
mod dsp_read;
use std::io::Write;
fn main() {
    let mut session = dsp_read::HostSession::new([0x42; 16]).unwrap();
    let cookie = session.take_open().unwrap();
    let mut observation = [0u8; 24];
    observation[..4].copy_from_slice(b"RDS1");
    observation[4..8].copy_from_slice(&1u32.to_le_bytes());
    observation[8..].copy_from_slice(&cookie);
    session.observe_session(&observation).unwrap();
    for token in [1, 0x10000, 0xfedcba98, u32::MAX] {
        for selector in 0..16 {
            for timeout_ticks in [1, 0x7fffffff] {
                let request = dsp_read::PrepareRequest {
                    token,
                    selector,
                    timeout_ticks,
                };
                let body = session.prepare_body(&request).unwrap();
                std::io::stdout().write_all(&body).unwrap();
            }
        }
    }
}
