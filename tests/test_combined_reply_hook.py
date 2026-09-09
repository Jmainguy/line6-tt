"""Offline real-helper placement and ABI checks, not live ARM execution."""
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from scan_thumb_calls import branch_target


def test_combined_reply_hook():
    builds = []
    for _ in range(2):
        output = subprocess.check_output(['bash', str(ROOT / 'tools/build_ahb_state_probe.sh'),
                                          '--with-reply-hook'], text=True)
        builds.append(Path(output.split('Offline state probe: ')[1].strip()))
    first, second = builds
    for filename in ('ahb-hook.bin', 'ahb-code.bin', 'ahb-state.bin', 'reader-code.bin',
                     'id_patch.bin', 'reply_patch.bin', 'fixed_patch.bin',
                     'streamed_patch.bin', 'notification_patch.bin', 'close_patch.bin', 'model_patch.bin'):
        assert (first / filename).read_bytes() == (second / filename).read_bytes()
    assert len((first / 'ahb-code.bin').read_bytes()) == 2906
    assert (first / 'ahb-state.bin').read_bytes() == b'TTB3' + bytes(812)
    reader = (first / 'reader-code.bin').read_bytes()
    assert len(reader) == 1732
    patch = (first / 'reply_patch.bin').read_bytes()
    assert len(patch) == 4
    assert branch_target(0x10082fe8, *struct.unpack('<HH', patch), include_tail=True) == 0x10089f8c
    hook = reader[0x10089f8c - 0x10089930:0x10089fb2 - 0x10089930]
    targets = [branch_target(0x10089f8c + i, *struct.unpack_from('<HH', hook, i), include_tail=True)
               for i in range(0, len(hook) - 3, 2)]
    assert all(address in targets for address in (0x10089a1c, 0x10082fec, 0x1008301c))
    dis = (first / 'ahb-disassembly.txt').read_text()
    near = (first / 'ahb-code.bin').read_bytes()
    kick = near[0x10017d94-0x1001731c:0x10017dd8-0x1001731c]
    for offset, address in ((2, 0x10089da0), (40, 0x1000a1e8), (46, 0x10089d50)):
        assert branch_target(0x10017d94+offset, *struct.unpack_from('<HH', kick, offset)) == address
    # Result !=16 skips all scheduling/masking and returns the original result.
    assert kick[8:12] == bytes.fromhex('102816d1')
    assert 0x10017d9e + 4 + 0x16*2 == 0x10017dce
    assert kick[58:62] == bytes.fromhex('2046b0bd')
    kick_body = dis.split('<tt_probe_submit_and_kick>:')[1].split('\n\n')[0]
    assert kick_body.count('primask') == 2 and kick_body.count('cpsid i') == 1
    assert kick_body.index('<tt_probe_policy_submit>') < kick_body.index('cpsid')
    assert 'movs\tr1, #0x0' in kick_body  # publish all queued bytes, no threshold wait
    assert re.search(r'dmb\s+sy\n[^\n]*\bmsr\s+primask', kick_body)
    assert '\t16\tstatic' in (first / 'read_kick.su').read_text()
    result_body = dis.split('<tt_probe_result>:')[1].split('\n\n')[0]
    assert result_body.count('primask') == 2 and result_body.count('cpsid i') == 1
    assert re.search(r'dmb\s+sy\n[^\n]*\bmsr\s+primask', result_body)
    assert not re.search(r'\sblx?\s', result_body)
    assert '\t20\tstatic' in (first / 'read_snapshot.su').read_text()
    assert re.search(r'10017d1d\s+120\s+FUNC\s+GLOBAL\s+DEFAULT\s+2\s+tt_probe_result',
                     (first / 'ahb-layout.txt').read_text())
    helper = dis.split('<tt_probe_reply_dispatch>:')[1].split('\n\n')[0]
    assert helper.count('primask') == 2 and helper.count('cpsid i') == 1
    assert helper.count('dmb') == 1 and 'cpsie' not in helper
    assert helper.index('mrs') < helper.index('cpsid') < helper.index('dmb') < helper.index('msr')
    assert not re.search(r'\sblx?\s', helper)
    for name in ('prepare', 'revoke', 'submit'):
        body = dis.split(f'<tt_probe_policy_{name}>:')[1].split('\n\n')[0]
        assert body.count('primask') == 2 and body.count('cpsid i') == 1
        assert 'cpsie' not in body
        assert body.index('mrs') < body.index('cpsid') < body.index('msr')
        # Machine layout puts the common epilogue before some success blocks;
        # require the exit barrier immediately before restore, not last in text.
        assert re.search(r'dmb\s+sy\n[^\n]*\bmsr\s+primask', body)
        if name == 'submit':
            # Only internal zero-stack poll may be called under exclusion.
            calls = re.findall(r'\sblx?\s+[^\n]+', body)
            assert calls and all('<tt_read_poll>' in call for call in calls)
            assert body.count('dmb') == 2  # publication plus exit
    frames = {line.split('\t')[0].split(':')[-1]: int(line.split('\t')[1])
              for line in (first / 'read_policy.su').read_text().splitlines()}
    assert frames == {'tt_probe_policy_prepare': 68, 'tt_probe_policy_revoke': 8,
                      'tt_probe_policy_submit': 40, 'tt_read_poll': 0}
    assert '08000010' in reader.hex()  # fixed RAM clock literal
    assert '\t40\tstatic' in (first / 'reply.su').read_text()
    assert 'There are no relocations' in (first / 'ahb-layout.txt').read_text()
    assert re.search(r'200023b4\s+16\s+OBJECT\s+LOCAL\s+DEFAULT\s+11\s+tt_probe_prepared_frame',
                     (first / 'ahb-layout.txt').read_text())
    for name in ('prepare', 'submit'):
        body = dis.split(f'<tt_probe_policy_{name}>:')[1].split('\n\n')[0]
        assert '0x200023b4' in body  # both use owner storage, not caller buffer
    submit = dis.split('<tt_probe_policy_submit>:')[1].split('\n\n')[0]
    assert '0x10003f74' in submit and '0x10008a0c' in submit
    # Compiler uses binding-base-relative addressing for fixed stream state.
    assert 'ldr.w\tr0, [r7, #0x1c4]' in submit
    assert 'cmp\tr0, #0x3' in submit
    assert submit.index('cpsid') < submit.index('ldr\tr1, [r7]')
    assert submit.index('cmp\tr1, r0') < submit.index('ldr.w\tr0, [r7, #0x1c4]')
    close_patch = (first / 'close_patch.bin').read_bytes()
    assert len(close_patch) == 4
    assert branch_target(0x100829d6, *struct.unpack('<HH', close_patch), include_tail=True) == 0x10089fb4
    close = reader[0x10089fb4 - 0x10089930:0x10089fd4 - 0x10089930]
    assert close[:14] == bytes.fromhex('2de90f50054b984201d1fff7c7fe')
    assert close[14:22] == bytes.fromhex('bde80f5000234360')
    assert branch_target(0x10089fbe, *struct.unpack_from('<HH', close, 10)) == 0x10089d50
    assert branch_target(0x10089fca, *struct.unpack_from('<HH', close, 22), include_tail=True) == 0x100829da
    assert close[-4:] == struct.pack('<I', 0x10003f70)
    # Conditional branch skips revocation for other proxies and joins at POP.
    halfword = struct.unpack_from('<H', close, 8)[0]
    assert halfword == 0xd101 and 0x10089fbc + 4 + 2 == 0x10089fc2
    model_patch = (first / 'model_patch.bin').read_bytes()
    assert len(model_patch) == 4
    assert branch_target(0x10082bd4, *struct.unpack('<HH', model_patch), include_tail=True) == 0x10089fd4
    model = reader[0x10089fd4 - 0x10089930:]
    assert model[:12] == bytes.fromhex('2de90f500268054b9a4201d1')
    assert branch_target(0x10089fe0, *struct.unpack_from('<HH', model, 12)) == 0x10089d50
    assert model[16:24] == bytes.fromhex('bde80f502de9ff41')
    assert branch_target(0x10089fec, *struct.unpack_from('<HH', model, 24), include_tail=True) == 0x10082bd8
    assert model[-4:] == struct.pack('<I', 0x10003f60)
    layout = (first / 'ahb-layout.txt').read_text()
    # Clang scalarizes the private journal into four initialized words.
    for index in range(4):
        assert re.search(f'{0x200023c4 + 4*index:08x}' + r'\s+4\s+OBJECT\s+LOCAL\s+DEFAULT\s+11\s+tt_probe_transaction\.' + str(index), layout)
