"""Check pixel packet headers and combiner dispatch in the retail Gladius XBE."""
import argparse
import hashlib
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

from audit_xbe_graphics import ROOT, SHA, csvfile
from xbe import Xbe

OPS = """
DISABLE SELECTARG1 SELECTARG2 MODULATE MODULATE2X MODULATE4X
ADD ADDSIGNED ADDSIGNED2X SUBTRACT ADDSMOOTH BLENDDIFFUSEALPHA
BLENDCURRENTALPHA BLENDTEXTUREALPHA BLENDFACTORALPHA BLENDTEXTUREALPHAPM
PREMODULATE MODULATEALPHA_ADDCOLOR MODULATECOLOR_ADDALPHA
MODULATEINVALPHA_ADDCOLOR MODULATEINVCOLOR_ADDALPHA DOTPRODUCT3
MULTIPLYADD LERP BUMPENVMAP BUMPENVMAPLUMINANCE
""".split()
ARGS = "DIFFUSE CURRENT TEXTURE TFACTOR SPECULAR TEMP".split()

# Header instruction, first definition word, payload count. Last group is conditional.
GROUPS = [(0x2AF3A3, 0, 8), (0x2AF3B5, 10, 32), (0x2AF3CF, 42, 1),
          (0x2AF3DF, 43, 2), (0x2AF401, 45, 9), (0x2AF41E, 55, 2),
          (0x2AF44B, 8, 2)]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True

    def block(start, end):
        code = list(cs.disasm(x.read(start, end - start), start))
        check(code and code[-1].address + code[-1].size == end, f"decode {start:08X}")
        return {i.address: i for i in code}

    def header(i):
        a, b = i.operands
        check(i.mnemonic == "mov" and a.type == X86_OP_MEM and b.type == X86_OP_IMM,
              f"header at {i.address:08X}")
        return b.imm

    packets = []
    bind = block(0x2AF3A3, 0x2AF475)
    cursor = 0
    for site, first, count in GROUPS:
        ins = bind[site]
        h = header(ins)
        check(ins.operands[0].mem.disp == cursor and h >> 18 == count, f"group {site:X}")
        cursor += 4 * (1 + count)
        for j in range(count):
            slot = first + j
            method = (h & 0x1FFF) + 4 * j
            check(x.u32(0x342FC0 + 4 * slot) == 0x40000 + method, f"state {slot}")
            packets.append((f"{site:08X}", f"{slot * 4:02X}", slot, f"{method:04X}",
                            "explicit final" if first == 8 else "bind"))
    check(cursor == 252 and {r[2] for r in packets} == set(range(57)) - {54}, "coverage")

    constants = block(0x2AF490, 0x2AF757)
    for va, f in [(0x38A3A0, 1), (0x596CE0, 0), (0x38A3B0, 255)]:
        check(struct.unpack("<4f", x.read(va, 16)) == (f,) * 4, f"vector {va:X}")
    for n in range(16):
        check(x.u32(0x38A3C0 + 4 * n) == n * 0x11111111, f"selector {n}")
    stores = [i for i in constants.values() if i.mnemonic == "mov"
              and i.operands[0].type == X86_OP_MEM and i.operands[1].type == X86_OP_IMM]
    slots = [*range(10, 26), 43, 44]
    check(len(stores) == 19 and header(stores[-1]) == 0xC181C, "constant zero")
    for i, slot in zip(stores, slots):
        check(header(i) == x.u32(0x342FC0 + 4 * slot), f"constant {slot}")
        prev = constants[i.address - 6]
        check(prev.mnemonic == "mov" and prev.operands[0].type == X86_OP_MEM
              and prev.operands[0].mem.disp == 0x2C53D0 + 4 * slot, f"mirror {slot}")

    comb = block(0x2B9F30, 0x2BA487)
    arg = block(0x2B9B20, 0x2B9BA1)
    tables = []
    for code, site, base, labels, first_value, start, stop in [
            (comb, 0x2B9FE7, 0x2BA488, OPS, 1, 0x2B9FEE, 0x2BA316),
            (arg, 0x2B9B26, 0x2B9BA4, ARGS, 0, 0x2B9B2D, 0x2B9B78)]:
        jump = code[site]
        mem = jump.operands[0].mem
        check(jump.mnemonic == "jmp" and mem.disp == base and mem.scale == 4, "dispatch")
        for idx, name in enumerate(labels):
            entry = base + 4 * idx
            target = x.u32(entry)
            check(start <= target < stop and target in code, f"target {name}")
            tables.append((f"{site:08X}", idx + first_value, name, f"{entry:08X}", f"{target:08X}"))
    calls = [i for va, i in comb.items() if 0x2B9FEE <= va < 0x2BA316 and i.mnemonic == "call"]
    check(calls and all(i.operands[0].type == X86_OP_IMM and i.operands[0].imm == 0x2B9B20
                        for i in calls), "combiner case calls")
    for site, value in [(0x2BA3DD, 0x200AC0), (0x2BA3E5, 0x201E40),
                        (0x2BA3ED, 0x200260), (0x2BA3F8, 0x200AA0),
                        (0x2BA40A, 0x41E60), (0x2BA44E, 0x403B8)]:
        check(header(comb[site]) == value, f"fixed header {site:X}")
    # Confirm the two replay sites and the loop's hardware method bounds.
    setter = block(0x2AF290, 0x2AF310)
    setter.update(block(0x2AF310, 0x2AF3A3))
    for site in (0x2AF2F4, 0x2AF39E):
        i = setter[site]
        check(i.mnemonic == "call" and i.operands[0].imm == 0x2A5E00, "bump replay")
    replay = block(0x2A5E00, 0x2A5E6A)
    for site, op, value in [(0x2A5E13, "mov", 0x181B68), (0x2A5E20, "add", 0x2C5228),
                            (0x2A5E4B, "add", 0x40), (0x2A5E54, "add", 0x80),
                            (0x2A5E5A, "cmp", 0x181BE8)]:
        i = replay[site]
        check(i.mnemonic == op and i.operands[1].imm == value, f"bump loop {site:X}")
    check(header(block(0x2B60C9, 0x2B60DC)[0x2B60C9]) == 0x41E70, "stage program")
    return packets, tables, len(calls)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = p.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        p.error("Expected original build 5558 default.xbe")
    packets, tables, count = audit(Xbe(args.xbe))
    args.out.mkdir(parents=True, exist_ok=True)
    csvfile(args.out, "pixel_words", "header_va def_offset_hex state method_hex condition", packets)
    csvfile(args.out, "combiner_tables", "dispatch_va value name entry_va target_va", tables)
    print(f"{len(packets)} bind words, 18 constant destinations, {len(tables)} table entries, "
          f"{count} combiner input call sites")


if __name__ == "__main__":
    main()
