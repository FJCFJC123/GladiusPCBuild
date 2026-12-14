"""Read-only graphics inventory for Gladius Xbox. See docs/GRAPHICS_AUDIT.md."""
import argparse
import csv
import hashlib
import re
import struct
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

from d3d_table import entries
from kernel_names import KERNEL_IMPORTS
from xbe import Xbe

SHA = "ffa7da6f4a8b9015e6509c29775b08a3f0a70ea4695b7eb12bf9f4dcd8c22064"
ROOT = Path(__file__).resolve().parents[1]
LIBS = ("D3D", "D3DX", "XGRPH")
PUT, LIMIT = 0x2C5670, 0x2C5674


def csvfile(folder, name, header, rows):
    with (folder / (name + ".csv")).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header.split())
        w.writerows(rows)



def switch_targets(image, va):
    # From the comparisons and indexed jumps in SetDepthClipPlanes and Clear.
    if va == 0x2A65A1:
        base, indices = 0x2A661C, range(4)
    elif va == 0x2AF857:
        base, indices = 0x2AFB70, set(image.read(0x2AFB7C, 26))
    elif va == 0x2AF8C6:
        # Eight pointers before the padding. No local range check on the format.
        base, indices = 0x2AFB98, range(8)
    else:
        return []
    return [image.u32(base + i * 4) for i in indices]


def boundaries(base, text, decoder, sites):
    """Decode from aligned post-padding starts and report uncertain sites separately."""
    found = {}
    # Include at least 2 consecutive INT3 padding bytes, then require 16-byte alignment.
    anchors = [m.end() for m in re.finditer(rb"\xcc{2,}", text) if m.end() % 16 == 0]
    offsets = sorted(addr - base for addr in sites)
    for start, end in zip([0] + anchors, anchors + [len(text)]):
        if bisect_left(offsets, start) == bisect_left(offsets, end):
            continue
        for va, size, mnemonic, op in decoder.disasm_lite(text[start:end], base+start):
            if va in sites and mnemonic in ("call", "jmp") and size == 5:
                found[va] = f"linear from {base+start:08X}"
            for j in range(1, size):
                if va+j in sites:
                    found[va+j] = f"inside {mnemonic} at {va:08X}"
    return found

def walk(image, start, decoder):
    """Follow both sides of direct branches, including tail jumps, but never enter callees."""
    pending, seen, pops, gaps = [start], set(), set(), set()
    while pending:
        va = pending.pop()
        while va not in seen:
            sec = image.section_of(va)
            if not sec or sec[0] not in LIBS or va - sec[1] >= sec[4]:
                gaps.add(f"outside:{va:08X}")
                break
            ins = next(decoder.disasm(image.read(va, 15), va, count=1), None)
            if not ins or ins.mnemonic in ("int3", "ud2", "hlt"):
                gaps.add(f"stop:{va:08X}")
                break
            seen.add(va)
            if ins.mnemonic == "ret":
                pops.add(ins.operands[0].imm if ins.operands else 0)
                break
            if ins.mnemonic.startswith(("j", "loop")):
                op = ins.operands[0]
                if op.type == X86_OP_IMM:
                    pending.append(op.imm & 0xFFFFFFFF)
                elif targets := switch_targets(image, va):
                    pending.extend(targets)
                else:
                    gaps.add(f"indirect:{va:08X}")
                if ins.mnemonic == "jmp":
                    break
            va += ins.size
    return pops, gaps


def implementations():
    src = ROOT / "src"
    sites = defaultdict(list)
    for path in src.glob("d3d*.cpp"):
        for name in re.findall(r"\bd3d_(\w+)\s*\([^;{}]*\)\s*\{", path.read_text(encoding="utf8")):
            sites[name].append(path.name)
    exports = set(re.findall(r"\bd3d_(\w+)", (src / "gladiusport.def").read_text()))
    return sites, exports


def inventory(image, out, decoder):
    table = {a: (n, convention, words, regs) for a, n, convention, words, regs in entries()}
    if len(table) != len(entries()):
        raise ValueError("Duplicate D3D addresses")
    sites, exports = implementations()
    rows, counts = [], Counter()
    for va, (name, convention, words, regs) in sorted(table.items()):
        pops, gaps = walk(image, va, decoder)
        status = "review" if gaps or pops != {4 * words} else "matched exits"
        if len(sites[name]) != 1 or name not in exports:
            status = "review"
        counts[status] += 1
        rows.append((f"{va:08X}", name, convention, " ".join(regs), words*4,
                     " ".join(map(str, sorted(pops))), " ".join(sorted(gaps)), status,
                     " ".join(sites[name]), name in exports))
    csvfile(out, "api", "va name convention registers expected_pop observed_pops gaps status source exported", rows)
    print("D3D table", dict(counts))
    print("Sources", dict(Counter(row[-2] for row in rows)))
    return table, counts["review"]


