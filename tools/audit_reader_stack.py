#!/usr/bin/env python3
"""Conservative compiled-frame subtotal, NOT complete firmware stack proof.

Direct calls/tail branches are followed. Caller frames are retained even at
tail calls (conservative). Unknown stock calls/indirect transfers are reported
as boundaries, never silently assigned a proven zero stack cost.
"""
import argparse
import json
import re
import struct
from pathlib import Path
from scan_thumb_calls import branch_target


def alignment_entry_frame(body):
    """Recognize only the exact 20-byte save/align/call/restore wrapper.

    Requires a word-aligned incoming SP. Worst case: eight saved bytes plus
    four alignment bytes. No generic assembly-frame inference is attempted.
    """
    data=bytearray()
    start=None
    call=None
    for line in body.splitlines()[1:]:
        parts=line.split('\t')
        if len(parts)<3: continue
        match=re.fullmatch(r'([0-9a-f]+):\s+((?:[0-9a-f]{4}\s*)+)',parts[0])
        if not match: return None
        address=int(match[1],16)
        if start is None: start=address
        if address!=start+len(data): return None
        if len(data)==12:
            if parts[1].strip()!='bl': return None
            target=re.match(r'0x([0-9a-f]+)',parts[2].strip())
            if not target: return None
            call=int(target[1],16)
        data.extend(b''.join(struct.pack('<H',int(x,16)) for x in match[2].split()))
        if len(data)>=20: break
    if (len(data)!=20 or data[:12]!=bytes.fromhex('10b56c46ec462cf0070ce546') or
        data[16:]!=bytes.fromhex('a54610bd') or call is None): return None
    if branch_target(start+12,*struct.unpack('<HH',data[12:16]))!=call: return None
    return 12


