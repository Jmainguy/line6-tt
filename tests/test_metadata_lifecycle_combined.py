"""Single-link lifecycle fit; contains explicit harness stubs, not flashable."""
import re
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_metadata_completion_arm import test_real_decision_at_stock_phase3_boundary as execute_completion
from test_metadata_status_capture_route import test_patched_capture_preserves_stock_continuation as execute_capture
from test_metadata_cancel_retire_arm import test_retirement as execute_retirement
from test_metadata_stock_owner_gate import test_stock_entry_owner_veto as execute_owner_gate
from test_metadata_takeover_arm import test_takeover_arm as execute_takeover
from test_metadata_takeover_drain_arm import test_arm_reserve_flush_drain as execute_takeover_drain
from test_metadata_handoff_execution import execute_handoff
from test_metadata_out_status_arm import test_out_status_arm as execute_out_status
from test_metadata_out_poll_arm import test_poll as execute_out_poll
from test_metadata_transfer_finish_arm import test_finish_arm as execute_finish

@pytest.fixture(scope='module')
def lifecycle_builds():
    baseline=combined('--with-spifi-metadata-flush')
    first=combined('--with-spifi-metadata-lifecycle')
    second=combined('--with-spifi-metadata-lifecycle')
    return baseline,first,second

def test_lifecycle_combined_fit(lifecycle_builds):
    baseline,first,second=lifecycle_builds
    before={p.name:p.read_bytes() for p in baseline.glob('*.bin')}
    after={p.name:p.read_bytes() for p in first.glob('*.bin')}
    assert after=={p.name:p.read_bytes() for p in second.glob('*.bin')}
    for name,data in before.items():assert after[name]==data,name
    expected={'completion_patch':(0x10012f1c,4),'completion_veneer':(0x10017fe8,8),
        'status_patch':(0x10012100,4),'status_veneer':(0x10017ff0,8),
        'status_state':(0x2000d480,12),'completion_decision':(0x1402e300,520),
        'completion_route':(0x1402e600,120),'cancel_init':(0x1402e700,544),
        'cancel_init_entry':(0x1402ea00,32),'cancel_flush_worker':(0x1402eb00,62),
        'cancel_retire':(0x1402ec00,784),'status_capture':(0x1402f000,164),
        'status_route':(0x1402f100,78),'receive_gate_patch':(0x10011f5a,4),
        'transmit_gate_patch':(0x10011fda,4),'stock_owner_veneer':(0x10017ff8,8),
        'stock_owner_gate':(0x1402f200,192),'takeover_state':(0x2000d48c,64),
        'takeover_adapter':(0x1402f300,1260),'stock_writer_state':(0x2000d4cc,4),
        'takeover_ack_state':(0x2000d4d0,4),'takeover_handoff':(0x1402f900,76),
        'out_status_adapter':(0x1402fa00,1328),'out_owner_state':(0x2000d4d4,8),
        'out_observer_state':(0x2000d4dc,24),
        'out_poll_core':(0x1402d8a0,320),'out_poll_entry':(0x1402ea20,124),
        'out_poll_util':(0x1402ef10,0),
        'finish_core':(0x1402d2cc,308),'finish_checks':(0x1402e508,248),
        'finish_resolve':(0x1402ef10,236),'finish_io':(0x1402f7ec,276),
        'out_status_state':(0x2000d4f4,12),
        'receive_return_patch':(0x10011fa8,4),'transmit_return_patch':(0x1001201e,4)}
    assert set(after)-set(before)=={'lifecycle-'+name+'.bin' for name in expected}
    layout=(first/'ahb-layout.txt').read_text()
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    for name,(address,size) in expected.items():
        assert len(after['lifecycle-'+name+'.bin'])==size,name
        assert re.search(rf'\.{name}\s+PROGBITS\s+{address:08x}\s+\w+\s+{size:06x}',layout),name
    assert after['lifecycle-status_state.bin']==bytes(12)
    assert after['lifecycle-takeover_state.bin']==bytes(64)
    assert after['lifecycle-stock_writer_state.bin']==bytes(4)
    assert after['lifecycle-takeover_ack_state.bin']==bytes(4)
    assert after['lifecycle-out_owner_state.bin']==bytes(8)
    assert after['lifecycle-out_observer_state.bin']==bytes(24)
    assert after['lifecycle-out_status_state.bin']==bytes(12)
    spans=[]
    for name,address,size in re.findall(r'\]\s+(\S+)\s+PROGBITS\s+([0-9a-f]+)\s+\w+\s+([0-9a-f]+)',layout):
        start,n=int(address,16),int(size,16)
        if n:spans.append((start,start+n,name))
    for left,right in zip(sorted(set(spans)),sorted(set(spans))[1:]):
        assert left[1]<=right[0],(left,right)
    # Explicitly keep unresolved lifecycle obligations visible despite a
    # mechanically fully resolved ELF. Absolute harness bindings are not code.
    assert re.search(r'10001061\s+\d+\s+NOTYPE\s+GLOBAL.*tt_status_attribution_provider',layout)
    assert re.search(r'10001021\s+\d+\s+NOTYPE\s+GLOBAL.*tt_metadata_cancel_terminal',layout)


