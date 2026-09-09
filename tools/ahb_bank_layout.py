"""Reconstructed stock AHB objects; not authorization to relocate firmware."""
from scan_alternate_sram import analyze

# Half-open extents recovered in PHASE6-ADDITIONAL-MEMORY.md. Conditions
# describe the evidence boundary, not facts established by this inventory.
OBJECTS = (
    ('iwrap_two_receive_slots', 0x20000000, 0x20000810,
     'index 0/1 and compliant UG217 MUX framing'),
    ('audio_tx_ring_metadata', 0x20000810, 0x20000838, 'stock constructor'),
    ('audio_rx_ring_samples', 0x20000838, 0x20000AD8, '168-word ring bound'),
    ('usb_capture_samples', 0x20000AD8, 0x20000BB8, 'four 56-byte slots'),
    ('audio_tx_ring_samples', 0x20000BB8, 0x20000E58, '168-word ring bound'),
    ('usb_playback_samples', 0x20000E58, 0x20000F38, 'four 56-byte slots'),
    ('audio_rx_ring_metadata', 0x20000F38, 0x20000F60, 'stock constructor'),
    ('primary_serial_rx_ring', 0x20000F60, 0x20001760,
     'record capacity 0x800; ISR/consumer bounds assume initialized intact state'),
    ('secondary_serial_rx_ring', 0x20001760, 0x20001860,
     'record capacity 0x100; ISR/consumer bounds assume initialized intact state'),
    ('primary_loader_element_3', 0x20001860, 0x200020A3, 'pinned loader geometry'),
)


def report(image):
    # Reuse the pinned image and physical geometry verification.
    regions = analyze(image)['regions']
    candidate = next(r for r in regions if r['name'] == 'ahb_first_tail_aligned')
    cursor = 0x20000000
    for name, start, end, condition in OBJECTS:
        if start != cursor or end <= start:
            raise ValueError('AHB inventory has overlap or unexplained gap')
        cursor = end
    return {
        'objects': [dict(name=n, start=a, end=b, bytes=b-a, condition=c)
                    for n, a, b, c in OBJECTS],
        'known_layout_end': cursor,
        'alignment_bytes': candidate['start'] - cursor,
        'candidate_start': candidate['start'],
        'candidate_end': candidate['end'],
        'candidate_bytes': candidate['bytes'],
        'placement_authorized': False,
        'remaining': ['computed/indirect writers outside recovered objects',
                      'extension loader and branch/ABI verification',
                      'installed-state agreement and live gates'],
    }


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.image.read_bytes()), indent=2))
