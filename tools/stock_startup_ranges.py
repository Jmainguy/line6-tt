"""Pinned image-0 startup reservations, not a complete runtime ownership map."""
import hashlib
import struct

from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def analyze(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    elements = parse_primary_elements(image)

    def word(address):
        element = next(e for e in elements if e.destination <= address
                       and address + 4 <= e.runtime_end)
        return struct.unpack_from('<I', image, element.file_offset_for_runtime(address))[0]

    def interval(name, start, end):
        if not 0 <= start < end <= 0x100000000:
            raise ValueError('invalid reservation')
        return dict(name=name, start=start, end=end, bytes=end-start)

    stack = word(0x100090A0)
    stack_end = stack + word(0x100090A4)
    guard = word(0x100090A8)
    guard_end = guard + word(0x100090AC)
    if stack_end != guard or guard_end != word(0x10008F00):
        raise ValueError('stack, guard and initial MSP disagree')
    reservations = [interval(f'primary_{i}', e.destination, e.runtime_end)
                    for i, e in enumerate(elements)]
    reservations += [
        interval('startup_zero', word(0x10009098), word(0x1000909C)),
        interval('initial_process_stack', stack, stack_end),
        interval('initial_stack_guard', guard, guard_end),
    ]
    # Startup's pre-clear argument copies and scheduler-start state store are
    # writes into loaded code/data, not additional free regions.
    fixed_writes = [dict(literal=address, destination=word(address), bytes=4)
                    for address in (0x100090B4, 0x100090B8, 0x100090BC, 0x10009140)]
    return dict(reservations=reservations, fixed_writes=fixed_writes,
                complete_runtime_ownership=False, placement_authorized=False)


def conflicts(report, start, size):
    if start < 0 or size <= 0 or start + size > 0x100000000:
        raise ValueError('invalid proposed range')
    return [r['name'] for r in report['reservations']
            if start < r['end'] and start + size > r['start']]


if __name__ == '__main__':
    import json
    import sys
    from pathlib import Path
    print(json.dumps(analyze(Path(sys.argv[1]).read_bytes()), indent=2))
