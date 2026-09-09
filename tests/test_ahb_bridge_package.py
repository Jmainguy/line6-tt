"""Fresh real bridge relink/package plus acquired TT loading; offline only."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'tests'))
from package_ahb_bridge_probe import package, package_archive, NEAR
from ahb_bridge_command_harness import verify_commands
from amplifi_loader_elements import parse_primary_elements
from test_tt_bootloader_stream_execution import test_real_stream_validator_and_loader_compose_for_ahb_extension as execute_image


@pytest.mark.parametrize('variant', ['flash-page-v5','ahb-word'])
def test_relinked_state_packages_and_survives_loader_startup(tmp_path,variant):
    base = (ROOT/f'evidence/acquisitions/u6-20260831/installed-{variant}-image-00.bin').read_bytes()
    results = []
    for index in range(2):
        build = tmp_path/str(index)
        env = dict(os.environ,TT_BRIDGE_BUILD_DIR=str(build),
                   TT_FLASH_PAGE_EXPERIMENT=str(int(variant=='flash-page-v5')),
                   TT_AHB_WORD_EXPERIMENT=str(int(variant=='ahb-word')),
                   TT_TASK_SNAPSHOT_EXPERIMENT='0',TT_FLASH_METADATA_EXPERIMENT='0',
                   TT_DSP_TX_EXPERIMENT='0',TT_SERVICE_WORD_EXPERIMENT='0',TT_BRIDGE_COMPILE_ONLY='0')
        subprocess.run(['bash',str(ROOT/'tools/build_phase6_slot_bridge.sh')],env=env,check=True,capture_output=True)
        assert hashlib.sha256((build/'payload.bin').read_bytes()).hexdigest() == hashlib.sha256(
            base[parse_primary_elements(base)[0].file_offset_for_runtime(NEAR):parse_primary_elements(base)[0].data_end]).hexdigest()
        elf = build/'relocated.elf'
        subprocess.run(['ld.lld','-T',str(ROOT/'tests/phase6-ahb-state-link-probe.ld'),
                        *[str(build/f'{name}.o') for name in ('host','monitor','bridge','crc')],'-o',str(elf)],check=True)
        for section,name in (('.payload','near'),('.ahb_state','state'),('.hook','new-hook')):
            subprocess.run(['llvm-objcopy','--dump-section',f'{section}={build/name}',str(elf)],check=True)
        hook,code,state = [(build/name).read_bytes() for name in ('new-hook','near','state')]
        assert len(state) == 548
        assert len(code) <= 2718
        result = package(base,hook,code,state)
        elements = parse_primary_elements(result)
        state_offset = elements[-1].file_offset_for_runtime(0x200020a4)
        assert result[state_offset:state_offset+548] == state
        assert result[state_offset+548:elements[-1].data_end] == bytes(3)
        assert len(result)%4 == 0
        assert len(result)-len(base) == 552
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)])
        symbols = subprocess.check_output(['llvm-nm',str(elf)],text=True)
        entry = next(int(row.split()[0],16) for row in symbols.splitlines()
                     if row.split()[-1] == 'phase6_bridge')
        results.append(result)
    assert results[0] == results[1]
    stock_tmf = Path('/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf').read_bytes()
    assert package_archive(stock_tmf,results[0]) == package_archive(stock_tmf,results[1])
    verify_commands(results[0],entry,base,ahb_word=variant=='ahb-word')
    execute_image(0,results[0])
    with pytest.raises(ValueError):
        package(base,b'bad!',code,state)
    with pytest.raises(ValueError):
        package(base,hook,code,state[:-1])
