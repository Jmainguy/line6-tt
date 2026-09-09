"""Offline footprint under the recovered TT 2.61 copier; never a flash packager."""
import hashlib
import struct

from amplifi_firmware import validate_image


def analyze(image):
    validate_image(image)
    fields = struct.unpack_from('<13I', image)
    _, split, _, version = fields[:4]
    flags, length, runtime, offset = fields[8], fields[10], fields[11], fields[12]
    if version != 2 or split >= 0x400000:
        raise ValueError('unsupported header version or primary split')
    if flags != 0:
        raise ValueError('transformed or unknown flags need separate analysis')
    if not 0 < length <= 0x40000 or length != len(image) - split:
        raise ValueError('secondary declared length does not match supported payload')
    if offset % 0x10000 or runtime != 0x14000000 + offset:
        raise ValueError('inconsistent mapped destination or erase alignment')
    end = offset + length
    page_end = offset + ((length + 255) // 256) * 256
    erase_end = offset + ((length + 65535) // 65536) * 65536
    if runtime + (erase_end - offset) > 0x100000000:
        raise ValueError('mapped footprint overflows address space')
    return dict(
        image_sha256=hashlib.sha256(image).hexdigest(),
        model='TT-2.61-stock-copy-untransformed',
        flags=flags, secondary_length=length, runtime=runtime,
        payload=[offset, end], page_writes=[offset, page_end],
        sector_erases=[offset, erase_end],
        partial_page_tail_bytes=page_end-end,
        erased_after_payload_bytes=erase_end-end,
        erased_beyond_page_writes_bytes=erase_end-page_end,
        placement_authorized=False, physical_capacity_verified=False,
        caveat='Header-derived footprint under the recovered 2.61 copier, not '
               'a proof of other versions\' copier behavior, live flash contents, '
               'unused sectors, encrypted packaging, or recoverability.')


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', nargs='+', type=Path)
    args = parser.parse_args()
    print(json.dumps([dict(path=str(path), **analyze(path.read_bytes()))
                      for path in args.images], indent=2))
