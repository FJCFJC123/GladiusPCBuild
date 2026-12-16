"""Read-only x86 control-flow inventory for the three Xbox graphics sections.

Edges are evidence of possible control flow, not observations of execution.
The walker does not enter arbitrary pointer candidates or guess unknown switch sizes.
"""
import re
from collections import Counter, defaultdict, deque
from struct import unpack_from

from capstone import Cs, CS_ARCH_X86, CS_MODE_32

from audit_xbe_graphics import LIBS, csvfile
from kernel_names import KERNEL_IMPORTS


def hx(address):
    return f"{address:08X}"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unwind_sites(image):
    """Follow this build's C++ frame descriptors to cleanup action instructions."""
    base, text = image.section_bytes(".text")
    rbase, data = image.section_bytes(".rdata")
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    actions = defaultdict(set)
    for m in re.finditer(rb"(?=\xb8....\xe9....)", text, re.S):
        start = m.start()
        handler = base + start + 10 + unpack_from("<i", text, start+6)[0]
        if handler != 0x2730DA:
            continue
        info = unpack_from("<I", text, start+1)[0]
        p = info-rbase
        if not 0 <= p <= len(data)-12:
            continue
        signature, count, table = unpack_from("<III", data, p)
        if signature != 0x19930520 or not count:
            continue
        require(rbase <= table and table+8*count <= rbase+len(data), "unwind map bounds")
        for index in range(count):
            slot = table+8*index
            previous, action = unpack_from("<iI", data, slot-rbase)
            require(-1 <= previous < count, "unwind predecessor")
            if not base <= action < base+len(text):
                continue
            for pc, _, op, arg in cs.disasm_lite(text[action-base:action-base+32], action):
                # One cleanup tests a flag and branches forward to RET. Follow
                # the fallthrough only after confirming that local return.
                if op in ("je", "jne") and arg.startswith("0x"):
                    skip = int(arg, 16)
                    if pc < skip < action+32 and image.read(skip, 1) == b"\xc3":
                        continue
                if op.startswith(("ret", "j", "loop", "call", "int")):
                    if op in ("call", "jmp") and arg.startswith("0x"):
                        actions[pc].add((base+start, info, slot, action, int(arg, 16)))
                    break
    return actions


def classify_transfers(image, transfers, dispatchers, out):
    actions = unwind_sites(image)
    dispatch = {int(r["site"], 16): int(r["target"], 16) for r in dispatchers}
    links, rows = [], []
    sources = defaultdict(dict)
    for row in transfers:
        site, target = (int(row[k], 16) for k in ("site", "target"))
        if not row["boundary"].startswith("linear "):
            kind = "boundary_review"
        elif site in dispatch:
            require(dispatch.pop(site) == target, f"dispatcher {hx(site)}")
            kind = "complex_dispatch"
        elif site in actions:
            kind = "unwind_action"
            for frame, info, slot, action, dest in sorted(actions[site]):
                require(dest == target, f"action target {hx(site)}")
                links.append(tuple(map(hx, (site, target, frame, info, slot, action))))
        else:
            kind = "other_linear"
        rows.append((hx(site), hx(target), row["section"], row["candidate"], kind, row["boundary"]))
        if kind != "boundary_review":
            sources[target][site] = kind
    require(not dispatch, "missing dispatcher transfers")
    csvfile(out, "text_routes", "site target section instruction group boundary", rows)
    csvfile(out, "unwind_links", "site target handler_stub descriptor map_row action", links)
    return sources


def sdk_ranges(image):
    return {n: (b, b+size, b+virtual) for n, b, virtual, _, size, _ in image.sections if n in LIBS}


def owner(ranges, pc):
    for name, (start, end, _) in ranges.items():
        if start <= pc < end:
            return name
    return ""


# site -> (base, number of pointers, optional byte selector, input count).
# The selector lengths come from the unsigned comparisons before each jump.
SWITCHES = {
    0x2AEA9E: (0x2AEAF4, 4, 0, 4),
    0x2B3192: (0x2B3234, 2, 0x2B323C, 8),
    0x2CACE0: (0x2CADB3, 8, 0, 8),
    0x2CAE09: (0x2CAEF3, 8, 0, 8),
    0x2D5048: (0x2D52DE, 19, 0x2D532A, 52),
    0x2EBD22: (0x2EC789, 25, 0, 25),
    0x2ECE85: (0x2ED093, 14, 0, 14),
    0x2ED37A: (0x2ED464, 14, 0, 14),
    0x2EE7DF: (0x2EE906, 4, 0x2EE916, 25),
    0x2F17EE: (0x2F1808, 4, 0x2F1818, 66),
    0x304017: (0x304CB1, 44, 0x304D61, 68),
    0x304F20: (0x305260, 70, 0, 70),
}


