"""Compare bounded AHW1 acquisitions; stability never grants placement authority."""
import hashlib
import struct

BASE = 0x200020a4
SIZE = 8028


def compare(before, after):
    if len(before) != SIZE or len(after) != SIZE:
        raise ValueError('both AHB acquisitions must be exactly 8028 bytes')
    changed = []
    for offset in range(0,SIZE,4):
        a,b = struct.unpack_from('<I',before,offset)[0],struct.unpack_from('<I',after,offset)[0]
        if a != b:
            changed.append(dict(address=BASE+offset,before=a,after=b))
    return dict(base=BASE,end=BASE+SIZE,bytes=SIZE,
                before_sha256=hashlib.sha256(before).hexdigest(),
                after_sha256=hashlib.sha256(after).hexdigest(),
                identical=before==after,changed_words=changed,
                before_nonzero_bytes=sum(x!=0 for x in before),
                after_nonzero_bytes=sum(x!=0 for x in after),
                acquisitions_atomic=False,placement_authorized=False,
                caveat='Unchanged/zero bytes do not exclude dormant owners or later writes; compare known operating conditions separately.')


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before',type=Path)
    parser.add_argument('after',type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.before.read_bytes(),args.after.read_bytes()),indent=2))
