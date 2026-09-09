import binascii
import struct
import subprocess
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]


def build(tmp_path):
    out = tmp_path / "build"
    subprocess.run(["bash", str(ROOT / "tools/build_phase6_agent_loader.sh")],
                   env={"TT_AGENT_BUILD_DIR": str(out)}, check=True)
    elf = out / "combined.elf"
    subprocess.run(["ld.lld", "-T", str(ROOT / "tests/phase6-agent-combined.ld"),
                    str(out / "loader.o"), str(out / "agent.o"), str(out / "crc.o"),
                    "-o", str(elf)], check=True)
    for section, name in ((".loader_code", "combined-loader.bin"),
                          (".loader_state", "combined-state.bin"),
                          (".agent", "combined-agent.bin")):
        subprocess.run(["llvm-objcopy", "--dump-section", f"{section}={out / name}",
                        str(elf)], check=True)
    return out, elf


def load_elf(uc, out, path):
    symbols = {}
    for line in subprocess.check_output(["llvm-nm", str(path)], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            symbols[fields[2]] = int(fields[0], 16)
    uc.mem_write(0x1001731C, (out / "combined-loader.bin").read_bytes())
    uc.mem_write(0x200020A4, (out / "combined-state.bin").read_bytes())
    uc.mem_write(0x20002400, (out / "combined-agent.bin").read_bytes())
    return symbols


def call(uc, entry, setup0, setup1, data, actual, phase):
    stop = 0x1001FFF0
    uc.reg_write(UC_ARM_REG_R0, setup0)
    uc.reg_write(UC_ARM_REG_R1, setup1)
    uc.reg_write(UC_ARM_REG_R2, data)
    uc.reg_write(UC_ARM_REG_R3, actual)
    sp = 0x20008000
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.mem_write(sp, struct.pack("<I", phase))
    uc.reg_write(UC_ARM_REG_LR, stop | 1)
    uc.emu_start(entry | 1, stop, count=200000)
    return uc.reg_read(UC_ARM_REG_R0)


def s0(kind, command):
    return kind | 0x6900 | command << 16


def s1(packet, length):
    return packet | length << 16


def test_actual_arm_loader_calls_uploaded_ahb_agent(tmp_path):
    out, elf = build(tmp_path)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x20000000, 0x10000)
    symbols = load_elf(uc, out, elf)
    entry = symbols["tt_agent_loader"]
    data, actual = 0x20006000, 0x20006100
    agent = (out / "noop-agent.bin").read_bytes()
    crc = binascii.crc32(agent) & 0xFFFFFFFF

    uc.mem_write(data, struct.pack("<4I", 0x31544741, len(agent), crc, 1))
    assert call(uc, entry, s0(0x40, 0x31), s1(0, 16), data, actual, 2) == 1
    for packet, offset in enumerate(range(0, len(agent), 64)):
        chunk = agent[offset:offset + 64]
        uc.mem_write(data, chunk)
        assert call(uc, entry, s0(0x40, 0x32), s1(packet, len(chunk)), data, actual, 2) == 1
    assert bytes(uc.mem_read(0x20002400, len(agent))) == agent
    assert call(uc, entry, s0(0x40, 0x33), s1(0, 0), data, actual, 1) == 1

    uc.mem_write(data, struct.pack("<I", 0x31444F47))
    assert call(uc, entry, s0(0x40, 0x34), s1(0, 4), data, actual, 2) == 1
    uc.mem_write(actual, b"\x00\x00")
    assert call(uc, entry, s0(0xC0, 0x36), s1(1, 16), data, actual, 1) == 1
    assert struct.unpack("<H", uc.mem_read(actual, 2))[0] == 16
    reply = bytes(uc.mem_read(data, 16))
    assert reply[:4] == b"NOP1" and struct.unpack_from("<I", reply, 4)[0] == 1

    assert call(uc, entry, s0(0xC0, 0x36), s1(2, 8), data, actual, 1) == 1
    assert bytes(uc.mem_read(data, 4)) == b"HBT1"
    assert struct.unpack("<I", uc.mem_read(data + 4, 4))[0] == 2

    uc.mem_write(data, struct.pack("<I", 0x31444F47))
    assert call(uc, entry, s0(0x40, 0x37), s1(0, 4), data, actual, 2) == 1
    assert call(uc, entry, s0(0xC0, 0x36), s1(1, 16), data, actual, 1) == 0


def test_loader_build_is_deterministic_and_bounded(tmp_path):
    first, _ = build(tmp_path / "one")
    second, _ = build(tmp_path / "two")
    for name in ("loader.bin", "loader-state.bin", "noop-agent.bin"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    assert len((first / "loader.bin").read_bytes()) <= 1024
    assert len((first / "loader-state.bin").read_bytes()) <= 92
    assert len((first / "noop-agent.bin").read_bytes()) <= 0x1C00
    assert len((first / "discovery-agent.bin").read_bytes()) <= 0x1C00


def test_actual_loader_runs_bounded_discovery_agent(tmp_path):
    out, elf = build(tmp_path)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x20000000, 0x10000)
    uc.mem_map(0x400A0000, 0x4000)
    symbols = load_elf(uc, out, elf)
    entry, data, actual = symbols["tt_agent_loader"], 0x20006000, 0x20006100
    agent = (out / "discovery-agent.bin").read_bytes()
    crc = binascii.crc32(agent) & 0xFFFFFFFF
    uc.mem_write(0x1000553C, bytes([1, 2, 3, 4, 5]))
    uc.mem_write(0x10007480, struct.pack("<I", 0x12345678))
    uc.mem_write(0x10003F60, struct.pack("<I", 0x00314000))
    uc.mem_write(0x10003FCC, bytes(range(32)))
    uc.mem_write(0x20000810, b"".join(struct.pack("<I", x) for x in range(10)))
    uc.mem_write(0x20000F38, b"".join(struct.pack("<I", x + 10) for x in range(10)))
    for i, offset in enumerate([0,4,0x10,0x14,0x18,0x1c,0x20,0x24,0x28,0x2c,0x30,0x34]):
        uc.mem_write(0x400A2000 + offset, struct.pack("<I", 0xA000 + i))
    uc.mem_write(data, struct.pack("<4I", 0x31544741, len(agent), crc, 1))
    call(uc, entry, s0(0x40, 0x31), s1(0, 16), data, actual, 2)
    for packet, offset in enumerate(range(0, len(agent), 64)):
        chunk=agent[offset:offset+64];uc.mem_write(data,chunk)
        call(uc,entry,s0(0x40,0x32),s1(packet,len(chunk)),data,actual,2)
    call(uc,entry,s0(0x40,0x33),s1(0,0),data,actual,1)
    uc.mem_write(data,struct.pack("<I",0x31444F47));call(uc,entry,s0(0x40,0x34),s1(0,4),data,actual,2)
    for command,length,magic in [(10,16,b"FXR2"),(11,56,b"I2S3"),(12,48,b"RNG2"),
                                  (13,48,b"RNG2"),(14,32,b"CTL1"),(15,36,b"DTX2")]:
        assert call(uc,entry,s0(0xC0,0x36),s1(command,length),data,actual,1)==1
        assert struct.unpack("<H",uc.mem_read(actual,2))[0]==length
        assert bytes(uc.mem_read(data,4))==magic
    assert struct.unpack("<I",uc.mem_read(data+32,4))[0] == 0x1F1E1D1C  # DTX2 tail
    uc.mem_write(data,struct.pack("<I",0x31444F47));call(uc,entry,s0(0x40,0x37),s1(0,4),data,actual,2)
