//! Offline result codec. Transport commands remain intentionally unbound.
#![allow(dead_code)]

/// Fixed firmware policy selectors. These values are the complete host-facing
/// namespace; object handles and wire property IDs never come from USB input.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u32)]
pub enum PriorityControl {
    MainOutLeft = 0,
    MainOutRight = 1,
    AmpOut = 2,
    Headphone = 3,
    GuitarEnable = 4,
}

impl PriorityControl {
    pub const ALL: [Self; 5] = [
        Self::MainOutLeft,
        Self::MainOutRight,
        Self::AmpOut,
        Self::Headphone,
        Self::GuitarEnable,
    ];

    pub const fn selector(self) -> u32 {
        self as u32
    }

    pub const fn wire_property_id(self) -> u32 {
        match self {
            Self::MainOutLeft => 2,
            Self::MainOutRight => 5,
            Self::AmpOut => 6,
            Self::Headphone => 7,
            Self::GuitarEnable => 3,
        }
    }

    pub fn decode_scalar(self, result: &ReadResult) -> Result<bool, &'static str> {
        if result.phase != 3 || result.error != 0 || result.value_bits > 1 {
            return Err("control result is not a completed canonical boolean");
        }
        Ok(result.value_bits == 1)
    }
}

#[derive(Debug, PartialEq, Eq)]
enum SessionPhase {
    Fresh,
    Opening,
    Active,
    Closed,
}

/// Offline protocol state. Caller must supply a fresh random cookie and report
/// transport loss. This type neither opens USB nor generates randomness.
pub struct HostSession {
    cookie: [u8; 16],
    phase: SessionPhase,
}
impl HostSession {
    pub fn new(cookie: [u8; 16]) -> Result<Self, &'static str> {
        if cookie == [0; 16] {
            return Err("zero session cookie");
        }
        Ok(Self {
            cookie,
            phase: SessionPhase::Fresh,
        })
    }
    /// Consumes the one OPEN opportunity BEFORE the transport call.
    pub fn take_open(&mut self) -> Result<[u8; 16], &'static str> {
        if self.phase != SessionPhase::Fresh {
            return Err("OPEN already attempted");
        }
        self.phase = SessionPhase::Opening;
        Ok(self.cookie)
    }
    /// Read-only session query may resolve a lost OPEN acknowledgement.
    /// Any invalid/unbound/closed observation is terminal for this host object.
    pub fn observe_session(&mut self, data: &[u8]) -> Result<(), &'static str> {
        if !matches!(self.phase, SessionPhase::Opening | SessionPhase::Active)
            || data.len() != 24
            || &data[..4] != b"RDS1"
            || data[4..8] != 1u32.to_le_bytes()
            || data[8..24] != self.cookie
        {
            self.phase = SessionPhase::Closed;
            return Err("session not bound to this host");
        }
        self.phase = SessionPhase::Active;
        Ok(())
    }
    pub fn transport_lost(&mut self) {
        self.phase = SessionPhase::Closed;
    }
    pub fn prepare_body(&self, request: &PrepareRequest) -> Result<[u8; 32], &'static str> {
        if self.phase != SessionPhase::Active {
            return Err("session not active");
        }
        let mut bytes = [0u8; 32];
        bytes[..16].copy_from_slice(&self.cookie);
        bytes[16..].copy_from_slice(&request.encode()?);
        Ok(bytes)
    }
    /// Builds an execute envelope for a validated preparation receipt ID.
    /// Encoding is not publication confirmation or permission to retry blindly.
    pub fn execute_body(&self, request_id: u32) -> Result<[u8; 24], &'static str> {
        if self.phase != SessionPhase::Active || !(0x8000_0000..=0xffff_fffe).contains(&request_id)
        {
            return Err("inactive session or invalid execute ID");
        }
        let mut bytes = [0u8; 24];
        bytes[..16].copy_from_slice(&self.cookie);
        bytes[16..20].copy_from_slice(b"RDX1");
        bytes[20..].copy_from_slice(&request_id.to_le_bytes());
        Ok(bytes)
    }
    /// Validates fixed-size cookie-prefixed receipt/result before body decoding.
    pub fn response_body<'a>(&mut self, data: &'a [u8]) -> Result<&'a [u8], &'static str> {
        if self.phase != SessionPhase::Active || data.len() != 36 || data[..16] != self.cookie {
            self.phase = SessionPhase::Closed;
            return Err("stale or malformed session response");
        }
        Ok(&data[16..])
    }
}

