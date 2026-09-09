"""In-memory current-bridge state relocation; not installation authorization."""
import hashlib
from amplifi_firmware import refresh_checksums
from amplifi_loader_elements import parse_primary_elements
from probe_ahb_element_extension import extend_for_offline_test, BRIDGE_V5_SHA, AHB_WORD_SHA

NEAR = 0x1001731c


def package(base, hook, code, state, *, ahb_monitor=None):
    if hashlib.sha256(base).hexdigest() not in (BRIDGE_V5_SHA, AHB_WORD_SHA):
        raise ValueError('expected accepted diagnostic baseline')
    original = parse_primary_elements(base)
    first = original[0]
    if len(hook) != 4 or not code or NEAR+len(code) > first.runtime_end:
        raise ValueError('invalid near hook/code extent')
    if state != b'TTB3'+bytes(544):
        raise ValueError('expected complete initialized bridge state')
    # One leading alignment byte plus 548 state bytes needs three trailing
    # bytes to retain the archive's four-byte decoded-image alignment.
    if ahb_monitor is not None and (not ahb_monitor or len(ahb_monitor) > 0x20004000-0x200022c8):
        raise ValueError('invalid AHB monitor extent')
    tail = state + (ahb_monitor or b'')
    # Account for the leading alignment byte in the third-element extension.
    tail += bytes((-(1 + len(tail))) % 4)
    image = bytearray(extend_for_offline_test(base,tail))
    elements = parse_primary_elements(image)
    hook_offset = first.file_offset_for_runtime(0x1000b97c)
    if hook != base[hook_offset:hook_offset+4]:
        raise ValueError('state-only relocation must preserve dispatcher hook')
    offset = first.file_offset_for_runtime(NEAR)
    # Keep the first descriptor geometry unchanged; remove stale original
    # code/state bytes after the newly linked near section explicitly.
    image[offset:first.data_end] = code+bytes(first.runtime_end-NEAR-len(code))
    result = refresh_checksums(bytes(image))
    assert elements[:2] == original[:2]
    assert result[first.data_offset:offset] == base[first.data_offset:offset]
    return result


def package_archive(stock_tmf, image):
    """Round-trip a full TMF in memory; protect every record after image zero."""
    from build_phase6_slot_bridge_candidate import unpack, STOCK_SHA
    from l6ia_inventory import Archive, replace_decoded_image_resized, reverse_words
    from tmf_inventory import replace_uncompressed_data
    if hashlib.sha256(stock_tmf).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock TMF')
    raw = unpack(stock_tmf)
    before = Archive.parse(raw)
    rebuilt = replace_decoded_image_resized(raw,0,image)
    tmf = replace_uncompressed_data(stock_tmf,rebuilt)
    recovered = unpack(tmf)
    after = Archive.parse(recovered)
    first = after.images[0]
    if reverse_words(recovered[first.payload_offset:first.payload_offset+first.payload_length]) != image:
        raise AssertionError('image zero changed in archive round trip')
    if len(before.images) != len(after.images):
        raise AssertionError('image count changed')
    for old,new in zip(before.images[1:],after.images[1:],strict=True):
        if raw[old.record_offset:old.payload_offset+old.payload_length] != recovered[new.record_offset:new.payload_offset+new.payload_length]:
            raise AssertionError('protected image record changed')
    return tmf
