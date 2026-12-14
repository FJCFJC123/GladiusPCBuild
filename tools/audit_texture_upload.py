"""Trace PTTP texture transfers and compare PFHD ranges to Xbox and PC mip walks."""
import argparse
import hashlib
import struct
from collections import Counter
from pathlib import Path

from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec
from xbe import Xbe


def chunks(data):
    pos = 0
    while pos + 16 <= len(data):
        tag, size, version, count = struct.unpack_from("<4sIII", data, pos)
        if size < 16 or pos + size > len(data):
            raise ValueError(f"Invalid chunk size at {pos:X}")
        yield tag, pos + 16, pos + size, version, count
        if tag == b"END.":
            return
        pos += size
    raise ValueError("Missing END.")


def mip_sizes(w, h, levels, block):
    # Caller uses power-of-two allocation dimensions, including for cropped images.
    w, h = (1 << (d - 1).bit_length() for d in (w, h))
    total = pc = 0
    for level in range(levels):
        total += max(w, 4) * max(h, 4) * block // 16
        if not pc and w <= 4 and h <= 4:
            pc = level + 1
        w, h = max(1, w // 2), max(1, h // 2)
    return total, pc or levels


def scan(path):
    archive = Bec(path)
    stats = Counter()
    rows = []
    inline, pending = set(), []
    try:
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if data[:4] != b"PTTP":
                continue
            parts = list(chunks(data))
            version = parts[0][3]
            stats[f"version_{version}"] += 1
            if version != 3:
                continue
            spans = [(s, e) for t, s, e, _, _ in parts if t == b"PTDT"]
            names = [(s, e) for t, s, e, _, _ in parts if t == b"NMPT"]
            for tag, start, end, _, count in parts:
                if tag != b"PFHD":
                    continue
                if start + 32 * count > end:
                    raise ValueError(f"{key:08X} short PFHD")
                if not count:
                    stats["empty_pfhd"] += 1
                    continue
                atlas = count > 1 and struct.unpack_from("<I", data, start + 48)[0] == 0
                stats["atlas" if atlas else "ordinary"] += 1
                parent = None
                for i in range(count):
                    pos = start + 32 * i
                    fmt, mip, x, y, w, h, size, offset, name = struct.unpack_from("<6H3I", data, pos)
                    code = fmt >> 8
                    levels = (mip & 255) or 1
                    expected = pc = 0
                    issues = []
                    owner = -1
                    if code not in (0x41, 0x42, 0x43) or not w or not h:
                        kind = "zero" if not any(data[pos:pos+32]) else "unknown"
                    elif offset == 0xFFFFFFFF:
                        kind = f"sentinel_{code:02X}"
                    elif offset:
                        kind = f"payload_{code:02X}"
                        if atlas:
                            parent = (i, 1 << (w - 1).bit_length(), 1 << (h - 1).bit_length())
                        if w & (w - 1) or h & (h - 1):
                            stats["rounded"] += 1
                        expected, pc = mip_sizes(w, h, levels, 8 if code == 0x41 else 16)
                        if pc < levels:
                            stats["shorter_pc_chain"] += 1
                            stats["omitted_levels"] += levels - pc
                        if expected > size:
                            issues.append("short")
                        if size != ((expected + 31) & ~31):
                            stats["other_padding"] += 1
                        if not any(s <= pos + offset and pos + offset + max(size, expected) <= e
                                   for s, e in spans):
                            issues.append("range")
                    else:
                        kind = "alias"
                        if parent is None:
                            issues.append("no_parent")
                        else:
                            owner, pw, ph = parent
                            if x + w > pw or y + h > ph:
                                issues.append("bounds")
                                stats[f"overflow_{max(x + w - pw, y + h - ph)}"] += 1
                    if kind not in ("zero", "unknown") and not any(
                            s + name < e and data.find(b"\0", s + name, e) >= 0 for s, e in names):
                        issues.append("name")
                    if names and kind.startswith(("payload_", "sentinel_")) and "name" not in issues:
                        s, e = names[0]
                        label = data[s+name:data.index(b"\0", s+name, e)]
                        signature = (label, fmt, mip, w, h, size)
                        if offset == 0xFFFFFFFF:
                            pending.append((len(rows), signature))
                        else:
                            inline.add(signature)
                    stats[kind] += 1
                    stats.update(issues)
                    rows.append((f"{key:08X}", pos, i, kind, owner, x, y, w, h, levels,
                                 pc, expected, size, offset, "|".join(issues)))
    finally:
        archive.f.close()
    stats["same_name_and_layout"] = sum(sig in inline for _, sig in pending)
    labels = {sig[0] for sig in inline}
    stats["same_name"] = sum(sig[0] in labels for _, sig in pending)
    stats["distinct_unmatched_names"] = len({sig[0] for _, sig in pending if sig[0] not in labels})
    for idx, sig in pending:
        if sig not in inline:
            reason = "layout" if sig[0] in labels else "unmatched"
            rows[idx] = (*rows[idx][:-1], reason)
    return stats, rows

CALLS = {
    0x1D9EB0: [0x179573], 0x1EC600: [0x1797A8], 0x179220: [0x179842],
    0x1DB420: [0x1DB93C, 0x1DB980], 0x1DB890: [0x1EC275],
    0x1EC250: [0x1EC8EC, 0x1EC9C9], 0x1EC470: [0x1EC694, 0x1EC8FD],
    0x1EBF90: [0x1EC369], 0x215510: [0x1EC38B, 0x1EC74F],
    0x215280: [0x1EC3CA, 0x1EC79E, 0x215535], 0x2AE0A0: [0x1EC3DD, 0x1EC7BA],
    0x2E8A0D: [0x215563], 0x2E8980: [0x2E8A2E], 0x2E87E1: [0x2E89A8],
    0x2E8771: [0x2E880C], 0x2E87AF: [0x2E8855, 0x2E8860, 0x2E886D],
    0x2E87B9: [0x2E887F], 0x2F2119: [0x2CB709], 0x2F286A: [0x2CBFB7],
    0x2F2F81: [0x2CB908], 0x2F31DC: [0x2CC0F9],
}
OPERANDS = {
    0x1797A1: 0x100, 0x1D9EDF: 0x80, 0x1DB923: 10000, 0x1DB950: 32,
    0x1EC25D: 0x50545450, 0x1EC636: 0x41, 0x1EC689: 12, 0x1EC67E: 14,
    0x1EC66C: 15, 0x1EC779: 1, 0x1EC7B4: 0x80000000, 0x1EC833: 2,
    0x2152DC: 0x3FFFFFFF, 0x2152E2: 0x40000000, 0x215357: 0xC0000002,
    0x2153F3: 0xC0000001, 0x2E89BE: 0x40001,
}


def audit(x):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    from capstone.x86 import X86_OP_IMM

    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    calls = {site: dest for dest, sites in CALLS.items() for site in sites}
    for site, value in {**calls, **OPERANDS}.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
        if (not ins or (site in calls and ins.bytes[0] != 0xE8)
                or not ins.operands or ins.operands[-1].type != X86_OP_IMM
                or ins.operands[-1].imm & 0xFFFFFFFF != value):
            raise ValueError(f"Unexpected instruction at {site:08X}")
    for site in (0x1EC3F8, 0x1EC7CA):
        if x.read(site, 2) != b"\xf3\xa5" or x.read(site + 7, 2) != b"\xf3\xa4":
            raise ValueError(f"Unexpected copy at {site:08X}")
    for fmt, bits in ((12, 4), (14, 8), (15, 8)):
        for table in (0x308EB0, 0x2BA4F0):
            if x.read(table + fmt, 1)[0] & 0x3C != bits:
                raise ValueError(f"Unexpected format {fmt} at {table:08X}")
    print(f"{len(calls)} calls, {len(OPERANDS)} operands, two copy loops and two format tables checked")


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
        csvfile(args.out, "pttp_entries", "key pos index kind owner x y w h levels pc_levels "
                "expected stored offset issues", rows)
        print(len(rows), "entries", dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