/// Body only: requires a separately established single-owner device session.
pub struct PrepareRequest {
    pub token: u32,
    pub selector: u32,
    pub timeout_ticks: u32,
}

impl PrepareRequest {
    /// Receipt confirms preparation only. It never authorizes retransmission.
    pub fn decode_receipt(&self, data: &[u8]) -> Result<u32, &'static str> {
        let request = self.encode()?;
        if data.len() != 20 || &data[..4] != b"RDA1" || data[4..16] != request[4..16] {
            return Err("preparation receipt does not match request");
        }
        let id = u32::from_le_bytes(data[16..20].try_into().unwrap());
        if !(0x8000_0000..=0xffff_fffe).contains(&id) {
            return Err("invalid diagnostic request ID in receipt");
        }
        Ok(id)
    }
    pub fn encode(&self) -> Result<[u8; 16], &'static str> {
        if self.token == 0 || self.selector >= 16 || !(1..0x8000_0000).contains(&self.timeout_ticks)
        {
            return Err("invalid preparation token, selector or timeout");
        }
        let mut body = [0u8; 16];
        body[..4].copy_from_slice(b"RDP1");
        body[4..8].copy_from_slice(&self.token.to_le_bytes());
        body[8..12].copy_from_slice(&self.selector.to_le_bytes());
        body[12..].copy_from_slice(&self.timeout_ticks.to_le_bytes());
        Ok(body)
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct ReadResult {
    pub phase: u32,
    pub request_id: u32,
    pub error: i32,
    pub value_bits: u32,
}

