"""Offline proxy request/reply decoders, not USB senders.

Requests: 0x1008249a. Replies: 0x10082666, worker 0x10082f78.
Strict host limits intentionally do not reproduce stock arithmetic overflow.
"""
import struct
from dataclasses import dataclass


@dataclass(frozen=True)
class ProxyMessage:
    operation: int
    request_word: int
    payload: bytes


def decode(data: bytes) -> ProxyMessage:
    if len(data) < 8:
        raise ValueError("proxy header is truncated")
    first, request = struct.unpack_from("<II", data)
    count = first & 0xffffff
    if len(data) != 8 + count * 4:
        raise ValueError("proxy payload word count mismatch")
    return ProxyMessage(first >> 24, request, data[8:])


@dataclass(frozen=True)
class ProxyReply:
    request_word: int
    error: int | None
    payload: bytes


@dataclass(frozen=True)
class PropertyRead:
    request_word: int
    object_handle: int
    property_id: int


@dataclass(frozen=True)
class StateRead:
    request_word: int
    object_handle: int
    state_id: int


def decode_state_read(data: bytes) -> StateRead:
    """Opcode 10 read, vtable +0x38 -> 0x10082724. Offline shape only."""
    message = decode(data)
    if message.operation != 10 or len(message.payload) != 8:
        raise ValueError('state read requires opcode 10 and two payload words')
    if message.request_word in (0, 0xffffffff):
        raise ValueError('state read uses a reserved request identifier')
    return StateRead(message.request_word, *struct.unpack('<II', message.payload))


@dataclass(frozen=True)
class ScalarPropertyWrite:
    object_handle: int
    property_id: int
    value_bits: int


@dataclass(frozen=True)
class ScalarStateWrite:
    object_handle: int
    state_id: int
    value_bits: int


@dataclass(frozen=True)
class ObjectMode:
    object_handle: int
    selector: int
    value: int


def decode_scalar_state_write(data: bytes) -> ScalarStateWrite:
    """Opcode 9, 0x10082746; raw scalar bits, not a property opcode-5 write."""
    message = decode(data)
    if message.operation != 9 or len(message.payload) != 12:
        raise ValueError('scalar state write requires opcode 9 and three words')
    if message.request_word != 0xffffffff:
        raise ValueError('stock state write requires notification identifier')
    return ScalarStateWrite(*struct.unpack('<III', message.payload))


def decode_object_mode(data: bytes) -> ObjectMode:
    """Opcode 7 from 0x1008276a. Selector/value semantics remain external.

    Preset loading uses selector 1 and values 1/0. Retain other raw words
    without treating them as supported operations or transaction boundaries.
    """
    message = decode(data)
    if message.operation != 7 or len(message.payload) != 12:
        raise ValueError('object mode requires opcode 7 and three words')
    if message.request_word != 0xffffffff:
        raise ValueError('stock object mode requires notification identifier')
    return ObjectMode(*struct.unpack('<III', message.payload))


def decode_scalar_property_write(data: bytes) -> ScalarPropertyWrite:
    """Inspect opcode-5 scalar shape; no send, type inference, or acknowledgement.

    0x10082832 supplies two object/property words to 0x1008257a,
    which uses the 0xffffffff notification identifier and appends value bytes.
    A four-byte value is raw bits: float/int/bool semantics remain external.
    """
    message = decode(data)
    if message.operation != 5 or len(message.payload) != 12:
        raise ValueError('scalar property write requires opcode 5 and three words')
    if message.request_word != 0xffffffff:
        raise ValueError('stock scalar property write requires notification identifier')
    return ScalarPropertyWrite(*struct.unpack('<III', message.payload))


def decode_property_read(data: bytes) -> PropertyRead:
    """Inspect the stock opcode-8 shape offline; does not authorize a send.

    The request allocator at 0x10082278 excludes 0 and 0xffffffff.
    Object existence, property typing and outstanding-ID collisions require
    separate runtime evidence and cannot be validated from these bytes.
    """
    message = decode(data)
    if message.operation != 8 or len(message.payload) != 8:
        raise ValueError("property read requires opcode 8 and two payload words")
    if message.request_word in (0, 0xffffffff):
        raise ValueError("property read uses a reserved request identifier")
    obj, prop = struct.unpack("<II", message.payload)
    return PropertyRead(message.request_word, obj, prop)


def decode_reply(data: bytes) -> ProxyReply:
    """Decode one complete reply within the worker's 512-byte payload limit.

Negative second words are errors, not lengths. A zero request word denotes
an unsolicited object/property notification; value typing remains unresolved.
"""
    if len(data) < 8:
        raise ValueError("proxy reply header is truncated")
    request, words_or_error = struct.unpack_from("<Ii", data)
    if words_or_error < 0:
        if len(data) != 8:
            raise ValueError("proxy error reply has trailing payload")
        return ProxyReply(request, words_or_error, b"")
    if words_or_error > 128:
        raise ValueError("proxy reply exceeds worker payload capacity")
    if len(data) != 8 + words_or_error * 4:
        raise ValueError("proxy reply payload word count mismatch")
    if request == 0 and words_or_error < 2:
        raise ValueError("proxy notification lacks object/property words")
    return ProxyReply(request, None, data[8:])


def decode_scalar_property_reply(data: bytes, expected_request: int, value_tag: int) -> int:
    """Return raw scalar bits, never invoke the stock typed-value copier.

    Scalar tags follow the 0x75000000 shift mask at 0x10082308.
    Exact four-byte payload is host policy, not stock validation. This does
    not prove that a chosen property actually uses the supplied tag.
    """
    if not 1 <= expected_request <= 0xfffffffe:
        raise ValueError("expected request identifier is reserved or out of range")
    if value_tag not in (1, 2, 3, 5, 7):
        raise ValueError("property tag is not a supported scalar")
    reply = decode_reply(data)
    if reply.request_word != expected_request:
        raise ValueError("property reply request identifier mismatch")
    if reply.error is not None:
        raise ValueError(f"property reply reports error {reply.error}")
    if len(reply.payload) != 4:
        raise ValueError("scalar property reply must contain exactly one word")
    return struct.unpack("<I", reply.payload)[0]


def decode_cached_scalar(record: bytes, expected_object: int, expected_property: int) -> tuple[int, int]:
    """Inspect a copied 16-byte cached property record; return (tag, raw bits).

    Object is the LPC object pointer, NOT the peer object handle. This validates
    record identity/shape only, not pointer liveness, consistency or freshness.
    No memory reads, listener registration or proxy calls are performed.
    """
    if len(record) != 16:
        raise ValueError("cached property record must be exactly 16 bytes")
    if not 0 < expected_object <= 0xffffffff or expected_object & 3:
        raise ValueError("expected object pointer must be nonzero and word aligned")
    if not 0 <= expected_property <= 0xffffffff:
        raise ValueError("property identifier is out of range")
    obj, prop = struct.unpack_from("<II", record)
    if (obj, prop) != (expected_object, expected_property):
        raise ValueError("cached property identity mismatch")
    tag = record[8]
    if tag not in (1, 2, 3, 5, 7):
        raise ValueError("cached property is not a supported scalar")
    return tag, struct.unpack_from("<I", record, 12)[0]
