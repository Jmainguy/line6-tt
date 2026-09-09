import struct
import re
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from scan_ahb_bitband import ALIAS_START, ALIAS_END, analyze, scan_payload


def test_alias_geometry_and_all_source_alignments():
    assert (ALIAS_START, ALIAS_END) == (0x22041480, 0x22080000)
    for offset in range(4):
        for bit in range(8):
            blob = bytes(offset) + struct.pack('<I', ALIAS_START + bit*4)
            hits = scan_payload(blob, 0x10000000, 0x60)
            hit = next(h for h in hits if h['runtime'] == 0x10000000+offset)
            assert hit['file_offset'] == 0x60+offset
            assert hit['byte_address'] == 0x200020A4 and hit['bit'] == bit
            assert hit['word_aligned'] and not hit['one_past_end']
    assert scan_payload(struct.pack('<I', ALIAS_END), 0, 0)[0]['one_past_end']
    assert not scan_payload(struct.pack('<I', ALIAS_START-1), 0, 0)
    # Do not join across payload boundaries to invent a literal.
    word = struct.pack('<I', ALIAS_START)
    assert not scan_payload(word[:2], 0, 0)
    assert not scan_payload(word[2:], 2, 2)


def test_pinned_stock_alias_scan():
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    report = analyze(image)
    assert report['placement_authorized'] is False
    assert len(report['literal_candidates']) == 96
    assert sum(h['word_aligned'] for h in report['literal_candidates']) == 24
    for hit in report['literal_candidates']:
        assert ALIAS_START <= hit['value'] <= ALIAS_END
    with pytest.raises(ValueError):
        analyze(image[:-1])


def test_recorded_site_classification_matches_stock():
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    hits = analyze(image)['literal_candidates']
    export = (ROOT/'evidence/derived/firmware/phase6/ahb-bitband-literal-sites.txt').read_text()
    sites = re.findall(r'^SITE ([0-9a-f]+) value=([0-9a-f]+)', export, re.M)
    assert [(int(a,16),int(v,16)) for a,v in sites] == [(h['runtime'],h['value']) for h in hits]
    unknown = [int(block.split()[0],16) for block in export.split('SITE ')[1:]
               if 'instruction=none' in block]
    assert unknown == [0x14010e98,0x14010ecc,0x14010f04,0x14010f32,
                       0x14010f66,0x14010f94,0x14010fca,0x14011000]
    # Recorded references are control-flow references, not literal reads.
    types = re.findall(r'type=(\w+)', export)
    assert set(types) == {'UNCONDITIONAL_CALL','CONDITIONAL_JUMP',
                          'UNCONDITIONAL_JUMP','COMPUTED_JUMP'}


def test_secondary_candidates_decode_as_branch_then_movs():
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    hits = {h['runtime']: h for h in analyze(image)['literal_candidates']}
    targets = {0x14010e98:0x14011090, 0x14010ecc:0x14010e56,
               0x14010f04:0x14011096, 0x14010f32:0x14011096,
               0x14010f66:0x14011016, 0x14010f94:0x14011096,
               0x14010fca:0x14011090, 0x14011000:0x14011016}
    export = (ROOT/'evidence/derived/firmware/phase6/ahb-bitband-secondary-sites.txt').read_text()
    following = (ROOT/'evidence/derived/firmware/phase6/ahb-bitband-secondary-raw.txt').read_text()
    for address,target in targets.items():
        offset = hits[address]['file_offset']
        branch,movs = struct.unpack_from('<HH', image, offset)
        assert movs == 0x2204  # MOVS r2,#4, NOT a pointer high halfword
        if address == 0x14010fca:
            assert branch & 0xff00 == 0xdb00  # BLT imm8
            displacement = branch & 0xff
            if displacement & 0x80:
                displacement -= 0x100
            mnemonic = 'blt'
        else:
            assert branch & 0xf800 == 0xe000  # B imm11
            displacement = branch & 0x7ff
            if displacement & 0x400:
                displacement -= 0x800
            mnemonic = 'b'
        assert address + 4 + displacement*2 == target
        assert f'instruction={address:x} {mnemonic} 0x{target:x}' in export
        assert f'{address+2:x}: 04 22  movs r2,#0x4' in following
    # Forced decoding is not a reachability/code-as-data exclusion proof.
