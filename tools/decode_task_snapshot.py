"""Bounded interpretation of a supplied stock-layout task table, never live pointers."""
import hashlib
import re
import struct

from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

COUNT, STRIDE = 16, 44


def decode_transcript(image, text):
    """Strictly parse one complete native task-snapshot output, offline."""
    lines = text.splitlines()
    if len(lines) != 19 or lines[0] != 'atomic=false task_creation_authorized=false':
        raise ValueError('expected one complete native task snapshot')

    def words(line, prefix, count):
        match = re.fullmatch(re.escape(prefix) + r'\[([0-9a-f]{8}(?:, [0-9a-f]{8})*)\]', line)
        if match is None:
            raise ValueError('invalid native snapshot line')
        values = [int(word, 16) for word in match[1].split(', ')]
        if len(values) != count:
            raise ValueError('wrong word count')
        return values

    before = words(lines[1], 'metadata_before_raw=', 3)
    rows = [words(lines[2 + i], f'task={i} raw=', 11) for i in range(COUNT)]
    after = words(lines[18], 'metadata_after_raw=', 3)
    table = b''.join(struct.pack('<11I', *row) for row in rows)
    report = dict(metadata_before_raw=before, metadata_after_raw=after,
                  metadata_equal=before == after, raw_records=rows,
                  table_sha256=hashlib.sha256(table).hexdigest(), atomic=False,
                  task_creation_authorized=False)
    # Retain the raw observation even if scheduler mutations make it inconsistent.
    try:
        report['decoded'] = decode(image, table, before[2], before[1])
    except ValueError as error:
        report['decode_error'] = str(error)
    return report


def layout(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    elements = parse_primary_elements(image)

    def word(address):
        element = next(e for e in elements if e.destination <= address
                       and address + 4 <= e.runtime_end)
        return struct.unpack_from('<I', image, element.file_offset_for_runtime(address))[0]

    base = word(0x10016848)
    if base != word(0x1000939C):
        raise ValueError('task accessor and allocator disagree')
    idle = word(0x10009590)
    if idle != base + COUNT * STRIDE:
        raise ValueError('startup idle record and regular task table disagree')
    return dict(base=base, count=COUNT, stride=STRIDE, size=COUNT * STRIDE,
                current_index_address=word(0x10016844), head_address=word(0x10016830),
                idle_record_address=idle, idle_record_size=STRIDE,
                idle_pointer_address=word(0x1000958C),
                idle_entry_pointer=word(0x100095A0),
                idle_stack_address=word(0x1000959C), idle_stack_size=0x50,
                idle_record_in_snapshot=False)


def decode(image, table, head, current_index):
    geometry = layout(image)
    if len(table) != geometry['size']:
        raise ValueError('task table must contain exactly 704 bytes')
    if not 0 <= current_index < COUNT:
        raise ValueError('current task index outside fixed table')
    rows = [struct.unpack_from('<11I', table, i * STRIDE) for i in range(COUNT)]
    base = geometry['base']
    slots = {base + i * STRIDE: i for i in range(COUNT)}
    visited, ordered = set(), []
    pointer = head
    while pointer:
        if pointer not in slots:
            raise ValueError('task link outside aligned fixed slots')
        slot = slots[pointer]
        if slot in visited:
            raise ValueError('task list cycle')
        visited.add(slot)
        row = rows[slot]
        if not row[4] & 1:
            raise ValueError('linked task lacks allocation bit')
        ordered.append(slot)
        pointer = row[10]
    allocated = {i for i, row in enumerate(rows) if row[4] & 1}
    if allocated != visited:
        raise ValueError('allocated slots and linked list disagree')
    if current_index not in allocated:
        raise ValueError('current task is not allocated')
    return dict(layout=geometry, list_order=ordered, current_index=current_index,
                records=[dict(slot=i, address=base + i * STRIDE,
                              raw_words=list(row), allocated=bool(row[4] & 1),
                              saved_stack_pointer_raw=row[0], stack_end_raw=row[1],
                              wait_pointer_raw=row[2], flags_raw=row[4],
                              scheduling_field_raw=row[6], entry_pointer_raw=row[7],
                              userdata_pointer_raw=row[9]) for i, row in enumerate(rows)],
                atomic=False, live_validated=False, task_creation_authorized=False,
                caveat='Snapshot consistency is not task liveness or permission to reuse an unallocated slot.')


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Offline-only native task-snapshot decoder')
    parser.add_argument('stock_image', type=Path)
    parser.add_argument('transcript', type=Path)
    args = parser.parse_args()
    print(json.dumps(decode_transcript(args.stock_image.read_bytes(),
                                     args.transcript.read_text()), indent=2))