def test_combined_linked_completion_execution(lifecycle_builds):
    _,directory,_=lifecycle_builds
    chunks={a:(directory/('lifecycle-'+name+'.bin')).read_bytes() for a,name in (
        (0x10012f1c,'completion_patch'),(0x10017fe8,'completion_veneer'),
        (0x1402e300,'completion_decision'),(0x1402e600,'completion_route'),
        (0x1402e700,'cancel_init'),(0x1402ea00,'cancel_init_entry'),
        (0x1402eb00,'cancel_flush_worker'))}
    chunks[0x1402e000]=(directory/'spifi-flush.bin').read_bytes()
    chunks[0x2000d694]=(directory/'usb-gap-flush-state.bin').read_bytes()
    for case in ('valid','stale','pending','unbound','armed','wrong_owner','unaccounted',
                 'legacy','wrong_task','handler','basepri','faultmask','status_missing',
                 'status_owner','status_error','status_short'):
        for hardware in ('idle','busy','epoch_change','timeout','event_replaced'):
            for observer in (0,1,2):
                for skew in (0,4):
                    for mask in (0,1):
                        execute_completion((chunks,'worker'),case,observer,skew,mask,hardware)


def test_combined_linked_capture_execution(lifecycle_builds):
    _,directory,_=lifecycle_builds
    chunks={a:(directory/('lifecycle-'+name+'.bin')).read_bytes() for a,name in (
        (0x10012100,'status_patch'),(0x10017ff0,'status_veneer'),
        (0x1402f000,'status_capture'),(0x1402f100,'status_route'))}
    for skew in (0,4):
        for permission in (0,1,2):
            for fault in (None,'owner','occupied','unmasked'):
                for token in (0x8000,0x18008):
                    execute_capture(chunks,skew,permission,fault,token)


def test_combined_linked_retirement_execution(lifecycle_builds):
    _,directory,_=lifecycle_builds
    code=(directory/'lifecycle-cancel_retire.bin').read_bytes()
    for fault in (None,'permission','truthy','context','status','task','range','mask',
                  'handler','privilege','basepri','faultmask','prime','flush','active',
                  'complete','event','owner','epoch','binding',
                  'record_serial','record_epoch','record_malformed'):
        for capture in (False,True):
            execute_retirement(code,fault,capture)


def test_combined_linked_stock_owner_gate(lifecycle_builds):
    _,directory,_=lifecycle_builds
    chunks={a:(directory/('lifecycle-'+name+'.bin')).read_bytes() for a,name in (
        (0x10011f5a,'receive_gate_patch'),(0x10011fda,'transmit_gate_patch'),
        (0x10017ff8,'stock_owner_veneer'),(0x1402f200,'stock_owner_gate'),
        (0x10011fa8,'receive_return_patch'),(0x1001201e,'transmit_return_patch'))}
    for entry in (0x10011f58,0x10011fd8):
        for endpoint in (0,3,0x80,0x83,0x88,0x90):
            for owner in ((0,0,0,0),(1,9,1,0),(1,9,2,0),(1,9,3,0),
                          (0,0,0,1),(1,0,0,0),(0,9,0,0)):
                for mask in (0,1):
                    for takeover in (0,1,2,3,4):
                        execute_owner_gate(chunks,entry,endpoint,owner,mask,takeover)


def test_combined_linked_takeover(lifecycle_builds):
    _,directory,_=lifecycle_builds
    code=(directory/'lifecycle-takeover_adapter.bin').read_bytes()
    for fault in (None,'proof','truthy','context','action','task','mask',
                  'handler','privilege','basepri','faultmask','epoch','timeout','busy','writer'):
        execute_takeover(code,fault)
    for fault in (None,'mailbox_idle','mailbox_other','serial','queued','epoch','sticky'):
        execute_takeover_drain(code,fault)


def test_combined_linked_handoff(lifecycle_builds):
    _,directory,_=lifecycle_builds
    for fault in (None,'mailbox','publication','replacement','epoch'):
        assert execute_handoff(directory,fault)<=184


def test_combined_linked_out_status(lifecycle_builds):
    _,directory,_=lifecycle_builds
    code=(directory/'lifecycle-out_status_adapter.bin').read_bytes()
    for fault in (None,'proof','writer','mask','identity','status','setup','wait','complete'):
        execute_out_status(code,fault)


def test_combined_out_submission_to_poll(lifecycle_builds):
    _,directory,_=lifecycle_builds
    chunks={a:(directory/('lifecycle-'+name+'.bin')).read_bytes() for a,name in (
        (0x1402d8a0,'out_poll_core'),(0x1402ea20,'out_poll_entry'),
        (0x1402ef10,'out_poll_util'))}
    for fault in (None,'timeout','epoch','setup','identity','mask','writer','active','complete'):
        execute_out_poll(chunks,fault)
    code=(directory/'lifecycle-out_status_adapter.bin').read_bytes()
    for followup in ('active','complete','timeout','setup','epoch','budget'):
        execute_out_status(code,'wait',chunks,followup)

def test_combined_finish(lifecycle_builds):
    _,directory,_=lifecycle_builds
    checks=0x1402e4d4 if (directory/'shared-controller.bin').exists() else 0x1402e508
    chunks={a:(directory/('lifecycle-'+name+'.bin')).read_bytes() for a,name in (
        (0x1402d2cc,'finish_core'),(checks,'finish_checks'),
        (0x1402ef10,'finish_resolve'),(0x1402f7ec,'finish_io'))}
    for fault in (None,'proof','mask','task','writer','cancel','epoch','event','out',
        'basepri','faultmask','unprivileged','context','in','in_error','out_error','setup',
        'prime_in','prime_out','flush_in','flush_out','active_in','active_out','complete_in','complete_out'):
        execute_finish(chunks,fault)
