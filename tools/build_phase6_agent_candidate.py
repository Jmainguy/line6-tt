"""Build the deterministic update-bridge plus fixed-window agent-loader candidate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from amplifi_firmware import refresh_checksums
from amplifi_loader_elements import parse_primary_elements
from package_ahb_bridge_probe import package_archive, NEAR
from probe_ahb_element_extension import extend_for_offline_test

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'evidence/acquisitions/u6-20260831/installed-ahb-word-image-00.bin'
STOCK_TMF = Path('/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf')


def sha(data): return hashlib.sha256(data).hexdigest()


def compile_once(path):
    path.mkdir(parents=True)
    common = ['--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz','-flto','-ffreestanding',
              '-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables']
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-c',
                    str(ROOT/'firmware/phase6-agent-loader-host.S'),'-o',str(path/'host.o')],check=True)
    for source, name, defines in [
        ('phase6-agent-loader.c','loader.o',[]),
        ('phase6-slot-bridge.c','bridge.o',['-DPHASE6_UPDATE_ONLY']),
        ('tt-crc32.c','crc.o',[])]:
        subprocess.run(['clang',*common,*defines,'-c',str(ROOT/'firmware'/source),'-o',str(path/name)],check=True)
    elf=path/'candidate.elf'
    subprocess.run(['ld.lld','-T',str(ROOT/'firmware/phase6-agent-loader-host.ld'),
                    *[str(path/n) for n in ('host.o','loader.o','bridge.o','crc.o')],'-o',str(elf)],check=True)
    for section,name in [('.hook','hook.bin'),('.payload','payload.bin'),('.ahb_state','state.bin')]:
        subprocess.run(['llvm-objcopy','--dump-section',f'{section}={path/name}',str(elf)],check=True)
    subprocess.run(['llvm-objdump','-d',str(elf)],stdout=(path/'disassembly.txt').open('wb'),check=True)
    return tuple((path/name).read_bytes() for name in ('hook.bin','payload.bin','state.bin'))


def package(base, hook, code, state):
    original=parse_primary_elements(base)
    first=original[0]
    tail=state+bytes((-(1+len(state)))%4)
    image=bytearray(extend_for_offline_test(base,tail))
    elements=parse_primary_elements(image)
    hook_offset=first.file_offset_for_runtime(0x1000b97c)
    image[hook_offset:hook_offset+4]=hook
    code_offset=first.file_offset_for_runtime(NEAR)
    image[code_offset:first.data_end]=code+bytes(first.runtime_end-NEAR-len(code))
    result=refresh_checksums(bytes(image))
    assert elements[:2] == original[:2]
    assert result[first.data_offset:code_offset] == base[first.data_offset:code_offset]
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args(); args.output.mkdir(parents=True,exist_ok=False)
    base=BASE.read_bytes(); stock=STOCK_TMF.read_bytes(); builds=[]
    for n in (1,2): builds.append(compile_once(args.output/f'build{n}'))
    if builds[0] != builds[1]: raise ValueError('independent builds differ')
    hook,code,state=builds[0]
    image=package(base,hook,code,state); tmf=package_archive(stock,image)
    (args.output/'image-00-decoded.bin').write_bytes(image)
    (args.output/'candidate.tmf').write_bytes(tmf)
    (args.output/'rollback-image-00.bin').write_bytes(base)
    # Also publish the separately deterministic first agent artifact.
    agent_dir=args.output/'agent'
    env=dict(os.environ,TT_AGENT_BUILD_DIR=str(agent_dir))
    subprocess.run(['bash',str(ROOT/'tools/build_phase6_agent_loader.sh')],env=env,check=True)
    agent=(agent_dir/'noop-agent.bin').read_bytes()
    manifest=dict(format='line6-tt-agent-loader-v1',base_sha256=sha(base),image_sha256=sha(image),
      tmf_sha256=sha(tmf),hook_bytes=len(hook),permanent_code_bytes=len(code),state_bytes=len(state),
      near_headroom=0x10018000-NEAR-len(code),agent_window_start='0x20002400',agent_window_end='0x20004000',
      noop_agent_bytes=len(agent),noop_agent_sha256=sha(agent),independent_builds_equal=True,
      update_bridge_retained=True,installed=False,live_validated=False)
    (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))


if __name__ == '__main__': main()
