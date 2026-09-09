"""Static ARM wrapper layout tests, not CPU emulation or stock-hook proof."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_arm_wrapper_assembly_and_argument_layout(tmp_path):
    obj = tmp_path / 'hook.o'
    subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                    '-mthumb', '-c', str(ROOT / 'tests/frame_hook_abi_probe.S'),
                    '-o', str(obj)], check=True)
    dis = subprocess.check_output(['llvm-objdump', '-dr', str(obj)], text=True)
    for name, words, target in (
        ('fixed', 1, 'fixed'), ('streamed', 3, 'streamed'),
        ('notification', 2, 'notification'),
    ):
        body = dis.split(f'<tt_probe_{name}_hook>:')[1].split('\n\n')[0]
        assert body.count('R_ARM_THM_CALL') == 3
        assert 'tt_probe_hook_enter' in body
        assert f'tt_probe_original_{target}' in body
        assert 'tt_probe_hook_exit' in body
        assert 'push\t{r0, r1, r2, r3, r4, lr}' in body
        assert 'sub\tsp, #0x10' in body
        assert 'add\tsp, #0x20' in body
        assert 'pop\t{r4, pc}' in body
        for i in range(3):
            assert (f'ldr\tr4, [sp, #0x{40 + i * 4:x}]' in body) == (i < words)
        # Stack arithmetic only: the 40-byte wrapper frame keeps 8-byte
        # alignment and forwards precisely 1/3/2 caller stack arguments.
        entry_sp = 0x1000
        wrapper_sp = entry_sp - 40
        assert wrapper_sp % 8 == 0
        incoming = [0xabcdef00 + i for i in range(words)]
        memory = {entry_sp + i * 4: v for i, v in enumerate(incoming)}
        for i in range(words):
            memory[wrapper_sp + i * 4] = memory[wrapper_sp + 40 + i * 4]
        assert [memory[wrapper_sp + i * 4] for i in range(words)] == incoming
        assert wrapper_sp + 32 + 8 == entry_sp
