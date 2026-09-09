"""Preserve two checked AHW1 state-relocation builds; never access hardware."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from amplifi_loader_elements import parse_primary_elements
from package_ahb_bridge_probe import NEAR, package, package_archive

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--with-dsp-tx', action='store_true', help='retain fixed read-only DTX1 alongside AHW1')
    parser.add_argument('--with-service-word', action='store_true', help='include fixed SWV1 service SRAM reads')
    parser.add_argument('--with-ahb-monitor', action='store_true', help='offline candidate: move existing monitor into AHB SRAM')
    parser.add_argument('--with-callback-word', action='store_true', help='include fixed CBR1 callback-table reads')
    parser.add_argument('--with-bluetooth-word', action='store_true', help='include fixed BTR1 receive-slot reads')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    base = (ROOT/'evidence/acquisitions/u6-20260831/installed-ahb-word-image-00.bin').read_bytes()
    stock = Path('/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf').read_bytes()
    first = parse_primary_elements(base)[0]
    expected_near = base[first.file_offset_for_runtime(NEAR):first.data_end]
    results = []
    for index in (1, 2):
        build = args.output/f'build{index}'
        env = dict(os.environ, TT_BRIDGE_BUILD_DIR=str(build.resolve()),
                   TT_AHB_WORD_EXPERIMENT='1', TT_FLASH_PAGE_EXPERIMENT='0',
                   TT_TASK_SNAPSHOT_EXPERIMENT='0', TT_FLASH_METADATA_EXPERIMENT='0',
                   TT_DSP_TX_EXPERIMENT='0', TT_SERVICE_WORD_EXPERIMENT='0',
                   TT_CALLBACK_WORD_EXPERIMENT='0',
                   TT_BLUETOOTH_WORD_EXPERIMENT='0',
                   TT_AHB_MONITOR_EXPERIMENT='0',
                   TT_BRIDGE_COMPILE_ONLY='0')
        subprocess.run(['bash', str(ROOT/'tools/build_phase6_slot_bridge.sh')], env=env, check=True)
        if (build/'payload.bin').read_bytes() != expected_near:
            raise ValueError('fresh unrelocated build differs from accepted baseline')
        if args.with_dsp_tx or args.with_service_word or args.with_callback_word or args.with_bluetooth_word:
            (build/'accepted-baseline-near.bin').write_bytes(expected_near)
            env['TT_DSP_TX_EXPERIMENT'] = str(int(args.with_dsp_tx))
            env['TT_SERVICE_WORD_EXPERIMENT'] = str(int(args.with_service_word))
            env['TT_CALLBACK_WORD_EXPERIMENT'] = str(int(args.with_callback_word))
            env['TT_BLUETOOTH_WORD_EXPERIMENT'] = str(int(args.with_bluetooth_word))
            # The final linker below enforces the relocated memory ceilings.
            # Do not require the obsolete local-state layout to fit first.
            env['TT_BRIDGE_COMPILE_ONLY'] = '1'
            subprocess.run(['bash', str(ROOT/'tools/build_phase6_slot_bridge.sh')], env=env, check=True)
        elf = build/'relocated.elf'
        link_name = 'phase6-ahb-monitor-link-probe.ld' if args.with_ahb_monitor else 'phase6-ahb-state-link-probe.ld'
        subprocess.run(['ld.lld', '-T', str(ROOT/'tests'/link_name),
                        *[str(build/f'{name}.o') for name in ('host','monitor','bridge','crc')],
                        '-o', str(elf)], check=True)
        if subprocess.check_output(['llvm-nm', '--undefined-only', str(elf)]):
            raise ValueError('unresolved symbols')
        for section, name in (('.payload','near.bin'),('.ahb_state','state.bin'),('.hook','hook-relocated.bin')):
            subprocess.run(['llvm-objcopy','--dump-section',f'{section}={build/name}',str(elf)],check=True)
        hook, code, state = [(build/name).read_bytes() for name in ('hook-relocated.bin','near.bin','state.bin')]
        monitor = None
        if args.with_ahb_monitor:
            subprocess.run(['llvm-objcopy','--dump-section',f'.ahb_monitor={build/"ahb-monitor.bin"}',str(elf)],check=True)
            monitor = (build/'ahb-monitor.bin').read_bytes()
        image = package(base, hook, code, state, ahb_monitor=monitor)
        tmf = package_archive(stock, image)
        (build/'image-00-decoded.bin').write_bytes(image)
        (build/'candidate.tmf').write_bytes(tmf)
        (build/'disassembly-relocated.txt').write_bytes(subprocess.check_output(['llvm-objdump','-d',str(elf)]))
        results.append((image, tmf, code, state, monitor))
    if results[0] != results[1]:
        raise ValueError('independent candidate builds differ')
    image, tmf, code, state, monitor = results[0]
    (args.output/'rollback-image-00.bin').write_bytes(base)
    manifest = dict(format='line6-tt-ahw1-state-relocation-candidate-v1',
                    base_image_sha256=sha(base), image_sha256=sha(image), tmf_sha256=sha(tmf),
                    decoded_bytes=len(image), near_bytes=len(code), near_headroom=0x10018000-NEAR-len(code),
                    state_start='0x200020a4', state_bytes=len(state),
                    independent_builds_equal=True, hardware_accessed=False,
                    dsp_tx_enabled=args.with_dsp_tx,
                    service_word_enabled=args.with_service_word,
                    callback_word_enabled=args.with_callback_word,
                    bluetooth_word_enabled=args.with_bluetooth_word,
                    ahb_monitor_enabled=args.with_ahb_monitor,
                    ahb_monitor_bytes=len(monitor) if monitor is not None else 0,
                    installed=False, live_relocation_validated=False)
    (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))


if __name__ == '__main__':
    main()