def audit(build, root='tt_probe_vendor_reader', stock_root=None):
    stock_cost=None
    sleep_cost=None
    signal_cost=None
    if stock_root is not None:
        from stock_kick_stack import verified_stock_kick_stack
        stock_cost=verified_stock_kick_stack(stock_root)
        from stock_kick_stack import verified_stock_signal_stack
        signal_cost=verified_stock_signal_stack(stock_root)
        from stock_sleep_stack import verified_stock_sleep_stack
        sleep_cost=verified_stock_sleep_stack(stock_root)
    frames = {}
    frame_variants = {}
    for source in build.glob('*.su'):
        for line in source.read_text().splitlines():
            location, size, kind = line.split('\t')
            name = location.rsplit(':', 1)[1]
            if kind != 'static':
                raise ValueError(f'nonstatic frame: {name}')
            frame_variants.setdefault(name,set()).add(int(size))
            # The disassembly below unions edges of same-named local copies.
            # Use the largest corresponding frame, never the first/last copy.
            # This over-approximates those copies; it is not a per-object path.
            frames[name] = max(frames.get(name,0),int(size))
    dis = (build/'ahb-disassembly.txt').read_text()
    functions = {}
    addresses = {}
    for block in re.split(r'(?m)^(?=[0-9a-f]+ <[^>]+>:\s*$)', dis):
        head = re.match(r'([0-9a-f]+) <([^>]+)>:', block)
        if head:
            address,name=int(head[1],16),head[2]
            addresses[address]=name
            # Static inline helpers can retain several local symbol copies.
            # Union their edges conservatively; use the largest .su frame.
            old=functions.get(name)
            functions[name]=(address, (old[1]+'\n' if old else '')+block)
    boundaries = set()
    assembly_frames = {}
    for name,(_,body) in functions.items():
        if name not in frames and len(re.findall(r'(?m)^[0-9a-f]+ <',body))==1:
            size=alignment_entry_frame(body)
            if size is not None:
                frames[name]=size
                assembly_frames[name]=size
    frame_aliases = {}
    layout = build/'ahb-layout.txt'
    if layout.exists():
        groups = {}
        for line in layout.read_text().splitlines():
            match = re.match(r'^\s*\d+:\s+([0-9a-f]+)\s+(\d+)\s+FUNC\s+\w+\s+\w+\s+(\d+)\s+(\S+)\s*$',line)
            if match and int(match[2]):
                key=(int(match[1],16)&~1,int(match[2]),match[3])
                groups.setdefault(key,set()).add(match[4])
        for name,(address,_) in functions.items():
            if name in frames: continue
            candidates=set()
            for (start,_,_),names in groups.items():
                if start==address and name in names:
                    candidates.update(n for n in names if n in frames)
            if candidates:
                frames[name]=max(frames[n] for n in candidates)
                frame_aliases[name]=sorted(candidates)

    def visit(name, ancestors):
        if name=='0x100165ce' and signal_cost is not None:
            return signal_cost,[name+' (verified stock signal subtree)']
        if name=='0x1000a1e8' and stock_cost is not None:
            return stock_cost,[name+' (verified stock subtree)']
        if name=='0x100168ac' and sleep_cost is not None:
            return sleep_cost,[name+' (verified stock sleep subtree)']
        if name in ancestors:
            raise ValueError(f'recursive call graph: {name}')
        if name not in functions or name not in frames:
            boundaries.add(name)
            return 0, [name+' (unmeasured)']
        _, body = functions[name]
        best, path = 0, []
        children = set()
        for line in body.splitlines()[1:]:
            # llvm-objdump's instruction columns are tab-delimited.
            parts = line.split('\t')
            if len(parts)<3:
                continue
            op, arg = parts[1].strip(), parts[2].strip()
            if op in ('blx','bx') and arg != 'lr':
                boundaries.add(name+': '+op+' '+arg)
                continue
            if op not in ('bl','b','b.w','beq','bne','bhs','blo','bhi','bls',
                          'bge','blt','bgt','ble','bmi','bpl','bvs','bvc'):
                continue
            target = re.match(r'0x([0-9a-f]+)',arg)
            if not target:
                raise ValueError(f'unparsed branch: {line}')
            address = int(target[1],16)
            child = addresses.get(address)
            if op != 'bl' and (not child or child==name):
                # Internal branches have <name+offset>; external tail calls
                # without a known symbol must remain explicit boundaries.
                if f'<{name}+' in arg or child==name:
                    continue
                boundaries.add(name+': tail '+hex(address))
                continue
            if child and child.startswith('__Thumbv7ABSLongThunk_'):
                # Only accept exact movw/movt/bx-r12, no stack operations.
                thunk=functions[child][1]
                instructions=[]
                for item in thunk.splitlines()[1:]:
                    cols=item.split('\t')
                    if len(cols)>=3:
                        instructions.append((cols[1].strip(),cols[2].strip()))
                        if instructions[-1]==('bx','r12'):
                            break  # alignment bytes after unconditional exit
                if len(instructions)!=3 or [i[0] for i in instructions]!=['movw','movt','bx'] or instructions[-1][1]!='r12':
                    raise ValueError(f'unsupported veneer: {child}')
                low=int(re.fullmatch(r'r12, #0x([0-9a-f]+)',instructions[0][1])[1],16)
                high=int(re.fullmatch(r'r12, #0x([0-9a-f]+)',instructions[1][1])[1],16)
                resolved=((high<<16)|low)&~1
                if ((resolved==0x100168ac and sleep_cost is not None) or
                    (resolved==0x100165ce and signal_cost is not None)):
                    child=hex(resolved)
                else:
                    child=addresses.get(resolved, child.removeprefix('__Thumbv7ABSLongThunk_'))
            children.add(child or hex(address))
        for child in sorted(children):
            cost, chain=visit(child, ancestors+[name])
            if cost>best or not path:
                best,path=cost,chain
        return frames[name]+best,[name]+path

    cost,path=visit(root,[])
    return {'root':root,'known_frame_subtotal_bytes':cost,'largest_known_chain':path,
            'merged_frame_variants':{name:sorted(sizes) for name,sizes in
                sorted(frame_variants.items()) if len(sizes)>1},
            'frame_aliases':frame_aliases,
            'assembly_frame_costs':assembly_frames,
            'unmeasured_boundaries':sorted(boundaries),
            'complete_stack_bound':False,
            'stock_kick_subtree_bytes':stock_cost,
            'stock_sleep_subtree_bytes':sleep_cost,
            'stock_signal_subtree_bytes':signal_cost,
            'limits':'Excludes unresolved/upstream/exception frames; no timing or loop-bound proof.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build',type=Path)
    parser.add_argument('--root',default='tt_probe_vendor_reader')
    parser.add_argument('--stock-root',type=Path,help='Verify pinned stock kick subtree from repository')
    args=parser.parse_args()
    print(json.dumps(audit(args.build,args.root,args.stock_root),indent=2))
