"""Read-only section capacity audit; no placement or flash authorization.

Measures two ELF builds in the same candidate SPIFI tail. Addition means
literal coexistence, not guessed equivalence/replacement of existing helpers.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

START, END = 0x1402D100, 0x14030000

def sections(path):
    rows = []
    for line in subprocess.check_output(['llvm-size', '-A', str(path)], text=True).splitlines():
        parts = line.split()
        if len(parts) != 3 or not parts[0].startswith('.'):
            continue
        name, size, address = parts
        size, address = int(size), int(address)
        if size and address < END and address + size > START:
            if address < START or address + size > END:
                raise ValueError(f'{name} crosses candidate region')
            rows.append({'name': name, 'start': address, 'end': address + size, 'bytes': size})
    rows.sort(key=lambda row: row['start'])
    if any(a['end'] > b['start'] for a, b in zip(rows, rows[1:])):
        raise ValueError('input ELF has overlapping sections')
    return rows

def audit(base, extra):
    old, new = sections(base), sections(extra)
    if not old or not new:
        raise ValueError('both inputs must contain candidate-region sections')
    used, additional = sum(r['bytes'] for r in old), sum(r['bytes'] for r in new)
    gaps = []
    cursor = START
    for row in old:
        if cursor < row['start']:
            gaps.append({'start': cursor, 'end': row['start'], 'bytes': row['start']-cursor})
        cursor = row['end']
    if cursor < END:
        gaps.append({'start': cursor, 'end': END, 'bytes': END-cursor})
    return {
        'base_sha256': hashlib.sha256(Path(base).read_bytes()).hexdigest(),
        'addition_sha256': hashlib.sha256(Path(extra).read_bytes()).hexdigest(),
        'region_start': START, 'region_end': END, 'capacity_bytes': END-START,
        'base_bytes': used, 'base_free_bytes': END-START-used,
        'additional_bytes': additional, 'additive_deficit_bytes': max(0, used+additional-(END-START)),
        'base_gaps': gaps,
        'collisions': [{'base': a['name'], 'addition': b['name'],
                        'bytes': min(a['end'], b['end'])-max(a['start'], b['start'])}
                       for a in old for b in new if a['start'] < b['end'] and b['start'] < a['end']],
        'replacement_credit_bytes': 0,
        'placement_authorized': False,
    }

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('addition', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.base, args.addition), indent=2))