def state_tables(image, out, table):
    rows = []
    for slot in range(166):
        if slot < 92:
            kind, base = "header", 0x342FC0
        elif slot < 136:
            kind, base = "dirty", 0x342D90
        else:
            kind, base = "setter", 0x2BA330
        address = base + slot * 4
        value = image.u32(address)
        if kind == "setter" and value not in table:
            raise ValueError(f"Unmapped render state {slot}")
        method = f"{value & 0x1ffc:04X}" if kind == "header" else ""
        rows.append((slot, kind, f"{address:08X}", f"{value:08X}", method,
                     table[value][0] if kind == "setter" else ""))
    csvfile(out, "states", "slot kind address value method setter", rows)


def check_dispatchers(image, out, decoder):
    """Cross-check repeated .text comparisons against the SDK's 30 complex slots."""
    starts = (0x178360, 0x178770, 0x178B40, 0x1BC050, 0x1BCD60, 0x1CC7D0, 0x1D67D0,
              0x1EDE30, 0x1FBBC0, 0x20A7D0, 0x2107E0, 0x21A260, 0x21AE50, 0x225220)
    setters = {image.u32(0x2BA330 + i*4): i for i in range(136, 166)}
    rows = []
    for start in starts:
        seen = set()
        comparison = None
        for ins in decoder.disasm(image.read(start, 1024), start):
            if ins.mnemonic == "cmp" and ins.operands[1].type == X86_OP_IMM:
                comparison = ins.operands[1].imm
            if ins.mnemonic not in ("call", "jmp") or ins.operands[0].type != X86_OP_IMM:
                continue
            target = ins.operands[0].imm
            if target not in setters:
                continue
            slot = setters[target]
            if slot in seen or comparison != slot:
                raise ValueError(f"Check comparison for slot {slot} at {ins.address:08X}")
            rows.append((f"{start:08X}", slot, f"{ins.address:08X}", f"{target:08X}"))
            seen.add(slot)
            if len(seen) == 30:
                break
        if len(seen) != 30:
            raise ValueError(f"Incomplete dispatcher at {start:08X}")
    csvfile(out, "dispatchers", "anchor slot site target", rows)
    print("Repeated setter comparisons", len(rows))


def metadata(image, out):
    base, data = image.section_bytes(".XTLID")
    rows = []
    for off in range(8, len(data), 8):
        ordinal, tag, target = struct.unpack_from("<HHI", data, off)
        if tag in (8, 9, 13):
            section = image.section_of(target)
            rows.append((f"{base+off:08X}", tag, ordinal, f"{target:08X}", section[0] if section else ""))
    csvfile(out, "xtlid", "record tag ordinal target section", rows)
    print("Graphics tag counts", dict(Counter(r[1] for r in rows)))


def scan_text(image, out, table, decoder):
    # Byte matches are candidates. Embedded data and overlapping instructions can match too.
    base, text = image.section_bytes(".text")
    transfers, literals = [], []
    for m in re.finditer(rb"[\xe8\xe9]", text):
        i = m.start()
        if i+5 > len(text):
            break
        target = (base+i+5+struct.unpack_from("<i", text, i+1)[0]) & 0xFFFFFFFF
        section = image.section_of(target)
        if section and section[0] in LIBS:
            transfers.append((f"{base+i:08X}", "call" if text[i] == 0xE8 else "jmp",
                              f"{target:08X}", section[0], table.get(target, ("",))[0]))
    evidence = boundaries(base, text, decoder, {int(r[0], 16) for r in transfers})
    transfers = [r + (evidence.get(int(r[0], 16), "review"),) for r in transfers]
    csvfile(out, "transfers", "site candidate target section port_name boundary", transfers)
    print("Boundary checks", dict(Counter(r[-1].split()[0] for r in transfers)))
    for name, value in (("cursor", PUT), ("limit", LIMIT), ("device", 0x2C5668),
                        ("dirty", 0x2C51C8), ("constant_slot", 0x41EA4),
                        ("constant4", 0x100B80), ("constant12", 0x300B80)):
        for hit in re.finditer(re.escape(struct.pack("<I", value)), text):
            literals.append((f"{base+hit.start():08X}", name, f"{value:08X}"))
    csvfile(out, "literals", "operand_candidate kind value", literals)
    print("Transfer candidates", dict(Counter(r[3] for r in transfers)))
    print("Literal candidates", dict(Counter(r[1] for r in literals)))


def packet_candidates(image, out, decoder):
    """Immediate DWORD stores with a possible subchannel-zero method header."""
    rows = []
    for section in (".text", "D3D"):
        base, data = image.section_bytes(section)
        for m in re.finditer(b"\xc7", data):
            ins = next(decoder.disasm(data[m.start():m.start()+15], base+m.start(), count=1), None)
            if not ins or ins.mnemonic != "mov" or len(ins.operands) != 2:
                continue
            dst, src = ins.operands
            if dst.type != X86_OP_MEM or src.type != X86_OP_IMM or dst.size != 4:
                continue
            word = src.imm & 0xFFFFFFFF
            count, method = (word >> 18) & 0x7FF, word & 0x1FFC
            if word & 0xA003E003 or not count or not method:
                continue
            rows.append((section, f"{ins.address:08X}", f"{word:08X}", f"{method:04X}",
                         count, int(bool(word & 0x40000000)), ins.reg_name(dst.mem.base) or "absolute"))
    csvfile(out, "packet_candidates", "section site header method count non_incrementing base", rows)
    print("Possible immediate packets", dict(Counter(r[0] for r in rows)))


