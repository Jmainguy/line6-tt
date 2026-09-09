"""Execute CBR1 from the packaged image; no device access."""
import hashlib
import subprocess
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'tests'))
from amplifi_loader_elements import parse_primary_elements
from amplifi_firmware import validate_image
from ahb_bridge_command_harness import verify_commands
from test_callback_word_direct_bridge import test_fixed_callback_table_words as check_words

BUILD=ROOT/'evidence/derived/firmware/phase6/callback-monitor-candidate-20260831/build1'
PRIOR=ROOT/'evidence/derived/firmware/phase6/ahb-monitor-candidate-v2-20260831/build1'


def candidate():
    image=(BUILD/'image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest()=='69be6ac8aeb03aca4d68901f6fc784a21a2fe3edd59a573ba0e6d97e6150f725'
    validate_image(image)
    symbols={v[2]:int(v[0],16)&~1 for row in subprocess.check_output(
        ['llvm-nm',str(BUILD/'relocated.elf')],text=True).splitlines() if len(v:=row.split())==3}
    return image,symbols


def test_packaged_callback_reads():
    image,symbols=candidate()
    segments=[(e.destination,image[e.data_offset:e.data_end]) for e in parse_primary_elements(image)]
    bridge=(symbols['phase6_bridge'],(BUILD/'near.bin').read_bytes(),segments)
    for index in [*range(17),17,65535]:
        for length,phase,direction,request_id in [
            (12,1,0xc0,0x69),(11,1,0xc0,0x69),(13,1,0xc0,0x69),
            (12,2,0xc0,0x69),(12,1,0x40,0x69),(12,1,0xc0,0x68)]:
            check_words(bridge,index,length,phase,direction,request_id)


def test_preserved_update_and_current_runtime_rollback():
    image,symbols=candidate()
    prior=(PRIOR/'image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(prior).hexdigest()=='b9ae485d95798da871e8c59ab999e0aee0f52ac937632ee2c2ead71607e7fe4c'
    assert (BUILD/'state.bin').read_bytes()==(PRIOR/'state.bin').read_bytes()
    monitor=(BUILD/'ahb-monitor.bin').read_bytes()
    old_monitor=(PRIOR/'ahb-monitor.bin').read_bytes()
    # The unchanged monitor body calls two relocated near helpers. Only the
    # MOVW immediates in their existing long-call veneers should differ.
    assert len(monitor)==len(old_monitor)==492
    assert [i for i,(a,b) in enumerate(zip(monitor,old_monitor)) if a!=b]==[474,484]
    assert monitor[472:476]==bytes.fromhex('47f68d3c')
    assert monitor[482:486]==bytes.fromhex('47f6b93c')
    assert symbols['tt_crc_update']==0x10017b8c
    assert symbols['copy_from_volatile']==0x10017bb8
    assert (BUILD/'hook-relocated.bin').read_bytes()==(PRIOR/'hook-relocated.bin').read_bytes()
    verify_commands(image,symbols['phase6_bridge'],prior,ahb_word=True,dsp_tx=True,
                    service_word=True,monitor_entry=symbols['phase3_monitor'])
