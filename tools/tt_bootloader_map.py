"""Hash-pinned TT U6 startup mapping; read-only, not a loader/image packager."""
import hashlib
import struct

U6_SHA = 'eba40153ced5b03790c3f2d1bf67998c59be2306b84b5b9ce1d0b6786ccc17f5'


class BootImage:
    def __init__(self, data):
        if len(data) != 524288 or hashlib.sha256(data).hexdigest() != U6_SHA:
            raise ValueError('expected exact acquired TT U6 image')
        self.data = data
        # Reset code loads the three copy operands from these literal words.
        if data[0x12c:0x136] != bytes.fromhex('1c491e4a1c4b00f016f8'):
            raise ValueError('unexpected startup copy call')
        self.destination, self.end, source = struct.unpack_from('<III', data, 0x1a0)
        self.source = source - 0x14000000
        if (self.destination, self.end, self.source) != (0x100007b8, 0x100018e0, 0x1be8):
            raise ValueError('unexpected relocation geometry')

    def raw_ram(self, address, length):
        if length < 0 or not self.destination <= address <= self.end or address+length > self.end:
            raise ValueError('outside proven relocated loader range')
        offset = self.source + address - self.destination
        return self.data[offset:offset+length]

    def report(self):
        return dict(u6_sha256=U6_SHA, copy_source_flash=[self.source, self.source+self.end-self.destination],
                    copy_destination_ram=[self.destination, self.end],
                    relocated_entry=struct.unpack_from('<I', self.data, 0x198)[0],
                    descriptor_loader=0x10000ccc, descriptor_count_header_offset=0x10,
                    descriptor_bytes=12, copy_chunk_limit=128,
                    extra_segment_execution_proven=False, placement_authorized=False)


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dump', type=Path)
    args = parser.parse_args()
    print(json.dumps(BootImage(args.dump.read_bytes()).report(), indent=2))
