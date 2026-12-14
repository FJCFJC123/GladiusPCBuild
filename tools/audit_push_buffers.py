"""Audit original Gladius inline submissions, fence paths and notification dispatch."""
import argparse
import hashlib
import re
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

from audit_xbe_graphics import ROOT, SHA, csvfile
from xbe import Xbe

# BeginPush call, EndPush call, primitive, inline word count
DRAWS = [(0x1C260C, 0x1C26A0, 8, 8), (0x1C27DF, 0x1C28B3, 8, 16),
         (0x1C292C, 0x1C29D8, 8, 8), (0x1C2B1F, 0x1C2C0B, 8, 16),
         (0x1C2C8C, 0x1C2D0C, 4, 4)]
CALLS = {
    0x1C24E0: [0x1C25C9], 0x1C2340: [0x1C25E2],
    0x1C21C0: [0x1C2358, 0x1C2602, 0x1C27D5, 0x1C2922, 0x1C2B15, 0x1C2C82],
    0x2ABE10: [0x1C2155, 0x1C23C2] + [r[0] for r in DRAWS],
    0x2ABE30: [0x1C2175, 0x1C2563] + [r[1] for r in DRAWS],
    0x2AE800: [0x1EDE1A, 0x1EE1C5],
    0x2B7230: [0x2ABE18, 0x2AFF62, 0x2B028C, 0x2B02FC],
    0x2AC1D0: [0x2AC319, 0x2AC35B],
    0x2AC320: [0x1EE0EA, 0x1EE309, 0x1EF650, 0x2B01CA, 0x2B03C0],
    0x2ABE90: [0x2AC04F, 0x2AC2E3, 0x2AC2F9],
    0x2ABFB0: [0x2AC08A, 0x2AC2F2, 0x2B0149, 0x2ADC1C, 0x2AD7DA, 0x2AD91C],
    0x2ABA60: [0x2AC21F], 0x2AC060: [0x2AC2BE],
    0x2ABBD0: [0x2AC092, 0x2ABD2F], 0x2ABCD0: [0x2AC0A4, 0x2AC0EE, 0x2AC134],
    0x2AB820: [0x2AC0F8, 0x2AC13E], 0x2ABD50: [0x2AC12C, 0x2AC15D, 0x2B4568, 0x2B4586],
    0x2B01F0: [0x21924A], 0x2B0280: [0x219275], 0x2B0380: [0x2B0306],
    0x2AD390: [0x2B01D7], 0x2AFBC0: [0x2B0023, 0x2B4563, 0x2B4581],
    0x2B4410: [0x2B4706],
}
JUMPS = {0x1C21B8: 0x2ABE30, 0x2ABE26: 0x2AC320, 0x219280: 0x2B02F0}
NOTIFICATIONS = [0x4438, 0x4605, 0x4605, 0x4605, 0x4593, 0x45AC, 0x45AC,
                 0x45C6, 0x45EE, 0x4605, 0x4543, 0x4575, 0x454B, 0x457B]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fixed_draw(x, cs, begin, end, prim, words):
    # Track immediate headers, register-carried BEGIN_END and every EAX-relative store.
    total = words + 7
    check(x.read(begin - 2, 2) == bytes([0x6A, total]), f"reservation {begin:X}")
    start = begin + 5
    regs, stores = {}, {}
    for i in cs.disasm(x.read(start, end - start), start):
        args = i.operands
        if i.mnemonic not in ("mov", "movss") or len(args) != 2:
            continue
        dst, src = args
        value = src.imm if src.type == X86_OP_IMM else None
        if dst.type == X86_OP_REG:
            regs[dst.reg] = value
        elif dst.type == X86_OP_MEM and i.reg_name(dst.mem.base) == "eax":
            off = dst.mem.disp
            check(off % 4 == 0 and dst.size == 4 and off not in stores, f"store {i.address:X}")
            stores[off] = regs.get(src.reg) if src.type == X86_OP_REG else value
    check(set(stores) == set(range(0, total * 4, 4)), f"packet coverage {begin:X}")
    for offset, value in [(0, 0x4194C), (8, 0x417FC), (12, prim),
                          (16, 0x40001818 | words << 18), (total * 4 - 8, 0x417FC),
                          (total * 4 - 4, 0)]:
        check(stores[offset] == value, f"packet {begin:X} +{offset:X}")
    check(x.read(end - 4, 4) == bytes([0x83, 0xC0, total * 4, 0x50]), f"commit {end:X}")
    return f"{begin:08X}", f"{end:08X}", prim, words, total


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    edges = [(site, target, 0xE8) for target, sites in CALLS.items() for site in sites]
    edges.extend((site, target, 0xE9) for site, target in JUMPS.items())
    for site, target, opcode in edges:
        op, delta = struct.unpack("<Bi", x.read(site, 5))
        check(op == opcode and site + 5 + delta == target, f"transfer {site:X}")
    draws = [fixed_draw(x, cs, *r) for r in DRAWS]
    for site, expected in [(0x1EE1BB, 0x8000), (0x1EE1C0, 0x180000),
                           (0x2ABFD7, 0x4A310), (0x2ABFE0, 0x41D70),
                           (0x2ABFEA, 0x41D90), (0x2AC114, 0x40110),
                           (0x2AC11E, 0x40100), (0x2B03D3, 0x40000100)]:
        ins = next(cs.disasm(x.read(site, 15), site))
        arg = ins.operands[-1]
        check(arg.type == X86_OP_IMM and arg.imm == expected, f"operand {site:X}")
    jump = next(cs.disasm(x.read(0x2B4431, 7), 0x2B4431))
    table = jump.operands[0].mem
    check(jump.mnemonic == "jmp" and table.scale == 4 and table.disp == 0x2B4644, "dispatch")
    for idx, low in enumerate(NOTIFICATIONS):
        check(x.u32(table.disp + idx * 4) == 0x2B0000 + low, f"notification {idx+1}")
    return edges, draws


def references(x):
    # Byte candidates only. Neither absence nor presence proves runtime execution.
    targets = {0x2AFF50, 0x2B0430, 0x219240, 0x219270, 0x219280, 0x2B0280, 0x2B02F0, 0x2B01F0}
    counts = {t: [0, 0] for t in targets}
    for name, va, _, raw, size, _ in x.sections:
        data = x.data[raw:raw+size]
        for t in targets:
            counts[t][1] += data.count(struct.pack("<I", t))
        if name in (".text", "D3D", "D3DX", "XGRPH"):
            for match in re.finditer(b"[\\xe8\\xe9]", data[:-4]):
                pos = match.start()
                dest = va + pos + 5 + struct.unpack_from("<i", data, pos + 1)[0]
                if dest in targets:
                    counts[dest][0] += 1
    return [(f"{t:08X}", *counts[t]) for t in sorted(targets)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    x = Xbe(args.xbe)
    edges, draws = audit(x)
    args.out.mkdir(exist_ok=True, parents=True)
    csvfile(args.out, "push_edges", "site target opcode",
            [(f"{s:08X}", f"{t:08X}", f"{op:02X}") for s, t, op in sorted(edges)])
    csvfile(args.out, "push_draws", "begin end primitive inline_words total_words", draws)
    csvfile(args.out, "push_references", "target rel32_candidates literal_candidates", references(x))
    print(f"{len(edges)} transfers, {len(draws)} fixed draws, {len(NOTIFICATIONS)} notifications")


if __name__ == "__main__":
    main()
