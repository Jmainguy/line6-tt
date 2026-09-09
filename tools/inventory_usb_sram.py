"""Inventory USB SRAM gaps between known allocations, NOT certified free RAM."""
import json
import struct
from pathlib import Path

from amplifi_loader_elements import parse_primary_elements
from scan_alternate_sram import analyze as scan

BANK = (0x2000C000, 0x20010000)
KNOWN = (
    ('USB queue heads', 0x2000C800, 0x2000CB00),
    ('USB generic transfer descriptors', 0x2000D000, 0x2000D180),
    ('USB playback descriptors', 0x2000D400, 0x2000D480),
    ('USB capture descriptors', 0x2000D800, 0x2000D880),
)
# Conservative index envelopes, not a claim that endpoints 6..15 are used.
# 0x100118e4 computes 2*(ep & 15) + bool(ep & 0x80).
INDEX_ENVELOPES = (
    ('queue-head index envelope', 0x2000C800, 0x2000D000),
    ('transfer-descriptor index envelope', 0x2000D000, 0x2000D400),
)


def analyze(image):
    # Reuse the image hash and complete load-geometry checks, including SPIFI.
    bank = scan(image)['regions'][2]
    elements = parse_primary_elements(image)

    def raw(address, size):
        e = next(e for e in elements if e.destination <= address
                 and address + size <= e.runtime_end)
        offset = e.file_offset_for_runtime(address)
        return image[offset:offset + size]

    # Exact literal bases and constructor/reset geometry. Full instruction
    # interpretation remains in the existing USB/audio placement regressions.
    anchors = (
        (0x10011C38, struct.pack('<I', 0x2000D000)),
        (0x10011C40, struct.pack('<I', 0x2000C800)),
        (0x1000C524, struct.pack('<II', 0x2000D400, 0x2000D800)),
        (0x100119B4, bytes.fromhex('4f f4 40 72')),
        (0x100119C2, bytes.fromhex('4f f4 c0 72')),
        (0x1000BD8E, bytes.fromhex('20 32')),
        (0x1000BDD0, bytes.fromhex('04 29')),
        (0x10084CEC, struct.pack('<I', 0x2000DC00)),
        (0x10084EE4, struct.pack('<I', 0x2000DC00)),
        (0x10084C18, bytes.fromhex('0f 9a 34 4f 92 00 20 46 39 46 ff f7 d5 fc')),
        (0x10084EAC, bytes.fromhex('0f 9a 0d 4e 92 00 20 46 31 46 ff f7 8b fb')),
        (0x100118E4, bytes.fromhex('03 46 00 f0 0f 00 40 00 13 f0 80 0f 18 bf 01 30 70 47')),
        (0x10011A9E, bytes.fromhex('47 01 80 46 09 eb 07 05')),
        (0x1000F88A, bytes.fromhex('09 4c bf 23 23 70')),
        (0x1000F8A0, bytes.fromhex('20 1d f6 43 64 19 71 f0 9c f8 26 71')),
        (0x1000F8B0, struct.pack('<I', 0x2000C000)),
    )
    for address, expected in anchors:
        if raw(address, len(expected)) != expected:
            raise ValueError('USB allocation evidence mismatch')

    gaps = []
    cursor = BANK[0]
    for _, start, end in (*KNOWN, ('end', BANK[1], BANK[1])):
        if cursor < start:
            hits = [h for h in bank['literal_candidates']
                    if cursor <= h['value'] < start]
            gaps.append(dict(start=cursor, end=start, bytes=start-cursor,
                             literal_candidates=hits))
        cursor = end
    return dict(
        bank_start=BANK[0], bank_end=BANK[1],
        known_allocations=[dict(name=n, start=a, end=b) for n, a, b in KNOWN],
        gaps_between_known_allocations=gaps,
        largest_gap_bytes=max(g['bytes'] for g in gaps),
        descriptor_index_envelopes=[dict(name=n, start=a, end=b)
                                    for n, a, b in INDEX_ENVELOPES],
        priority_audit_leads=[dict(start=a, end=b, bytes=b-a,
            literal_candidates=[h for h in bank['literal_candidates']
                                if a <= h['value'] < b])
            for a, b in ((0x2000D480, 0x2000D800), (0x2000D880, 0x2000DC00))],
        unresolved_stock_buffers=[dict(
            start=0x2000DC00, end=None,
            reason='Update command paths pass a received word count times four. Concrete USB reader 0x1000b7bc repeats ring copies until the requested total is satisfied; no total capacity clamp was found in these paths.',
            call_sites=[0x10084C22, 0x10084EB6]), dict(
            start=0x2000C000, end=None,
            reason='Stock packet builder 0x1000f888 writes a four-byte header, copies the supplied payload, and writes a trailer at base + length + 4. No local capacity clamp; caller maximum is not established.',
            writer=0x1000F888)],
        conservative_exclusions=[dict(start=a, end=b, reason=n)
            for n, a, b in INDEX_ENVELOPES] + [dict(start=0x2000DC00, end=BANK[1],
            reason='With stock update reader unchanged, no safe upper extent established.'),
            dict(start=0x2000C000, end=0x2000C800,
            reason='Packet scratch begins here; no proven unused suffix. Exclusion is not a proved allocation extent.')],
        etb_config_address=0x40043128, required_etb_config_bit0=1,
        placement_authorized=False,
        caveats=[
            'Gaps exclude only the mapped allocations, not every runtime owner.',
            'The largest geometric gap contains a positively identified stock buffer at 0x2000dc00.',
            'Literal hits can be instruction bytes; absence misses computed and DMA accesses.',
            'ETB mode reserves the entire bank; current configuration is not acquired.',
            'No loader delivery, execution, ownership or live stability proof.',
        ])


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.image.read_bytes()), indent=2))
