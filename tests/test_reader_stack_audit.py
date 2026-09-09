import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from audit_reader_stack import audit


def fixture(tmp_path, dis, stack):
    (tmp_path/'ahb-disassembly.txt').write_text(dis)
    (tmp_path/'test.su').write_text(stack)
    return tmp_path


def test_stack_boundaries_and_duplicate_helpers(tmp_path):
    build=fixture(tmp_path,
        '1000 <root>:\n1000: 0000\tbl\t0x2000 <leaf>\n'
        '1004: 0000\tbl\t0x3000 <leaf>\n1008: 0000\tbl\t0x4000\n'
        '100c: 0000\tblx\tr5\n1010: 0000\tbx\tlr\n'
        '2000 <leaf>:\n2000: 0000\tbx\tlr\n'
        '3000 <leaf>:\n3000: 0000\tbx\tlr\n',
        'x.c:1:root\t24\tstatic\nx.c:2:leaf\t8\tstatic\n')
    result=audit(build,'root')
    assert result['known_frame_subtotal_bytes']==32
    assert result['unmeasured_boundaries']==['0x4000','root: blx r5']
    assert not result['complete_stack_bound']


def test_recursion_rejected(tmp_path):
    build=fixture(tmp_path,'1000 <root>:\n1000: 0000\tbl\t0x1000 <root>\n',
                  'x.c:1:root\t8\tstatic\n')
    with pytest.raises(ValueError,match='recursive'):
        audit(build,'root')


def test_nonstatic_frame_rejected(tmp_path):
    build=fixture(tmp_path,'','x.c:1:root\t8\tdynamic\n')
    with pytest.raises(ValueError,match='nonstatic'):
        audit(build,'root')


@pytest.mark.parametrize('sizes',[(8,16),(16,8)])
def test_different_local_frames_use_max_and_union_edges(tmp_path,sizes):
    build=fixture(tmp_path,
        '1000 <root>:\n1000: 0000\tbl\t0x2000 <leaf>\n'
        '2000 <leaf>:\n2000: 0000\tbx\tlr\n'
        '3000 <leaf>:\n3000: 0000\tbl\t0x4000 <deep>\n'
        '4000 <deep>:\n4000: 0000\tbx\tlr\n',
        f'x.c:1:root\t24\tstatic\nx.c:2:leaf\t{sizes[0]}\tstatic\n'
        f'y.c:2:leaf\t{sizes[1]}\tstatic\ny.c:3:deep\t32\tstatic\n')
    result=audit(build,'root')
    assert result['known_frame_subtotal_bytes']==72
    assert result['merged_frame_variants']=={'leaf':[8,16]}
    assert not result['complete_stack_bound']


@pytest.mark.parametrize('same_extent',[True,False])
def test_only_equal_elf_function_extents_supply_alias_frames(tmp_path,same_extent):
    build=fixture(tmp_path,
        '1000 <root>:\n1000: 0000\tbl\t0x2000 <public_alias>\n'
        '2000 <public_alias>:\n2000: 0000\tbl\t0x9000\n',
        'x.c:1:root\t8\tstatic\nx.c:2:local_body\t24\tstatic\n')
    (build/'ahb-layout.txt').write_text(
        ' 1: 00002001 12 FUNC GLOBAL DEFAULT 3 public_alias\n'
        f' 2: 00002001 {12 if same_extent else 10} FUNC LOCAL DEFAULT 3 local_body\n')
    result=audit(build,'root')
    assert result['known_frame_subtotal_bytes']==(32 if same_extent else 8)
    assert result['frame_aliases']==({'public_alias':['local_body']} if same_extent else {})
    assert result['unmeasured_boundaries']==(['0x9000'] if same_extent else ['public_alias'])
    assert not result['complete_stack_bound']


def test_latest_capture_and_retirement_frame_subtotals():
    sys.path.insert(0,str(ROOT/'tests'))
    from test_reader_cancel_combined import combined
    build=combined('--with-completion-retire-task')
    capture=audit(build,'tt_probe_flush_capture_task',ROOT)
    retire=audit(build,'tt_probe_completion_retire_task',ROOT)
    assert capture['known_frame_subtotal_bytes']==96
    assert retire['known_frame_subtotal_bytes']==80
    assert capture['merged_frame_variants']['tt_submission_valid']==[8,16]
    assert capture['frame_aliases']['tt_probe_event_signal_internal']==['signal_event']
    assert capture['unmeasured_boundaries']==[]
    assert capture['stock_signal_subtree_bytes']==16
    assert retire['unmeasured_boundaries']==[]
    assert not capture['complete_stack_bound'] and not retire['complete_stack_bound']
    for name,cost in [('tt_probe_flush_capture_entry',108),
                      ('tt_probe_completion_retire_entry',92)]:
        result=audit(build,name,ROOT)
        assert result['known_frame_subtotal_bytes']==cost
        assert result['assembly_frame_costs'][name]==12
        assert result['unmeasured_boundaries']==[]
        assert not result['complete_stack_bound']


@pytest.mark.parametrize('changed',[False,True])
def test_alignment_wrapper_exact_bytes_required(tmp_path,changed):
    dis=('1000 <entry>:\n1000: b510\tpush\t{r4, lr}\n'
         '1002: 466c\tmov\tr4, sp\n1004: 46ec\tmov\tr12, sp\n'
         '1006: f02c 0c07\tbic\tr12, r12, #7\n100a: 46e5\tmov\tsp, r12\n'
         '100c: f000 fff8\tbl\t0x2000 <leaf>\n'
         '1010: 46a5\tmov\tsp, r4\n1012: bd10\tpop\t{r4, pc}\n'
         '2000 <leaf>:\n2000: 4770\tbx\tlr\n')
    if changed: dis=dis.replace('0c07','0c0f')
    build=fixture(tmp_path,dis,'x.c:1:leaf\t24\tstatic\n')
    result=audit(build,'entry')
    assert result['known_frame_subtotal_bytes']==(0 if changed else 36)
    assert result['assembly_frame_costs']==({} if changed else {'entry':12})
    assert result['unmeasured_boundaries']==(['entry'] if changed else [])


def test_stock_signal_requires_pinned_evidence(tmp_path):
    build=fixture(tmp_path,
        '1000 <root>:\n1000: 0000\tbl\t0x100165ce <tt_stock_event_signal>\n',
        'x.c:1:root\t24\tstatic\n')
    unknown=audit(build,'root')
    assert unknown['known_frame_subtotal_bytes']==24
    assert unknown['unmeasured_boundaries']==['0x100165ce']
    proven=audit(build,'root',ROOT)
    assert proven['known_frame_subtotal_bytes']==40
    assert proven['unmeasured_boundaries']==[]
    assert proven['stock_signal_subtree_bytes']==16
    assert not proven['complete_stack_bound']


def test_stock_signal_name_at_wrong_address_is_not_evidence(tmp_path):
    build=fixture(tmp_path,
        '1000 <root>:\n1000: 0000\tbl\t0x2000 <tt_stock_event_signal>\n'
        '2000 <tt_stock_event_signal>:\n2000: 0000\tbx\tlr\n',
        'x.c:1:root\t24\tstatic\n')
    result=audit(build,'root',ROOT)
    assert result['known_frame_subtotal_bytes']==24
    assert result['unmeasured_boundaries']==['tt_stock_event_signal']
