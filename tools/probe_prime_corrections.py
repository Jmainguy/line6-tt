"""Pinned, in-memory PRIME corrections; not an installer or complete candidate."""
import hashlib

from amplifi_firmware import refresh_checksums
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

PATCHES = (
    (0x1000BE64, bytes.fromhex('41ea0202'), bytes.fromhex('00bf00bf')),
    (0x10011F8A, bytes.fromhex('46ea0202'), bytes.fromhex('324600bf')),
    (0x10012000, bytes.fromhex('46ea0202'), bytes.fromhex('324600bf')),
)


def correct_for_offline_test(stock):
    if hashlib.sha256(stock).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned TT MainCode image 0')
    elements = parse_primary_elements(stock)
    result = bytearray(stock)
    allowed = set(range(8, 12))  # primary CRC only
    for address, original, replacement in PATCHES:
        matches = [e for e in elements if e.destination <= address
                   and address + len(original) <= e.runtime_end]
        if len(matches) != 1:
            raise ValueError('patch must have exactly one load-element mapping')
        offset = matches[0].file_offset_for_runtime(address)
        if stock[offset:offset + len(original)] != original:
            raise ValueError('unexpected PRIME instruction bytes')
        if len(replacement) != len(original):
            raise ValueError('PRIME correction must preserve instruction span')
        result[offset:offset + len(original)] = replacement
        allowed.update(range(offset, offset + len(original)))
    result = refresh_checksums(bytes(result))
    if len(result) != len(stock) or parse_primary_elements(result) != elements:
        raise AssertionError('image layout changed')
    if any(a != b for i, (a, b) in enumerate(zip(stock, result)) if i not in allowed):
        raise AssertionError('unexpected image change')
    return result


def compose_with_extension_for_offline_test(stock, payload):
    """Merge independently guarded transforms derived from one stock source.

    Does not add task hooks or imply the payload is runnable or installable.
    """
    from probe_spifi_tail import extend_for_offline_test
    from analyze_spifi_footprint import analyze

    corrected = correct_for_offline_test(stock)
    extended = extend_for_offline_test(stock, payload)
    result = bytearray(extended)
    elements = parse_primary_elements(stock)
    patch_offsets = set()
    for address, original, replacement in PATCHES:
        element = next(e for e in elements if e.destination <= address
                       and address + len(original) <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        if extended[offset:offset + len(original)] != original:
            raise ValueError('extension overlaps PRIME correction')
        result[offset:offset + len(original)] = corrected[offset:offset + len(original)]
        patch_offsets.update(range(offset, offset + len(original)))
    result = refresh_checksums(bytes(result))
    allowed = patch_offsets | set(range(8, 12))
    if len(result) != len(extended) or any(
            a != b for i, (a, b) in enumerate(zip(extended, result)) if i not in allowed):
        raise AssertionError('composition changed extension outside primary corrections')
    if parse_primary_elements(result) != elements:
        raise AssertionError('composition changed primary descriptors')
    actual, expected = analyze(result), analyze(extended)
    # Whole-image identity necessarily changes with the primary correction;
    # every actual footprint field must still agree.
    actual.pop('image_sha256')
    expected.pop('image_sha256')
    if actual != expected:
        raise AssertionError('composition changed secondary flash footprint')
    return result
