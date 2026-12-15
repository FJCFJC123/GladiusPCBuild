"""Check retail Gladius skeletal pose and palette paths and optional local XRND data."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
from struct import unpack_from, pack

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

CALLS = {
    0x15890: [0x161B8], 0x53E60: [0x54171, 0x5419D, 0x541BE],
    0x13E10: [0x54056], 0x1A8650: [0x53F0D], 0x1E6B50: [0x53F8B],
    0x1A6F60: [0x1E4540], 0x1A17D0: [0x1E468E, 0x1A2317],
    0x176BE0: [0x1A232F, 0x1A234D], 0x176C40: [0x1A6FA1],
    0x187A40: [0x1A70DB, 0x1A4E00], 0x173527: [0x1A7135, 0x1A4E82, 0x1A43A8],
    0x1A81D0: [0x1A8306], 0x1A68A0: [0x1A8223], 0x1A6E30: [0x1A8344],
    0x1A6D10: [0x1A6E62], 0x1A4ED0: [0x1A6D9A], 0x1A5150: [0x1A6DAC],
    0x1A5380: [0x1A6DBE], 0x1A1D10: [0x1A6DD7], 0x1A6AB0: [0x1A6DF0],
    0x1A5680: [0x1A6E05], 0x1A5750: [0x1A6E1A],
    0x1A16B0: [0x1A526D, 0x1A52FD, 0x1A530D],
    0x1A0CB0: [0x1A50F9, 0x1A5327, 0x1A467B, 0x1A475B, 0x1A483B, 0x1A4C38],
    0x1A4510: [0x1A8352], 0x1A4D20: [0x1A83A6, 0x1A8412], 0x1CCEB0: [0x1A4E97],
    0x1EF3E0: [0x1FC320, 0x1FC3AC, 0x21A98F, 0x21A9E4],
    0x2A7670: [0x1EF5F2], 0x2AC310: [0x1EF648], 0x2AC320: [0x1EF650],
    0x1EF330: [0x1EF711], 0x20C010: [0x20EBAE], 0x20B6C0: [0x20C388, 0x20C398, 0x20C3A8],
}
IMM = {
    0x161A6: 0x33B6EC, 0x161B2: 0x8C,
    0x1A16BD: 22, 0x1A16C8: 10, 0x1A16CB: 20, 0x1A7087: 192, 0x1A4EA7: 192,
    0x1A4D8F: 4, 0x1A4E05: 2, 0x1A4E5A: 8, 0x1A4DFA: 0x49FF00, 0x1A4E31: 0x4A0F00,
    0x1FC2DD: 0x4F89F0, 0x1EF548: 1, 0x1EF563: 64, 0x1EF631: 15, 0x1EF634: 128,
    0x1EF67B: 0x41EA4, 0x1EF684: 0x300B80, 0x1EF68B: 6, 0x1EF692: 60, 0x1EF6AC: 3,
    0x20C38D: 0x35, 0x20C38F: 6, 0x20C391: 1, 0x20C393: 8, 0x20C39D: 0x34,
    0x20C39F: 3, 0x20C3A1: 0, 0x20C3A3: 9, 0x20C3BA: -96, 0x20C3C9: -95, 0x20C3D8: -94,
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
    check(x.read(0x355D00, 4) == pack("<f", 1/511), "rotation scale")
    check(x.read(0x37F920, 64) == pack("<16f", *(int(i % 5 == 0) for i in range(16))), "identity")
    print(len(calls), "calls,", len(IMM), "operands, quaternion scale and identity matrix checked")


def inspect(h, z, chunks, stats):
    count, sk = chunks.get(b"SKEL", (0, b""))
    check(bool(count) == bool(z[0x2C][24] & 1) == (0x44 in z), "skin flags")
    if not count:
        stats["unskinned"] += 1
        return
    names = chunks[b"NAME"][1].split(b"\0")
    for i in range(count):
        tag, joint, duplicate, parent = unpack_from("<4B", sk, i*32 + 28)
        check(joint == duplicate == i and (parent < i or parent == i == 0), "joint order")
        check(i < len(names) and names[i], "joint name")
        stats[f"tag_{tag}"] += 1
    stats["max_joints"] = max(stats["max_joints"], count)
    stats["joints"] += count
    stats["skinned"] += 1
    for name in (b"mpCamera", b"mpHelmet", b"mpShield"):
        stats[name.decode()] += name in names[:count]
    a, n, _, link, stride = unpack_from("<5I", z[0x3C])
    b, n2, _, tail, stride2 = unpack_from("<5I", z[0x3C], link)
    check(h[7] == 2 and link == 20 and tail == 0xFFFFFFFF, "stream chain")
    check(n == n2 and stride in (28, 32) and stride2 == 6, "stream layout")
    v = z[0x6C]
    base = unpack_from("<I", z[0x40], a+4)[0]
    refs = unpack_from("<I", z[0x40], b+4)[0]
    check(base == 0 and refs == n*stride and refs+n*6 <= len(v), "stream range")
    stats[f"stride_{stride}"] += 1
    stats["vertices"] += n
    # Pair the per-submesh palette with the original pre-relocation vertex selector.
    selectors = {}
    for at in (28, 40):
        items, meshes, mats = unpack_from("<3I", z[0x2C], at)
        for i in range(items):
            sub = unpack_from("<I", z[0x30], meshes + i*4)[0]
            mat = unpack_from("<I", z[0x48], mats + i*4)[0]
            passes, prog = unpack_from("<II", z[0x4C], mat+4)
            check(passes == 1 and sub % 56 == 0, "material pair")
            pos = unpack_from("<I", z[0x50], prog+20)[0]
            commands = z[0x64]
            while pos < len(commands) and commands[pos]:
                length = commands[pos+1]
                check(length >= 4 and pos+length <= len(commands), "command span")
                if commands[pos] == 9:
                    check(length == 12 and sub not in selectors, "shader command")
                    selectors[sub] = commands[pos+4] & 15
                pos += length
    resolved = [None]*n
    for j in range(h[6]):
        vb, ib = unpack_from("<II", z[0x34], j*56+4)
        po, mask = unpack_from("<II", z[0x34], j*56+44)
        pal = z[0x44]
        size = pal[po]
        ids = pal[po+1:po+1+size]
        check(vb == 0 and size and len(ids) == size and max(ids) < count, "palette")
        _, off, _, length, _ = unpack_from("<5I", z[0x38], ib)
        vertices = set(unpack_from(f"<{length}H", z[0x68], off))
        stats["palettes"] += 1
        stats["large_reservation"] += 15*size >= 128
        stats["max_palette"] = max(stats["max_palette"], size)
        stats["min_palette"] = min(stats.get("min_palette", size), size)
        selector = selectors[j*56]
        max_lane = 0
        for i in vertices:
            check(i < n, "vertex index")
            w = v[i*stride+stride-4:i*stride+stride-1]
            check(sum(w) == 255, f"weight sum {i}")
            max_lane = max(max_lane, 3 if w[2] else 2 if w[1] else 1)
            joints = []
            for weight, ref in zip(w, unpack_from("<3h", v, refs+i*6)):
                if not weight:
                    check(ref == -1, f"inactive reference {ref}")
                else:
                    check(0 <= ref < size*3 and ref % 3 == 0, f"palette reference {ref}")
                    joints.append(ids[ref//3])
            if resolved[i] is None:
                stats[f"influences_{len(joints)}"] += 1
                resolved[i] = tuple(joints)
            else:
                stats["revisited"] += 1
                check(resolved[i] == tuple(joints), f"conflicting joints at {i}")
        stats[f"lanes_{selector}_{max_lane}"] += 1
        stats[f"selector_{selector}"] += 1
        yield j, count, stride, size, len(vertices), f"{mask:08X}", 15*size, selector, max_lane
    check(None not in resolved, "unreferenced vertex")


def scan(path):
    archive = Bec(path)
    stats, rows = Counter(revisited=0), []
    try:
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
    check(stats["skinned"], "no skinned models")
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
        csvfile(args.out, "skin_palettes", "key chunk submesh joints stride slots vertices mask words selector max_lane", rows)
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
