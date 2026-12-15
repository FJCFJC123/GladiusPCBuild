"""Check retail Gladius equipment, culling and LOD paths and optional local XRND data."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
from struct import unpack_from, pack

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

CALLS = {
    0x53A20: [0x4F855], 0x53A50: [0x4F869], 0x537F0: [0x53A31],
    0x53770: [0x53853, 0x53FE1], 0x15890: [0x53A7A, 0x53AC4, 0x53DFC],
    0x54330: [0x1CAA3, 0xD4CC8, 0x10C133, 0x10C3FA, 0x123D0C],
    0x541D0: [0x54342], 0x173527: [0x5420B, 0x53E13, 0x53E32],
    0x156F0: [0x54228], 0x1BC920: [0x54234, 0x1A5A22],
    0x1BC7B0: [0x5423D, 0x1A5A2C], 0x1E6E90: [0x54248],
    0x13E60: [0x5429E], 0x53520: [0x542C3], 0x1A5990: [0x5431F, 0x1CA7F],
    0x1A5820: [0x1A59CB], 0x1A4240: [0x1A59F1, 0x1A8328], 0x1A40D0: [0x1A4252],
    0x1E6990: [0x1E6D88, 0x1FC4C0], 0x1E6CB0: [0x1E6E9A, 0x1E6EDA],
    0x1FBF10: [0x1A5A5F, 0x1E6EBD], 0x1E4B40: [0x1A59AD, 0x537DA],
    0x1E47C0: [0x1E4B4D], 0x1E44E0: [0x1E48C7], 0x1DAA50: [0x1E457F],
    0x1DA8A0: [0x1DAB1A, 0x1A2021, 0x1A2064, 0x1A215E, 0x1A21A5,
               0x50C84, 0x50C9C, 0x50CB9, 0x50CD9, 0x50CF1, 0x50D09],
    0x1A2110: [0x1A6BFB], 0x1A1F80: [0x1A6C2F], 0x1E8390: [0x6DD33],
    0x1E81A0: [0x1E84D5], 0x1E8250: [0x1E84F7], 0x1E8370: [0x1E46B5],
    0x1E8330: [0x1E8382], 0x1E4170: [0x1FC151], 0x1EF3E0: [0x1FC320, 0x1FC3AC],
}
IMM = {
    0x541EE: 4, 0x54210: 3, 0x54204: 6, 0x54291: 6, 0x1A599C: 0x10,
    0x1A59D0: 0x40, 0x1A59F6: 1, 0x1DAB0F: 9, 0x1DABED: 9,
    0x1E849C: 9, 0x1E84A1: 9, 0x1E837D: 0x4CF4B4,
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
        check(ins and (site not in calls or ins.bytes[0] == (0xE9 if site == 0x1E4B4D else 0xE8)) and ins.operands
              and ins.operands[-1].type == X86_OP_IMM and ins.operands[-1].imm == value,
              f"instruction {site:08X}")
    for addr, value in [(0x342730, 0.9), (0x33FBCC, 1.1), (0x358AAC, 1e38)]:
        check(x.read(addr, 4) == pack("<f", value), f"LOD constant {addr:08X}")
    check(x.read(0x358848, 8) == b"set_LOD\0", "LOD prefix")
    print(len(calls)-1, "calls, one tail jump,", len(IMM), "operands, LOD constants and prefix checked")


def inspect(h, z, chunks, stats):
    names = [a for a in chunks.get(b"SELS", (0, b""))[1].split(b"\0") if a]
    n, data = chunks.get(b"STYP", (0, b""))
    vis, exact, lod = [], [], {}
    for i in range(n):
        kind, j = unpack_from("<HH", data, i*4)
        stats[f"type_{kind}"] += 1
        if not kind & 1:
            continue
        name = b"NoName" if j == 0xFFFF else names[j]
        if name.startswith(b"set_LOD"):
            level = int(name[7:])
            check(0 <= level <= 8 and level not in lod, "LOD suffix")
            lod[level] = 1 << len(vis)
        vis.append(name)
        if kind == 1:
            exact.append(name)
    check(len(vis) <= 32 and set(lod) == set(range(len(lod))), "visibility layout")
    diff = sum(1 << i for i, name in enumerate(vis) if i >= len(exact) or exact[i] != name)
    stats["different_tables"] += bool(diff)
    stats["models"] += 1
    stats[f"{'skin' if b'SKEL' in chunks else 'rigid'}_levels_{len(lod)}"] += 1
    union = sum(lod.values())
    excludes = [union ^ lod[i] for i in range(len(lod))] or [0]
    for off in range(0, h[6]*56, 56):
        mask = unpack_from("<I", z[52], off+48)[0]
        check(mask >> len(vis) == 0, "undefined bit")
        count = (mask & union).bit_count()
        stats["submeshes"] += 1
        stats["different_names"] += bool(mask & diff)
        stats[f"{'lod' if lod else 'plain'}_{count}_other_{int(bool(mask & ~union))}"] += 1
        eligible = "|".join(str(i) for i, ex in enumerate(excludes) if not ex & mask)
        yield off, f"{mask:08X}", f"{union:08X}", eligible, f"{mask & diff:08X}"


def thresholds(archive):
    sets = {}
    for line in archive.get(path_hash("data/config/lodsets.txt")).splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == b"LODSET:":
            name, count = parts[1].decode(), int(parts[2])
            values = []
        elif parts[0] == b"LOD:":
            values.append(float(parts[1]))
        elif parts[0] == b"END:":
            check(0 < count == len(values) <= 9 and sorted(set(values)) == values, "thresholds")
            sets[name] = values
    check("default" in sets, "missing default set")
    print(sets)


def scan(path):
    archive = Bec(path)
    stats, rows = Counter(), []
    try:
        thresholds(archive)
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if not data.startswith(b"VERS") or b"XRND" not in data:
                continue
            parts = list(read_chunks(data))
            chunks = {t: (n, p) for t, _, n, p in parts}
            for idx, (tag, ver, _, payload) in enumerate(parts):
                if tag == b"XRND":
                    _, h, z = parse_xrnd(payload, ver)
                    try:
                        for row in inspect(h, z, chunks, stats):
                            rows.append((f"{key:08X}", idx, *row))
                    except ValueError as exc:
                        raise ValueError(f"{key:08X} chunk {idx}: {exc}") from exc
    finally:
        archive.f.close()
    check(stats["models"], "no models")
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
        csvfile(args.out, "visibility_masks",
                "key chunk submesh mask lod_union eligible exact_filter_difference", rows)
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
