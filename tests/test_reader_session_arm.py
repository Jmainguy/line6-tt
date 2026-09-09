"""Offline guarded session linkage, not interrupt timing or live USB proof."""
import re
import struct
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target


def test_reader_session_arm():
    builds = []
    for _ in range(2):
        output = subprocess.check_output(['bash', str(ROOT/'tools/build_ahb_state_probe.sh'),
                                          '--with-session-core'], text=True)
        builds.append(Path(output.split('Offline state probe: ')[1].strip()))
    first, second = builds
    for name, size in (('ahb-code.bin',2944),('reader-code.bin',852),
                       ('ahb-state.bin',836),('ahb-experimental-code.bin',2806),
                       ('usb_reset_patch.bin',4)):
        data = (first/name).read_bytes()
        assert len(data) == size and data == (second/name).read_bytes()
    assert (first/'ahb-state.bin').read_bytes() == b'TTB3'+bytes(832)
    layout = (first/'ahb-layout.txt').read_text()
    assert re.search(r'200023d4\s+20\s+OBJECT\s+LOCAL.*tt_probe_session',layout)
    assert 'There are no relocations' in layout
    assert 0x20002400+2806 == 0x20002ef6 < 0x20004000
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    dis = (first/'ahb-disassembly.txt').read_text()
    near = (first/'ahb-code.bin').read_bytes()
    patch = (first/'usb_reset_patch.bin').read_bytes()
    # A BL sets LR to the stock continuation 100125ba|1. The hook preserves
    # that LR and tail-branches to stock reset, with no extra return frame.
    assert branch_target(0x100125b6,*struct.unpack('<HH',patch)) == 0x10017d1c
    hook = near[0x10017d1c-0x1001731c:0x10017d2c-0x1001731c]
    assert hook[:4] == bytes.fromhex('2de90f50')
    assert hook[8:12] == bytes.fromhex('bde80f50')
    assert branch_target(0x10017d20,*struct.unpack_from('<HH',hook,4)) == 0x10017e88
    assert branch_target(0x10017d28,*struct.unpack_from('<HH',hook,12),include_tail=True) == 0x10011914
    thunk = dis.split('<__Thumbv7ABSLongThunk_tt_probe_policy_revoke>:')[1].split('\n\n')[0]
    assert 'movt\tr12, #0x2000' in thunk and 'bx\tr12' in thunk
    for name in ('session_open','session_status','session_receipt','session_result','session_latest_result',
                 'policy_prepare','policy_revoke','policy_submit'):
        body = dis.split(f'<tt_probe_{name}>:')[1].split('\n\n')[0]
        assert body.count('mrs') == 1 and body.count('cpsid i') == 1
        assert body.index('mrs') < body.index('cpsid') < body.index('msr')
        assert re.search(r'dmb\s+sy\n[^\n]*\bmsr\s+primask',body)
        assert 'cpsie' not in body
    prepare = dis.split('<tt_probe_policy_prepare>:')[1].split('\n\n')[0]
    assert prepare.index('cpsid') < prepare.index('<tt_session_matches>') < prepare.index('<tt_prepare_le32>')
    submit = dis.split('<tt_probe_policy_submit>:')[1].split('\n\n')[0]
    assert submit.index('cpsid') < submit.index('<tt_session_matches>') < submit.index('<tt_prepare_le32>') < submit.index('<tt_read_poll>')
    assert 'cmp\tr1, #0x18' in submit  # exact 24-byte envelope
    assert '0x31584452' in submit  # RDX1 literal
    match = dis.split('<tt_session_matches>:')[1].split('\n\n')[0]
    assert match.count('ldrb') == 2 and 'cmp\tr3, #0x10' in match
    decoder = dis.split('<tt_prepare_le32>:')[1].split('\n\n')[0]
    assert decoder.count('ldrb') == 4
    receipt = dis.split('<tt_probe_session_receipt>:')[1].split('\n\n')[0]
    result = dis.split('<tt_probe_session_result>:')[1].split('\n\n')[0]
    assert '0x31414452' in receipt and '0x31524452' in result
    assert not re.search(r'\sblx?\s',receipt)
    assert result.index('cpsid') < result.index('cmp\tr0, #0x1') < result.index('<tt_read_poll>')
    assert all('<tt_read_poll>' in call for call in re.findall(r'\sblx?\s+[^\n]+',result))
    latest = dis.split('<tt_probe_session_latest_result>:')[1].split('\n\n')[0]
    assert latest.index('cpsid') < latest.index('ldr\tr0, [r0, #0xc]') < latest.index('<tt_probe_session_result>') < latest.index('msr')
    assert '0x200023c4' in latest  # private transaction journal
    router = dis.split('<tt_probe_reader_dispatch>:')[1].split('\n\n')[0]
    calls = re.findall(r'\sbl\s+[^\n]*<([^>]+)>',router)
    assert set(calls) == {'tt_probe_session_open','tt_probe_session_status',
                         'tt_probe_policy_prepare','tt_probe_session_receipt',
                         'tt_probe_session_latest_result',
                         '__Thumbv7ABSLongThunk_tt_probe_submit_and_kick'}
    assert len(calls) == 6 and '\tblx\t' not in router
    assert '\t32\tstatic' in (first/'reader_dispatch.su').read_text()
    kick_thunk = dis.split('<__Thumbv7ABSLongThunk_tt_probe_submit_and_kick>:')[1].split('\n\n')[0]
    assert 'movt\tr12, #0x1001' in kick_thunk and 'bx\tr12' in kick_thunk
    kick = dis.split('<tt_probe_submit_and_kick>:')[1].split('\n\n')[0]
    # Before first BL only PUSH: original r0/r1 envelope/length forwarded intact.
    prefix = kick.split('\tbl\t',1)[0]
    assert 'push' in prefix and 'mov' not in prefix
    assert kick.index('cmp\tr0, #0x10') < kick.index('cpsid')
    assert '\t16\tstatic' in (first/'read_kick.su').read_text()
    revoke = dis.split('<tt_probe_policy_revoke>:')[1].split('\n\n')[0]
    assert '0x200023d4' in revoke and 'movs\tr4, #0x2' in revoke
    assert revoke.index('cpsid') < revoke.index('str\tr4, [r5]') < revoke.index('msr')
    assert revoke.count('cbnz') == 4 and 'cbz\tr1, 0x20002852' in revoke
    assert revoke.index('cbz\tr1') < revoke.index('str\tr6, [r4]')
    frames = {line.split('\t')[0].rsplit(':',1)[1]:int(line.split('\t')[1])
              for line in (first/'read_policy.su').read_text().splitlines()}
    assert frames == {'tt_probe_session_open':16,'tt_probe_session_status':28,
                      'tt_probe_session_receipt':40,'tt_probe_session_result':48,
                      'tt_probe_session_latest_result':8,
                      'tt_probe_policy_prepare':72,'tt_probe_policy_revoke':16,
                      'tt_probe_policy_submit':40,'tt_session_matches':16,
                      'tt_prepare_le32':0,'tt_read_poll':0}
    cancel_frames = {line.split('\t')[0].rsplit(':',1)[1]:int(line.split('\t')[1])
                     for line in (first/'reader_cancel.su').read_text().splitlines()}
    assert cancel_frames == {'tt_probe_cancel_begin':16,'tt_probe_cancel_step':16}
    for name in cancel_frames:
        body = dis.split(f'<{name}>:')[1].split('\n\n')[0]
        # No calls, literal MMIO addresses or hidden runtime dependencies.
        assert not re.search(r'\sblx?\s|\.word|\bbx\b',body)
        instructions = []
        for line in body.splitlines():
            match = re.match(r'([0-9a-f]+):[^\t]*\t([^\s]+)\s*(.*)',line)
            if match:
                instructions.append((int(match[1],16),match[2],match[3]))
        assert instructions
        edges = {}
        for index,(address,op,args) in enumerate(instructions):
            if op.startswith('pop') and 'pc' in args:
                edges[address] = []
                continue
            targets = []
            if op in ('b','beq','bne','bmi','ble','bhi','blo','cbz','cbnz'):
                targets.append(int(re.search(r'0x([0-9a-f]+)',args)[1],16))
            if op != 'b':
                assert index+1<len(instructions)
                targets.append(instructions[index+1][0])
            edges[address] = targets
        # Some branches go backward to shared returns. Prove acyclicity,
        # rather than incorrectly treating every backward branch as a loop.
        visited, active = set(), set()
        def visit(address):
            assert address in edges and address not in active
            if address in visited:
                return
            active.add(address)
            for target in edges[address]:
                visit(target)
            active.remove(address)
            visited.add(address)
        visit(instructions[0][0])
        assert len(visited)==len(instructions)
