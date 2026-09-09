"""Stock task-local CFG. Assumes callees return; does not prove termination."""
import re
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes,ROOT


def test_event_paths_converge_on_task_tail():
    raw=stock_bytes()
    path=ROOT/'evidence/derived/firmware/phase6/reader-task-complete-raw.txt'
    instructions={}
    for line in path.read_text().splitlines():
        match=re.fullmatch(r'([0-9a-f]{8}): ((?:[0-9a-f]{2} )+) (.+)',line)
        if not match: continue
        address=int(match[1],16)
        data=bytes.fromhex(match[2])
        assert raw(address,len(data))==data
        if match[3].startswith('['): continue
        instructions[address]=(len(data),match[3])
    # Each table is immediately dominated by its explicit upper-bound test.
    tables={0x1001281e:7,0x10012870:12,0x10012994:6}
    for address,expected in [(0x10012818,'062b00f2a383'),
                             (0x1001286a,'0b2b00f2ca82'),
                             (0x1001298e,'052b00f26f81')]:
        assert raw(address,6)==bytes.fromhex(expected)
    successors={}
    calls={}
    for address,(size,text) in instructions.items():
        mnemonic=text.split()[0]
        plain=mnemonic.removesuffix('.w')
        following=address+size
        targets=[int(v,16) for v in re.findall(r'0x([0-9a-f]+)',text)]
        if plain=='tbh':
            assert text=='tbh [pc,r3]' and address in tables
            offsets=struct.unpack('<'+'H'*tables[address],raw(address+4,2*tables[address]))
            successors[address]=[address+4+2*offset for offset in offsets]
        elif plain in ('bl','blx'):
            calls[address]=text
            successors[address]=[following]
        elif plain=='b':
            assert len(targets)==1
            successors[address]=targets
        elif re.fullmatch(r'b(eq|ne|cs|cc|hs|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)',plain) or plain in ('cbz','cbnz'):
            assert len(targets)==1
            successors[address]=[following,*targets]
        else:
            # Fail closed on unhandled computed control flow/return forms.
            assert plain not in ('bx','tbb','pop')
            assert not re.match(r'(ldr|mov|add).*\bpc\b',text)
            successors[address]=[following]
    entries=successors[0x1001281e]
    assert entries==[0x10012830,0x10012e70,0x10012ef2,0x10012e1c,
                     0x10012f64,0x10012f56,0x10012f5c]
    summaries=[]
    for code,entry in enumerate(entries,1):
        visited=set(); todo=[entry]
        while todo:
            address=todo.pop()
            if address in visited: continue
            visited.add(address)
            if address==0x10012f64: continue
            assert address in instructions,hex(address)
            assert 0x10012830<=address<0x10012f64,hex(address)
            todo.extend(successors[address])
        # Every locally reachable node has a route to the common tail.
        # This is existential reachability, not proof every runtime path ends.
        reaches={0x10012f64}
        while True:
            previous=len(reaches)
            reaches|={a for a in visited if a in successors and any(b in reaches for b in successors[a])}
            if len(reaches)==previous: break
        assert visited<=reaches
        summaries.append((code,len(visited),sum(a in calls for a in visited)))
    print('event, reachable task instructions, call sites:',summaries)
    # Tail clears only the old mailbox flag, then returns to the wait site.
    assert raw(0x10012f64,12)==bytes.fromhex('014b00221a604fe4684b0010')