def switch_rows(image, ranges, cs):
    for site, (base, n, selector, count) in SWITCHES.items():
        _, _, op, arg = next(cs.disasm_lite(image.read(site, 7), site))
        require(op == "jmp" and arg.endswith(f"*4 + {base:#x}]"), f"switch {hx(site)}")
        indices = image.read(selector, count) if selector else range(count)
        require(set(indices) == set(range(n)), f"selector {hx(site)}")
        for value, i in enumerate(indices):
            dest = image.u32(base+4*i)
            require(owner(ranges, dest) == owner(ranges, site), f"target {hx(site)}")
            yield site, value, i, base+4*i, dest


def successors(pc, op, arg, tables):
    """Return typed edges and whether fallthrough is possible."""
    if op.startswith("ret") or op in ("int3", "hlt", "ud2", "iret", "iretd"):
        return [], False
    if op in ("call", "lcall", "ljmp") or op.startswith(("j", "loop")):
        fall = op not in ("jmp", "ljmp")
        if re.fullmatch(r"0x[0-9a-f]+", arg):
            return [(op, int(arg, 16))], fall
        return [("table", t) for t in tables.get(pc, ())], fall
    return [], True


# Local blocks checked separately when the initial linear scan could not place
# an incoming E8/E9. The bounds are exclusive. They are not prototype claims.
REVIEW_BLOCKS = {
    0x23EF40: 0x23EF80, 0x23EFF0: 0x23F070, 0x2521C0: 0x252200,
    0x252260: 0x2522A0, 0x2522A0: 0x2522E0, 0x255720: 0x255740,
    0x2A7020: 0x2A7180, 0x2A8E60: 0x2A8E80, 0x2A8F00: 0x2A8F20,
    0x2A95C0: 0x2A96E0, 0x2B0280: 0x2B02F0, 0x2B3770: 0x2B37C0,
    0x2B9BC0: 0x2B9BD0, 0x2B9BD0: 0x2B9BE0, 0x2B9BE0: 0x2B9C10,
    0x2B9C10: 0x2B9C40, 0x2B9C40: 0x2B9C70, 0x2B9C70: 0x2B9CB0,
    0x2B9CB0: 0x2B9D00, 0x2B9D00: 0x2B9D40, 0x2B9D40: 0x2B9D80,
    0x2B9D80: 0x2B9DC0, 0x2B9DC0: 0x2B9E10, 0x2B9E10: 0x2B9E30,
    0x2B9E30: 0x2B9E60, 0x2B9E60: 0x2B9EA0, 0x2B9EA0: 0x2B9EF0,
}


