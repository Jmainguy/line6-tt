"""Decode a supplied fixed pool copy; never dereference live/external pointers."""
import struct
from property_cache_layout import analyze


def decode(stock_image, head, storage_copy):
    geometry = next(p for p in analyze(stock_image)['pools'] if p['name'] == 'pending')
    if len(storage_copy) != geometry['storage_size']:
        raise ValueError('pending pool copy must have exact fixed size')
    slots = {address: index for index, address in enumerate(geometry['record_addresses'])}
    records, seen, ids = [], set(), set()
    pointer = head
    while pointer:
        if pointer not in slots:
            raise ValueError('link outside exact initial pool slots')
        if pointer in seen:
            raise ValueError('cycle/repeated slot in pending snapshot')
        if len(records) >= geometry['initial_count']:
            raise ValueError('pending traversal bound exceeded')
        seen.add(pointer)
        raw = struct.unpack_from('<6I', storage_copy, pointer - geometry['storage'])
        result, request_id, value_pointer, count, maximum, next_pointer = raw
        if request_id in (0, 0xffffffff) or request_id in ids:
            raise ValueError('reserved/duplicate pending request ID')
        if maximum != 1 or count > 1:
            raise ValueError('unexpected pending notification geometry')
        ids.add(request_id)
        records.append(dict(slot=slots[pointer], address=pointer, raw_words=list(raw),
                            request_id=request_id, result_raw=result,
                            value_pointer_raw=value_pointer, notification_count=count,
                            completion='unknown'))
        pointer = next_pointer
    return dict(records=records, atomic=False, live_validated=False,
                scope='Structural validity only; unlinked slots and pointed-to values are not interpreted.')
