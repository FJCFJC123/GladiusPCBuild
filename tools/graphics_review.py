"""Replay instruction checks for the label review and reconcile optional local evidence."""
import argparse
import csv
import hashlib
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32

from audit_xbe_graphics import ROOT, SHA, LIBS, boundaries, csvfile
from graphics_flow import REVIEW_BLOCKS, block_transfers, hx, require
from xbe import Xbe


# Site and expected call target, independently checked in the retail executable.
CALLS = {
    0xD0901: 0x1A5990, 0x10C120: 0x1A5990, 0x209D9F: 0x1EE3C0, 0x2363E9: 0x215F30,
    0x1C171F: 0x1C02D0, 0x1C1733: 0x1AB260, 0x1C1783: 0x1BF6A0,
    0x199E59: 0x196F80, 0x199EF9: 0x195620, 0x1B4D1E: 0x1B2A80,
    0x1B8FA1: 0x44690, 0x1B9889: 0x1B8F60, 0x1B9A59: 0x1B8F60, 0x1B9C0A: 0x1B8F60,
    0x1E5D7A: 0x1ADD60, 0x1E6E9A: 0x1E6CB0, 0x1E6EBD: 0x1FBF10,
    0x1EF438: 0x173527, 0x1EF43F: 0x1EE100, 0x1EF508: 0x2A72E0,
    0x20CE63: 0x20BD60, 0x20CE77: 0x20BEB0, 0x20CEA4: 0x20BCA0,
    0x20CEB8: 0x20BEB0, 0x20CEDC: 0x20BEB0, 0x20F103: 0x20EF90,
    0x215F50: 0x215B60, 0x215F57: 0x215BF0, 0x256120: 0x25C890,
    0x256134: 0x255740, 0x25613E: 0x25C8A0, 0x256152: 0x255C10,
    0x256177: 0x25C890, 0x25618B: 0x255740, 0x2561A9: 0x255C10,
    0x2A7AAE: 0x2A6CB0, 0x2AC92B: 0x2B71B0, 0x2AC937: 0x2A7A80,
    0x2ACA92: 0x2A7A80, 0x2E89A8: 0x2E87E1, 0x2B62DA: 0x2A7AE0,
    0x1EF2BB: 0x2C8742, 0x1EF2CD: 0x2A72E0, 0x272CB7: 0x2B1050,
    0x272CD2: 0x2AE050, 0x272CE7: 0x2CBEDB, 0x272D49: 0x285DF5,
    0x2CBFB7: 0x2F286A, 0x2CBFDE: 0x2CB52E, 0x2CB709: 0x2F2119,
    0x2F0E0E: 0x2F090B, 0x2F0D4D: 0x2F0894, 0x2F08C8: 0x3026A3, 0x2F08DF: 0x2FFD9F,
    0x2F0902: 0x2F0751, 0x2F0798: 0x2EBC4F, 0x2F07C4: 0x2F02E6, 0x2F0399: 0x2F0086,
}
UV_GROUPS = {
    0x70D70: (0x70EDC, 0x70F1B, 0x70F5A, 0x70F99),
    0x179EA0: (0x179F7D, 0x179FC7, 0x17A011, 0x17A04C),
    0x1BE6A0: (0x1BE80F, 0x1BE84A, 0x1BE885, 0x1BE8C0),
    0x1CD5F0: (0x1CD7C9, 0x1CD808, 0x1CD83A, 0x1CD87C),
    0x1CD960: (0x1CDBAD, 0x1CDBEC, 0x1CDC1E, 0x1CDC60),
}
OPS = {
    0x1C16B4: "mov esi, dword ptr [esp + 0x14]", 0x1C1704: "push esi",
    0x1C1732: "push esi", 0x1C173B: "jne 0x1c178b", 0x1C174B: "push -1",
    0x199E5E: "cmp eax, dword ptr [esi + 0x14]", 0x199F00: "mov dword ptr [esi + 8], edx",
    0x1B2A93: "mov word ptr [esi + 8], cx", 0x1B4D2D: "mov dword ptr [eax + 4], edx",
    0x1B4D30: "mov dword ptr [eax], 0", 0x1B8FAE: "mov dword ptr [esi + 0x58], eax",
    0x1B8FB5: "mov dword ptr [esi + 0x64], ebx", 0x1B8FB8: "mov dword ptr [esi + 0x60], ebx",
    0x1E5D9A: "mov dword ptr [0x4cf1e4], eax", 0x1E5DB6: "mov dword ptr [ecx + edx + 0xc], edi",
    0x1E6EA6: "mov eax, dword ptr [esi + 0x18]", 0x1E6EA9: "mov dword ptr [eax + 0x38], ecx",
    0x1E6EAC: "mov edx, dword ptr [esi + 0x18]", 0x1E6EB1: "mov dword ptr [edx + 0x34], 0",
    0x1EF431: "lea esi, [ebx + 0x140]", 0x1EF43D: "push esi", 0x1EF43E: "push esi",
    0x1EF4FF: "push 0x30", 0x1EF503: "mov ecx, 0xa8", 0x20E2F3: "push 0x35c2a8",
    0x20E301: "push 0x35c260", 0x20ECEC: "push 0x35c7ec",
    0x20CE21: "test bl, 4", 0x20CE28: "and eax, 0x10", 0x20CE91: "test bl, 3",
    0x20CE94: "jne 0x20cead", 0x20F10C: "mov dword ptr [esi + ecx + 4], eax",
    0x20F144: "mov eax, dword ptr [edx + 4]", 0x20F147: "cmp eax, dword ptr [ecx]",
    0x20F149: "je 0x20f158", 0x20F153: "jmp 0x2aee50",
    0x215F35: "mov eax, dword ptr [esi + 0xac]",
    0x215F3F: "cmp dword ptr [esi + 0xb8], 1", 0x236417: "mov dword ptr [esi + 8], 3",
    0x256127: "je 0x25613e", 0x25613D: "ret", 0x25617E: "je 0x256195",
    0x25C890: "mov eax, 1", 0x25C895: "ret", 0x25C8A0: "mov eax, 1", 0x25C8A5: "ret",
    0x2A7A9B: "mov dword ptr [eax], 0x41e9c", 0x2A7AA2: "mov dword ptr [eax + 4], 0",
    0x2AC930: "push 8", 0x2AC932: "push 0x2baa68", 0x2ACA89: "push 8",
    0x2ACA8B: "lea eax, [esi + 0x1098]", 0x2E87B3: "bsf eax, dword ptr [esp]",
    0x2E87B7: "pop ecx", 0x2E87B8: "ret", 0x2E89AD: "test byte ptr [ebp + 0x1a], 1",
    0x2E89B3: "and dword ptr [edi], 0xfffffff7",
    0x2AE656: "call dword ptr [ecx + 4]", 0x2AE6EC: "call dword ptr [edx + 4]",
    0x2AEA99: "cmp eax, 3", 0x2B3186: "cmp ecx, 7", 0x2EBD19: "cmp edx, 0x18",
    0x1B2780: "jmp 0x1b2650", 0x1BFFF0: "jmp 0x1bf8a0",
    0x1C0010: "jmp 0x1bf960", 0x244FE0: "jmp 0x22b640",
}
# Pixel bind table cells accidentally included as function names in the external CSV.
PACKETS = {0x2AF3CF: ("A8", 0x17F8, 1), 0x2AF3DF: ("AC", 0x1E20, 2),
           0x2AF401: ("B4", 0x1E40, 9), 0x2AF41E: ("DC", 0x1E74, 2)}