def indirect_d3d(image, out, decoder):
    """Check the indirect sites in the initial Ghidra D3D section survey."""
    imports = dict(zip(dict(image.kernel_thunks()), KERNEL_IMPORTS))
    direct_slots = [
        0x2A891D, 0x2A8AB8, 0x2A8B11, 0x2AA978, 0x2AA9A7, 0x2AA9DA, 0x2AB27A, 0x2AB2CA,
        0x2AB2D5, 0x2AB2DD, 0x2AB3AD, 0x2AB3CD, 0x2AB3D7, 0x2AB3DE, 0x2AC61F, 0x2AC694,
        0x2AC6AE, 0x2AC6C0, 0x2B2214, 0x2B222C, 0x2B3B48, 0x2B3FF3, 0x2B41B8, 0x2B459E,
        0x2B508F, 0x2B5100, 0x2B5117, 0x2B511E, 0x2B5144, 0x2B54AB, 0x2B54BB, 0x2B5631,
        0x2B563B, 0x2B770B, 0x2B7975, 0x2B7AB1, 0x2B7ABE, 0x2B7D97, 0x2B7F01, 0x2B7F3C,
        0x2B81B4, 0x2B882B, 0x2B8841, 0x2B894C, 0x2B8A9E,
    ]
    # Register provenance observed in the preceding block. This is static evidence.
    via_register = {
        0x2AC1B9: 0x33B2D8, 0x2AC64A: 0x33B3B0, 0x2AC665: 0x33B3B0,
        0x2AC6CF: 0x33B3B0, 0x2B51AE: 0x33B3BC, 0x2B51C0: 0x33B3BC,
    }
    # First pointer and number of observed consecutive entries, not legal input ranges.
    tables = {
        0x2A4D92: (0x2BA550, 30), 0x2A65A1: (0x2A661C, 4), 0x2AF857: (0x2AFB70, 3),
        0x2AF8C6: (0x2AFB98, 8), 0x2B2F83: (0x2B2FD4, 10), 0x2B313F: (0x2B31EC, 10),
        0x2B325B: (0x2B3298, 8), 0x2B4431: (0x2B4644, 14), 0x2B65B0: (0x2B6830, 4),
        0x2B7598: (0x2B75EC, 7), 0x2B9B26: (0x2B9BA4, 6), 0x2B9FE7: (0x2BA488, 26),
    }
    dynamic = {
        0x2AC0E6: "ESI+19EC", 0x2AC17C: "ESI+19EC", 0x2AE1DB: "vtable+8",
        0x2AE76F: "vtable+8", 0x2B41E5: "ESI+190", 0x2B428D: "ESI+848",
        0x2B453C: "ESI+18C", 0x2B45B9: "ECX+401A88",
    }
    rows = []
    for va in sorted([*direct_slots, *via_register, *tables, *dynamic]):
        ins = next(decoder.disasm(image.read(va, 15), va, count=1))
        if ins.mnemonic not in ("call", "jmp") or ins.operands[0].type == X86_OP_IMM:
            raise ValueError(f"Unexpected transfer at {va:08X}")
        if va in direct_slots:
            kind, evidence = "kernel slot", imports[ins.operands[0].mem.disp]
        elif va in via_register:
            kind, evidence = "kernel register candidate", imports[via_register[va]]
        elif va in tables:
            base, count = tables[va]
            targets = [image.u32(base + 4*i) for i in range(count)]
            if any(not 0x2A4CE0 <= t < 0x2C45A4 for t in targets):
                raise ValueError(f"Unexpected table at {base:08X}")
            kind, evidence = "table", " ".join(f"{t:08X}" for t in targets)
        else:
            kind, evidence = "dynamic candidate", dynamic[va]
        rows.append((f"{va:08X}", ins.mnemonic, kind, evidence))
    csvfile(out, "d3d_indirect", "site instruction classification evidence", rows)
    print("Indirect D3D sites", dict(Counter(r[2] for r in rows)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit")
    args = p.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        p.error("Different XBE revision. Verify address tables before using this audit.")
    image = Xbe(args.xbe)
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)
    decoder.detail = True
    args.out.mkdir(parents=True, exist_ok=True)
    table, review = inventory(image, args.out, decoder)
    state_tables(image, args.out, table)
    check_dispatchers(image, args.out, decoder)
    metadata(image, args.out)
    scan_text(image, args.out, table, decoder)
    indirect_d3d(image, args.out, decoder)
    packet_candidates(image, args.out, decoder)
    if review:
        raise SystemExit("Review flagged entries in api.csv")


if __name__ == "__main__":
    main()
