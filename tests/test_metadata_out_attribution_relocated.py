"""Execute the OUT identity checker with both known submission layouts."""
import struct
import subprocess
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module", params=[0x20003CAC, 0x20003EE8])
def attribution(tmp_path_factory, request):
    folder = tmp_path_factory.mktemp("out-attribution-relocated")
    symbols = {
        "tt_probe_submissions": request.param,
        "tt_metadata_takeover_state": 0x2000D48C,
        "tt_stock_ep0_writers": 0x2000D4CC,
        "tt_metadata_out_owner": 0x2000D4D4,
        "tt_metadata_out_observer": 0x2000D4DC,
    }
    outputs = []
    for name in ("first", "second"):
        obj, elf, binary = [folder / (name + suffix) for suffix in (".o", ".elf", ".bin")]
        subprocess.run([
            "clang", "--target=armv7m-none-eabi", "-mcpu=cortex-m3", "-mthumb",
            "-Oz", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
            "-Wall", "-Wextra", "-Werror", "-c",
            str(ROOT / "tests/metadata_out_attribution_arm.c"), "-o", str(obj),
        ], check=True)
        subprocess.run([
            "ld.lld", "--fatal-warnings", "-T", str(ROOT / "tests/metadata-out-attribution.ld"),
            *["--defsym=" + key + "=" + hex(value) for key, value in symbols.items()],
            str(obj), "-o", str(elf),
        ], check=True)
        assert not subprocess.check_output(["llvm-nm", "--undefined-only", str(elf)], text=True).strip()
        names = subprocess.check_output(["llvm-nm", "-n", str(elf)], text=True)
        assert f"{request.param:08x} A tt_probe_submissions" in names
        subprocess.run(["llvm-objcopy", "--dump-section", ".text=" + str(binary), str(elf)], check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0] == outputs[1]
    return outputs[0], request.param


@pytest.mark.parametrize("fault", [
    None, "mask", "privilege", "serial_zero", "serial_reserved", "epoch_low",
    "epoch_reserved", "writer", "lease", "lease_epoch", "sub_failed",
    "saved_serial", "saved_epoch", "slot_idle", "slot_serial", "slot_epoch",
    "observer_serial", "observer_epoch", "timeout", "timeout_range", "result",
    "dtd", "qh",
])
def test_out_attribution_identity(attribution, fault):
    code, sub = attribution
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for address, size in ((0x10000000, 0x20000), (0x20000000, 0x4000),
                          (0x2000D000, 0x1000), (0x1402E000, 0x1000)):
        uc.mem_map(address, size)
    uc.mem_write(0x1402E400, code)

    def put(address, *values):
        uc.mem_write(address, struct.pack("<" + "I" * len(values), *values))

    # submission: OUT slot, IN slot, monotonically allocated serial, failed.
    put(sub, 2, 9, 2, 0, 0, 0, 2, 0)
    put(0x2000D48C, 4, 9)                 # CUSTOM lease
    put(0x2000D4CC, 0)                    # no stock descriptor writer
    put(0x2000D4D4, 2, 9)                 # saved OUT owner
    put(0x2000D4DC, 2, 9, 100, 10, 3, 2) # observer, valid completion
    put(0x10005B0C, 0x2000D000, 0x2000C800)

    changes = {
        "writer": (0x2000D4CC, 1), "lease": (0x2000D48C, 3),
        "lease_epoch": (0x2000D490, 8), "sub_failed": (sub, 1),
        "saved_serial": (0x2000D4D4, 3), "saved_epoch": (0x2000D4D8, 8),
        "slot_idle": (sub + 8, 0), "slot_serial": (sub, 3),
        "slot_epoch": (sub + 4, 8), "observer_serial": (0x2000D4DC, 3),
        "observer_epoch": (0x2000D4E0, 8), "timeout": (0x2000D4E8, 0),
        "timeout_range": (0x2000D4E8, 0x80000000), "result": (0x2000D4F0, 4),
        "dtd": (0x10005B0C, 0x2000D020), "qh": (0x10005B10, 0x2000C840),
    }
    if fault in changes:
        put(*changes[fault])

    serial = 0 if fault == "serial_zero" else 0xFFFFFFFF if fault == "serial_reserved" else 2
    epoch = 1 if fault == "epoch_low" else 0xFFFFFFFF if fault == "epoch_reserved" else 9
    stack, stop = 0x10007000, 0x10001020
    before = (bytes(uc.mem_read(0x20000000, 0x4000)), bytes(uc.mem_read(0x2000D000, 0x1000)))
    mask = int(fault not in ("mask", "privilege"))
    for register, value in ((UC_ARM_REG_R0, serial), (UC_ARM_REG_R1, epoch),
                            (UC_ARM_REG_SP, stack), (UC_ARM_REG_LR, stop | 1),
                            (UC_ARM_REG_PRIMASK, mask),
                            (UC_ARM_REG_CONTROL, int(fault == "privilege"))):
        uc.reg_write(register, value)
    uc.emu_start(0x1402E401, stop, count=1000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == stack
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    assert uc.reg_read(UC_ARM_REG_R0) == int(fault is None)
    after = (bytes(uc.mem_read(0x20000000, 0x4000)), bytes(uc.mem_read(0x2000D000, 0x1000)))
    assert after == before
