#[path = "../src/dsp_read.rs"]
mod dsp_read;
use std::io::Read;
fn session(observation: &[u8]) -> dsp_read::HostSession {
    let mut s = dsp_read::HostSession::new([0x42; 16]).unwrap();
    s.take_open().unwrap();
    s.observe_session(observation).unwrap();
    s
}
fn main() {
    let mut bytes = Vec::new();
    std::io::stdin().read_to_end(&mut bytes).unwrap();
    assert_eq!(bytes.len(), 420);
    let observation = &bytes[..24];
    let states = &bytes[348..];
    for (phase, state) in states.chunks_exact(24).enumerate() {
        let mut s = dsp_read::HostSession::new([0x42; 16]).unwrap();
        s.take_open().unwrap();
        assert_eq!(s.observe_session(state).is_ok(), phase == 1);
    }
    for i in 0..24 {
        let mut bad = observation.to_vec();
        bad[i] ^= 1;
        let mut s = dsp_read::HostSession::new([0x42; 16]).unwrap();
        s.take_open().unwrap();
        assert!(s.observe_session(&bad).is_err());
    }
    let bytes = &bytes[24..348];
    let mut active = session(observation);
    for (i, record) in bytes[..288].chunks_exact(36).enumerate() {
        let body = active.response_body(record).unwrap();
        let r = dsp_read::ReadResult::decode(body, 0x80000000).unwrap();
        assert_eq!(r.phase, if i == 7 { 3 } else { i as u32 });
        assert_eq!(r.error, if i == 7 { i32::MIN } else { 0 });
        assert_eq!(r.value_bits, if i == 3 { 0xdeadbeef } else { 0 });
    }
    let request = dsp_read::PrepareRequest {
        token: 0xfedcba98,
        selector: 15,
        timeout_ticks: 1234,
    };
    assert_eq!(
        request
            .decode_receipt(active.response_body(&bytes[288..]).unwrap())
            .unwrap(),
        0x80000001
    );
    for record in bytes.chunks_exact(36) {
        for i in 0..16 {
            let mut stale = record.to_vec();
            stale[i] ^= 1;
            let mut s = session(observation);
            assert!(s.response_body(&stale).is_err());
            assert!(s.response_body(record).is_err()); // terminal closure
        }
        for length in 0..=37 {
            if length == 36 {
                continue;
            }
            let mut malformed = record.to_vec();
            malformed.resize(length, 0);
            assert!(session(observation).response_body(&malformed).is_err());
        }
    }
}