def check_sites(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    for site, op in {**OPS, **{a: f"call {t:#x}" for a, t in CALLS.items()}}.items():
        ins = next(cs.disasm_lite(x.read(site, 15), site))
        require(" ".join(ins[2:]).strip() == op, f"check {hx(site)} {op} vs {ins[2:]}")
    extra = block_transfers(x)
    require(set(extra.values()) == set(REVIEW_BLOCKS), "missing transfer from reviewed block")
    for base, expected in UV_GROUPS.items():
        actual = [pc for pc, _, op, arg in cs.disasm_lite(x.read(base, expected[-1]+5-base), base)
                  if op == "call" and arg == "0x700b0"]
        require(actual == list(expected), f"UV group {hx(base)}")
    for pc, (_, method, count) in PACKETS.items():
        _, _, op, arg = next(cs.disasm_lite(x.read(pc, 15), pc))
        require(op == "mov" and arg.endswith(f", {count << 18 | method:#x}"), hx(pc))
    for i, p in enumerate((0x35C2A8, 0x35C260, 0x35C7EC)):
        line = x.read(p, 80).split(b"\0")[0]
        require(f"VS_WORLDVIEW_MATRIX+{i}".encode() in line and
                (b"oFog" if i == 2 else b"oT") in line, hx(p))
    require(x.read(0x3648AC, 14) == b"SaveImage.xbx\0", "save image path")
    print(len(CALLS), "calls,", len(OPS), "operations, five UV groups and four pixel headers verified")


def scan_incoming(x, addresses):
    """Look independently for relative calls and jumps in the principal code sections."""
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    found = defaultdict(dict)
    for section in (".text", *LIBS, "DSOUND", "XPP", "PSGSFD00", "PSGSFD_I", "PSGSFD_B", "PSGSFD_P"):
        base, data = x.section_bytes(section)
        hits = {}
        for match in re.finditer(rb"[\xe8\xe9]", data[:-4]):
            off = match.start()
            dest = base+off+5+struct.unpack_from("<i", data, off+1)[0]
            if dest in addresses:
                hits[base+off] = dest
        evidence = boundaries(base, data, cs, set(hits)) if section == ".text" else {}
        for pc, dest in hits.items():
            found[dest][pc] = evidence.get(pc, "byte candidate")
    return found


def reconcile(x, snapshot, external, out):
    with snapshot.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    with external.open(encoding="utf-8-sig", newline="") as f:
        audit = list(csv.DictReader(f))
    starts = {int(r["address"], 16): r for r in rows}
    records = {int(r["addr"], 16): r for r in audit}
    require(len(rows) == len(starts) == 692 and len(audit) == len(records) == 696 and
            set(records) == starts.keys() | PACKETS.keys(), "expected the full 06241f1 review")
    incoming = scan_incoming(x, starts)
    blocks = block_transfers(x)
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    instructions, seen, facts, gaps = Counter(), {}, [], []
    for a, r in starts.items():
        require(r["name"] == records[a]["doc_name"], f"name {hx(a)}")
        pcs = [a+int(i, 16) for i in r["offsets"].split()]
        require(pcs and min(pcs) == a and len(pcs) == len(set(pcs)), f"entry {hx(a)}")
        for pc in pcs:
            sec = x.section_of(pc)
            require(sec and pc < sec[1]+sec[4], f"file backing {hx(pc)}")
            ins = next(cs.disasm_lite(x.read(pc, min(15, sec[1]+sec[4]-pc)), pc, 1), None)
            require(ins is not None, f"decode {hx(pc)}")
            seen[pc] = ins
            instructions[a] += 1
        for pc, nxt in zip(sorted(pcs), sorted(pcs)[1:]):
            end = pc+seen[pc][1]
            if end > nxt:
                gaps.append((hx(a), hx(pc), hx(nxt), hx(end)))
    by_site = []
    for a, row in sorted(records.items()):
        if a in PACKETS:
            require(row["doc_name"] == PACKETS[a][0], "unexpected packet offset")
            facts.append((hx(a), row["doc_name"], row["verdict"], "packet_header", "", "", "", "", ""))
            continue
        refs = {int(t.split(":")[0], 16) for t in starts[a]["incoming"].split()
                if t.endswith(("_CALL", "_JUMP"))}
        counts = Counter()
        for pc in sorted(incoming[a].keys() | refs):
            evidence = incoming[a].get(pc, "other_xref")
            if pc in seen and seen[pc][2] in ("call", "jmp") and seen[pc][3] == hex(a):
                evidence = "reviewed_boundary"
            if pc in refs:
                status = "in_ghidra"
            elif evidence.startswith("linear ") or evidence == "reviewed_boundary":
                status = "additional_boundary"
            elif (pc, a) in blocks:
                evidence = "checked block " + hx(blocks[pc, a])
                status = "additional_block"
            else:
                status = "unresolved"
            counts[status] += 1
            by_site.append((hx(a), hx(pc), evidence, status))
        facts.append((hx(a), row["doc_name"], row["verdict"], "entry", instructions[a],
                      len(refs), counts["additional_boundary"]+counts["additional_block"], counts["unresolved"],
                      int(row["facts_checked"])-int(row["facts_confirmed"])))
    csvfile(out, "review_rows", "address name prior_verdict kind instructions ghidra_branches "
            "extra_candidates unresolved prior_fact_delta", facts)
    csvfile(out, "review_xrefs", "entry site evidence status", by_site)
    csvfile(out, "review_overlaps", "entry pc next_pc decoded_end", gaps)
    print(len(starts), "entries,", sum(instructions.values()), "instruction starts including shared code,",
          len(seen), "distinct,", len(gaps), "overlaps")
    print("Incoming transfers", dict(Counter(r[-1] for r in by_site)))
    require(not gaps, "review overlapping decodes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--snapshot", type=Path, help="Local Ghidra instruction offsets and references")
    parser.add_argument("--external", type=Path, help="Original independent CSV at 06241f1")
    parser.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit/coverage")
    args = parser.parse_args()
    if bool(args.snapshot) != bool(args.external):
        parser.error("Supply --snapshot and --external together")
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected build 5558 default.xbe")
    x = Xbe(args.xbe)
    check_sites(x)
    if args.snapshot:
        args.out.mkdir(exist_ok=True, parents=True)
        reconcile(x, args.snapshot, args.external, args.out)


if __name__ == "__main__":
    main()
