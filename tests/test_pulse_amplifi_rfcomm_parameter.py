import struct

import pytest

from tools.pulse_amplifi_rfcomm_parameter import decode_journal, encode_journal


def test_restore_journal_round_trip_and_rust_compatible_layout() -> None:
    encoded = encode_journal(596, 532, 4, 0x3F000000)
    assert len(encoded) == 28
    assert encoded[:4] == b"EJR1"
    assert struct.unpack_from("<I", encoded, 4)[0] == 1
    assert decode_journal(encoded) == (596, 532, 4, 0x3F000000)


def test_restore_journal_rejects_corruption() -> None:
    encoded = bytearray(encode_journal(596, 532, 4, 0))
    encoded[20] ^= 1
    with pytest.raises(ValueError, match="CRC"):
        decode_journal(bytes(encoded))