impl ReadResult {
    pub fn decode(data: &[u8], expected_id: u32) -> Result<Self, &'static str> {
        if data.len() != 20 || &data[..4] != b"RDR1" {
            return Err("read-result length or ABI mismatch");
        }
        let word = |offset| u32::from_le_bytes(data[offset..offset + 4].try_into().unwrap());
        let result = Self {
            phase: word(4),
            request_id: word(8),
            error: word(12) as i32,
            value_bits: word(16),
        };
        if !(0x8000_0000..=0xffff_fffe).contains(&result.request_id)
            || result.request_id != expected_id
            || result.phase > 6
            || result.error > 0
            || (result.phase != 3 && (result.error != 0 || result.value_bits != 0))
            || (result.error != 0 && result.value_bits != 0)
        {
            return Err("invalid or stale read result");
        }
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn priority_controls_are_exact_and_boolean_only() {
        let expected = [(0, 2), (1, 5), (2, 6), (3, 7), (4, 3)];
        for (control, (selector, wire_id)) in PriorityControl::ALL.into_iter().zip(expected) {
            assert_eq!(control.selector(), selector);
            assert_eq!(control.wire_property_id(), wire_id);
            let mut result = ReadResult {
                phase: 3,
                request_id: 0x8000_0000,
                error: 0,
                value_bits: 0,
            };
            assert_eq!(control.decode_scalar(&result), Ok(false));
            result.value_bits = 1;
            assert_eq!(control.decode_scalar(&result), Ok(true));
            result.value_bits = 2;
            assert!(control.decode_scalar(&result).is_err());
            result.value_bits = 0;
            result.phase = 2;
            assert!(control.decode_scalar(&result).is_err());
            result.phase = 3;
            result.error = -1;
            assert!(control.decode_scalar(&result).is_err());
        }
    }
    fn session_reply(cookie: [u8; 16], phase: u32) -> Vec<u8> {
        let mut data = b"RDS1".to_vec();
        data.extend(phase.to_le_bytes());
        data.extend(cookie);
        data
    }
    #[test]
    fn session_never_retries_open_or_reopens_after_reset() {
        let cookie = [0x42; 16];
        let request = PrepareRequest {
            token: 1,
            selector: 0,
            timeout_ticks: 20,
        };
        assert!(HostSession::new([0; 16]).is_err());
        let mut session = HostSession::new(cookie).unwrap();
        assert!(session.prepare_body(&request).is_err());
        assert_eq!(session.take_open().unwrap(), cookie);
        // Ambiguous OPEN completion: only the existing binding query can resolve it.
        assert!(session.take_open().is_err());
        session.observe_session(&session_reply(cookie, 1)).unwrap();
        assert!(session.take_open().is_err());
        assert_eq!(&session.prepare_body(&request).unwrap()[..16], &cookie);
        assert!(session.observe_session(&session_reply([0; 16], 0)).is_err());
        assert!(session.take_open().is_err());
        assert!(session.observe_session(&session_reply(cookie, 1)).is_err());
        assert!(session.prepare_body(&request).is_err());
    }
    #[test]
    fn session_rejects_every_cookie_mismatch_and_transport_loss() {
        let cookie = [0x42; 16];
        for index in 0..16 {
            let mut session = HostSession::new(cookie).unwrap();
            session.take_open().unwrap();
            session.observe_session(&session_reply(cookie, 1)).unwrap();
            let mut response = vec![0; 36];
            response[..16].copy_from_slice(&cookie);
            assert_eq!(session.response_body(&response).unwrap().len(), 20);
            response[index] ^= 1;
            assert!(session.response_body(&response).is_err());
            assert!(session.take_open().is_err());
        }
        let mut session = HostSession::new(cookie).unwrap();
        session.take_open().unwrap();
        session.transport_lost();
        assert!(session.observe_session(&session_reply(cookie, 1)).is_err());
    }
    #[test]
    fn receipt_requires_exact_full_request_echo() {
        let request = PrepareRequest {
            token: 0xfedcba98,
            selector: 15,
            timeout_ticks: 1234,
        };
        let mut receipt = request.encode().unwrap().to_vec();
        receipt[..4].copy_from_slice(b"RDA1");
        receipt.extend(0x80000001u32.to_le_bytes());
        assert_eq!(request.decode_receipt(&receipt), Ok(0x80000001));
        for index in 0..16 {
            let mut corrupt = receipt.clone();
            corrupt[index] ^= 1;
            assert!(request.decode_receipt(&corrupt).is_err());
        }
        for length in 0..20 {
            assert!(request.decode_receipt(&receipt[..length]).is_err());
        }
        let mut long = receipt.clone();
        long.push(0);
        assert!(request.decode_receipt(&long).is_err());
        for id in [0u32, 0x7fffffff, u32::MAX] {
            receipt[16..].copy_from_slice(&id.to_le_bytes());
            assert!(request.decode_receipt(&receipt).is_err());
        }
    }
    #[test]
    fn preparation_preserves_full_token_and_rejects_invalid_fields() {
        let request = PrepareRequest {
            token: 0xfedc_ba98,
            selector: 15,
            timeout_ticks: 0x7fff_ffff,
        };
        assert_eq!(
            request.encode().unwrap(),
            *b"RDP1\x98\xba\xdc\xfe\x0f\0\0\0\xff\xff\xff\x7f"
        );
        for request in [
            PrepareRequest {
                token: 0,
                selector: 0,
                timeout_ticks: 1,
            },
            PrepareRequest {
                token: 1,
                selector: 16,
                timeout_ticks: 1,
            },
            PrepareRequest {
                token: 1,
                selector: 0,
                timeout_ticks: 0,
            },
            PrepareRequest {
                token: 1,
                selector: 0,
                timeout_ticks: 0x8000_0000,
            },
        ] {
            assert!(request.encode().is_err());
        }
    }
    fn record(phase: u32, id: u32, error: i32, value: u32) -> Vec<u8> {
        let mut data = b"RDR1".to_vec();
        for word in [phase, id, error as u32, value] {
            data.extend(word.to_le_bytes());
        }
        data
    }
    #[test]
    fn rejects_malformed_stale_and_unsanitized_records() {
        let id = 0x8000_0000;
        let valid = record(3, id, 0, 0xdeadbeef);
        assert_eq!(
            ReadResult::decode(&valid, id).unwrap().value_bits,
            0xdeadbeef
        );
        for length in 0..20 {
            assert!(ReadResult::decode(&valid[..length], id).is_err());
        }
        let mut long = valid.clone();
        long.push(0);
        assert!(ReadResult::decode(&long, id).is_err());
        assert!(ReadResult::decode(&valid, id + 1).is_err());
        for bad in [
            record(7, id, 0, 0),
            record(3, 0, 0, 0),
            record(3, u32::MAX, 0, 0),
            record(2, id, 0, 1),
            record(4, id, -1, 0),
            record(3, id, 1, 0),
            record(3, id, -1, 1),
        ] {
            assert!(ReadResult::decode(&bad, id).is_err());
        }
        assert_eq!(
            ReadResult::decode(&record(3, id, i32::MIN, 0), id)
                .unwrap()
                .error,
            i32::MIN
        );
        let mut bad = valid;
        bad[0] = 0;
        assert!(ReadResult::decode(&bad, id).is_err());
    }
}
