#[path = "../src/dsp_read.rs"]
mod dsp_read;
use std::io::Write;
fn main() {
    let mut session = dsp_read::HostSession::new([0x42; 16]).unwrap();
    assert!(session.execute_body(0x80000001).is_err());
    session.take_open().unwrap();
    let mut status = [0x42; 24];
    status[..4].copy_from_slice(b"RDS1");
    status[4..8].copy_from_slice(&1u32.to_le_bytes());
    session.observe_session(&status).unwrap();
    for id in [0, 0x7fffffff, u32::MAX] {
        assert!(session.execute_body(id).is_err());
    }
    std::io::stdout()
        .write_all(&session.execute_body(0x80000001).unwrap())
        .unwrap();
    session.transport_lost();
    assert!(session.execute_body(0x80000001).is_err());
}
