import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_instance_and_ticket_logic(tmp_path):
    binary = tmp_path / 'instance'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'), str(ROOT / 'tests/frame_instance_test.c'),
                    '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=5)


def test_arm_helpers_restore_saved_interrupt_mask(tmp_path):
    obj = tmp_path / 'helpers.o'
    subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                    '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin',
                    '-fstack-usage', '-I', str(ROOT / 'firmware'), '-c',
                    str(ROOT / 'tests/frame_hook_helpers_probe.c'), '-o', str(obj)],
                   check=True)
    dis = subprocess.check_output(['llvm-objdump', '-dr', str(obj)], text=True)
    for name in ('enter', 'exit'):
        body = dis.split(f'<tt_probe_hook_{name}>:')[1].split('\n\n')[0]
        assert body.count('primask') == 2
        assert body.count('cpsid i') == 1
        assert body.count('dmb') == 1
        assert 'cpsie' not in body  # must not unconditionally enable interrupts
        assert 'R_ARM_THM_CALL' not in body
        assert body.index('mrs') < body.index('cpsid') < body.index('dmb') < body.index('msr')