def block_transfers(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    found = {}
    for start, end in REVIEW_BLOCKS.items():
        padding = x.read(start-1, 1)
        require(padding in (b"\x90", b"\xcc") or
                (start == 0x2B9BD0 and padding == b"\xc3"), f"boundary {hx(start)}")
        pending = [start]
        seen = set()
        while pending:
            pc = pending.pop()
            if pc in seen or not start <= pc < end:
                continue
            seen.add(pc)
            _, size, op, arg = next(cs.disasm_lite(x.read(pc, 15), pc, 1))
            targets, fall = successors(pc, op, arg, {})
            for kind, dest in targets:
                if kind in ("call", "jmp"):
                    found[pc, dest] = start
                if kind != "call":
                    pending.append(dest)
            if fall:
                pending.append(pc+size)
    return found


class Walk:
    def __init__(self, image, d3d_indirect):
        self.ranges = sdk_ranges(image)
        self.sections = {n: image.section_bytes(n)[1] for n in LIBS}
        self.cs = Cs(CS_ARCH_X86, CS_MODE_32)
        self.reviewed = {int(r["site"], 16): r for r in d3d_indirect}
        self.tables = {pc: sorted({int(a, 16) for a in r["evidence"].split()})
                       for pc, r in self.reviewed.items() if r["classification"] == "table"}
        self.switches = list(switch_rows(image, self.ranges, self.cs))
        for pc in SWITCHES:
            self.tables[pc] = sorted({dest for a, _, _, _, dest in self.switches if a == pc})
        self.ins = {}
        self.edges = defaultdict(list)
        self.indirect = {}
        self.stops = {}
        self.entries = defaultdict(set)
        self.parents = defaultdict(set)
        self.covered = {sec: bytearray(len(data)) for sec, data in self.sections.items()}

    def follow(self, seeds):
        pending = list(seeds)
        while pending:
            pc = pending.pop()
            sec = owner(self.ranges, pc)
            if not sec or pc in self.ins:
                continue
            start = self.ranges[sec][0]
            off = pc-start
            chunk = self.sections[sec][off:off+1024]
            # A block is cut at a branch, a return, an existing decode or the chunk end.
            nxt = pc
            for va, size, op, arg in self.cs.disasm_lite(chunk, pc):
                if va in self.ins:
                    break
                self.ins[va] = (size, op, arg)
                if op in ("int3", "hlt", "ud2"):
                    self.stops[va] = op
                    break
                i = va-start
                self.covered[sec][i:i+size] = b"\1"*size
                targets, fall = successors(va, op, arg, self.tables)
                if op in ("call", "jmp", "lcall", "ljmp") and not arg.startswith("0x"):
                    self.indirect[va] = (op, arg)
                for kind, dest in targets:
                    self.edges[va].append((kind, dest))
                    if owner(self.ranges, dest):
                        if kind == "call":
                            self.entries[dest].add("sdk_call")
                        pending.append(dest)
                if not fall:
                    break
                nxt = va+size
                if nxt < self.ranges[sec][1]:
                    self.edges[va].append(("next", nxt))
                if targets or nxt in self.ins:
                    pending.append(nxt)
                    break
            else:
                # Restart at the exact instruction boundary if the block buffer ran out.
                if nxt == pc:
                    self.stops[pc] = "undecodable"
                elif nxt < self.ranges[sec][1]:
                    pending.append(nxt)

    def attribute(self):
        """Partition after discovery so call targets can also delimit tail transfers."""
        for entry in sorted(self.entries):
            todo = [entry]
            while todo:
                pc = todo.pop()
                if pc not in self.ins or entry in self.parents[pc]:
                    continue
                self.parents[pc].add(entry)
                for kind, dest in self.edges.get(pc, ()):
                    if kind != "call" and dest not in self.entries:
                        todo.append(dest)

    def routes(self, starts):
        """One shortest instruction path from any root, keeping origin and predecessor."""
        prev = {v: (v, None, 0) for v in sorted(starts) if v in self.ins}
        queue = deque(prev)
        while queue:
            pc = queue.popleft()
            root, _, length = prev[pc]
            for _, dest in self.edges.get(pc, ()):
                if dest in self.ins and dest not in prev:
                    prev[dest] = root, pc, length+1
                    queue.append(dest)
        return prev

    def gaps(self, out):
        rows = []
        for sec, bitmap in self.covered.items():
            base, end, virtual = self.ranges[sec]
            for m in re.finditer(b"\0+", bitmap):
                a, b = m.span()
                data = self.sections[sec][a:b]
                kind = "cc_fill" if not data.strip(b"\xcc") else (
                    "zero_fill" if not data.strip(b"\0") else "unclassified")
                rows.append((sec, hx(base+a), hx(base+b), b-a, kind))
            if virtual > end:
                rows.append((sec, hx(end), hx(virtual), virtual-end, "virtual_only"))
            require(sum(r[3] for r in rows if r[0] == sec)+sum(bitmap) == virtual-base,
                    f"byte accounting {sec}")
        csvfile(out, "sdk_spans", "section start end_exclusive bytes kind", rows)
        conflicts = [(hx(pc), hx(pc+i)) for pc, (size, _, _) in self.ins.items()
                     for i in range(1, size) if pc+i in self.ins]
        csvfile(out, "overlaps", "instruction other_start", sorted(conflicts))
        csvfile(out, "decode_stops", "address reason", [(hx(a), r) for a,r in sorted(self.stops.items())])
        return Counter(r[0] for r in rows if r[4] == "unclassified" and r[3] >= 16)

    def reports(self, image, out, routes, prior):
        imports = dict(zip((a for a, _ in image.kernel_thunks()), KERNEL_IMPORTS, strict=True))
        rows, edges = [], []
        csvfile(out, "extra_switches", "site input index pointer target",
                [(hx(pc), value, i, hx(p), hx(dest)) for pc, value, i, p, dest in self.switches])
        for pc in sorted(self.indirect.keys() | prior.keys() | self.reviewed.keys()):
            sec = owner(self.ranges, pc)
            op, arg = self.indirect.get(pc, ("", ""))
            saved = self.reviewed.get(pc)
            details = ""
            slot = re.fullmatch(r"dword ptr \[(0x[0-9a-f]+)\]", arg)
            if not op:
                label = "prior_only"
            elif saved:
                label, details = saved["classification"], saved["evidence"]
            elif pc in self.tables:
                label, details = "table", " ".join(map(hx, self.tables[pc]))
            elif pc in (0x2AE656, 0x2AE6EC):
                require(arg in ("dword ptr [ecx + 4]", "dword ptr [edx + 4]"), hx(pc))
                label, details = "dynamic candidate", "private data vtable+4"
            elif slot and int(slot[1], 16) in imports:
                label, details = "kernel slot", imports[int(slot[1], 16)]
            elif "*" in arg:
                label = "indexed_unknown"
            elif "[" in arg:
                label = "memory_unknown"
            else:
                label = "register_unknown"
            if pc in prior and op:
                require(prior[pc]["kind"].lower() == op, f"prior transfer kind {hx(pc)}")
            rows.append((sec, hx(pc), self.owners(pc), op, arg, label, details,
                         pc in prior if prior else "", pc in routes))
        for site, targets in sorted(self.edges.items()):
            for kind, dest in targets:
                if kind == "next":
                    continue
                section = image.section_of(dest)
                edges.append((hx(site), self.owners(site), kind, hx(dest),
                              section[0] if section else "outside", dest in self.entries, site in routes))
        csvfile(out, "sdk_indirect", "section site parents op operand type evidence in_prior from_text", rows)
        csvfile(out, "sdk_edges", "site parents kind dest section entry from_text", edges)
        return Counter(r[0] for r in rows if r[3])

    def owners(self, pc):
        return " ".join(hx(p) for p in sorted(self.parents.get(pc, ())))
