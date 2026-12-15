"""Verify depth queue and quad replay sites in retail Gladius and survey XRND draw groups."""
import argparse
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from struct import pack

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

import audit_materials
import audit_visibility
from audit_xbe_graphics import ROOT, SHA, csvfile
from xbe import Xbe

CALLS = {
    0x1E8830: [0x1CEA42], 0x176BE0: [0x1E883C], 0x1E8560: [0x1CD4BC],
    0x1E8610: [0x1CD349], 0x1E89E0: [0x1CD389], 0x1E8B00: [0x1FC28E],
    0x1E8890: [0x2112FE], 0x273944: [0x1E88ED, 0x1E8B9A, 0x6FEBA],
    0x1BDC40: [0x1BDE60], 0x1BDC80: [0x1BDE78], 0x1BDE30: [0x1FC1C9, 0x21A8B4],
    0x1BD670: [0x1E8642, 0x21A534], 0x21A500: [0x1E8675],
    0x1BC920: [0x21A7D7, 0x1E8A1E], 0x1BC990: [0x21A7FB], 0x1BCA10: [0x21A81F],
    0x2AAF40: [0x21A846, 0x21AA21], 0x2A71E0: [0x21A866, 0x21A877, 0x21AA3D, 0x21AA4E],
    0x1EF3E0: [0x1FC320, 0x1FC3AC, 0x21A98F, 0x21A9E4],
    0x2A7670: [0x21A8E7], 0x1EF330: [0x21A907], 0x2AD9D0: [0x21A91B],
    0x1E86B0: [0x6FE91, 0x6FED6], 0x1E8960: [0x6FEF9],
    0x1BD1E0: [0x1E8A04], 0x1BD260: [0x1E8A0A], 0x1BD770: [0x1E8A0F],
    0x1BD6D0: [0x1E8A14], 0x1C2340: [0x1E8A8D], 0x1C25C0: [0x1E8AA9],
    0x1E8730: [0x1E8AB0], 0x1C24E0: [0x1E8AC8],
}
IMM = {
    0x1E8831: 0x37DC0, 0x1E885C: 0x36B00, 0x1E8864: 0x640,
    0x1BDC49: 100, 0x1BDC89: 100, 0x1E8B0C: 300, 0x1E8BB4: 6,
    0x1E88F2: 2047, 0x1E8B9F: 2047, 0x1E8637: 2048, 0x1E8666: 24,
    0x2112F6: 2, 0x2112EF: 0x37F920, 0x21A7AA: 2047, 0x21A8B2: 6,
    0x21A986: 1, 0x21A9DB: 1, 0x1EF50D: 1, 0x21A70A: 0x302,
    0x21A734: 0x303, 0x21A763: 0x8006, 0x1BD1F7: 0x40304, 0x1BD784: 0x4035C,
    0x1E8A66: 0x4CF4C0, 0x1E89D0: 48, 0x1E8ABC: 48, 0x1E8A8B: 8,
}
# Check both sides of the linked list, branch direction and late mask reads.
OPS = {
    0x1E88EA: "fmul dword ptr [esi + 0xc]", 0x1E8B97: "fmul dword ptr [esi + 0xc]",
    0x1E8652: "movzx ecx, word ptr [eax + 8]", 0x1E865E: "mov dword ptr [ecx], eax",
    0x1E8660: "mov dword ptr [eax + 0xc], esi", 0x1E866C: "jl 0x1e8652",
    0x21A9F6: "mov ebx, dword ptr [ebx + 0xc]", 0x21AA01: "dec dword ptr [esp + 0x1c]",
    0x21AA05: "jns 0x21a7b2", 0x21AAA6: "mov dword ptr [ebp + 4], ebx",
    0x21A883: "je 0x21a99a", 0x21A88A: "je 0x21a940", 0x21A891: "jne 0x21a9f6",
    0x21A980: "mov eax, dword ptr [ebp + 0x38]", 0x21A9D5: "mov edx, dword ptr [eax + 0x38]",
    0x1FC39B: "mov eax, dword ptr [ebp + edx*4 + 0x7c]", 0x1FC39F: "or eax, ecx",
    0x211311: "mov dword ptr [ecx + eax*8 - 4], esi", 0x21A89A: "mov edi, dword ptr [ebx + 0x14]",
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    calls = {site: dest for dest, sites in CALLS.items() for site in sites}
    for site, value in {**calls, **IMM}.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
        check(ins and (site not in calls or ins.bytes[0] == 0xE8) and ins.operands
              and ins.operands[-1].type == X86_OP_IMM and ins.operands[-1].imm == value,
              f"instruction {site:08X}")
    for site, expected in OPS.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1))
        check(f"{ins.mnemonic} {ins.op_str}" == expected, f"operation {site:08X}")
    check(x.read(0x358C6C, 4) == pack("<f", 2047), "bucket scale")
    print(len(calls), "calls,", len(IMM), "immediates,", len(OPS), "operations and scale checked")


def scan(path):
    _, materials = audit_materials.scan(path)
    _, visibility = audit_visibility.scan(path)
    masks = {(key, chunk, off): (int(mask, 16), int(union, 16))
             for key, chunk, off, mask, union, *_ in visibility}
    check(len(masks) == len(visibility), "duplicate visibility row")
    counts = defaultdict(Counter)
    rows, stats = [], Counter()
    for key, chunk, group, index, off, mat, program in materials["pairs"]:
        mask, union = masks.pop((key, chunk, off))
        counts[key, chunk][group] += 1
        stats[group] += 1
        stats[group + "_lod"] += bool(mask & union)
        stats[group + "_other"] += bool(mask & ~union)
        rows.append((key, chunk, group, index, off, mat, program,
                     f"{mask & union:08X}", f"{mask & ~union:08X}"))
    check(not masks, "unmatched visibility rows")
    for count in counts.values():
        stats["models_" + "".join(sorted(count))] += 1
        stats["max_B"] = max(stats["max_B"], count["B"])
    return stats, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    audit(Xbe(args.xbe))
    if args.bec:
        stats, rows = scan(args.bec)
        args.out.mkdir(parents=True, exist_ok=True)
        csvfile(args.out, "queue_groups",
                "key chunk group index submesh material program lod_bits other_bits", rows)
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
