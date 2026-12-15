"""Verify retail XRND material transfers and inspect pre-relocation program assignments."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
from struct import unpack_from

from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

CALLS = {
    0x219C40: [0x1E45D9], 0x219910: [0x219E18], 0x2193A0: [0x2199D9],
    0x21A140: [0x1E461A], 0x218E40: [0x1E462B], 0x218FD0: [0x1E464E],
    0x1E42D0: [0x1E465A], 0x1E4430: [0x1E4661], 0x218D50: [0x1E444C],
    0x20B0C0: [0x219657], 0x17A110: [0x20B0E6], 0x1DB420: [0x20B147, 0x1E435C],
    0x18A160: [0x17A163], 0x189DF0: [0x17A16A], 0x189F90: [0x17A17C],
    0x18A050: [0x1DB4AA, 0x1DB52A], 0x189230: [0x1DB811],
    0x219700: [0x219AF7, 0x219B8E], 0x20EF40: [0x21983A], 0x20E810: [0x20EF62],
    0x20B9D0: [0x20E8CF], 0x20DE20: [0x20EC15, 0x20EC27, 0x20EC39, 0x20EC4B],
    0x20DCE0: [0x20EC5D, 0x20EC6F], 0x20B880: [0x20EDE5, 0x20EEB5, 0x20EF00],
    0x2F0DE3: [0x20B8CC], 0x20A9E0: [0x1EEF6C], 0x2A8770: [0x1EF0BB, 0x1EF0F8],
    0x1EEC90: [0x1EEF54], 0x20E360: [0x1EEEEC], 0x20F140: [0x1EEF00],
    0x1EEF10: [0x1EF395, 0x1EF749, 0x2111E9], 0x1EF330: [0x2111FD], 0x2AD9D0: [0x211215],
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(x):
    for target, sites in CALLS.items():
        for site in sites:
            op, delta = unpack_from("<Bi", x.read(site, 5))
            check(op == 0xE8 and site + 5 + delta == target, f"call {site:08X}")
    for addr, value in [(0x1E45BB, 0x4CF130), (0x1E45C4, 0x4CF12C), (0x20A9EC, 0x4CF130),
                        (0x219849, 0x5247B0), (0x219836, 0x5239F0)]:
        check(x.u32(addr) == value, f"address operand {addr:08X}")
    check(x.read(0x353EB0, 5) == b".TGA\0" and x.read(0x34E4BC, 5) == b"_var\0", "name rules")
    print(sum(map(len, CALLS.values())), "calls, five address operands and two name literals checked")


def normalized(raw):
    # Candidate comparison for archive names. Runtime lookup uses the current wrapper table.
    name = raw.replace(b"/", b"\\").split(b"\\")[-1].upper().replace(b".TGA", b"").lower()
    while b"_var" in name:
        start = name.index(b"_var")
        name = name[:start] + name[start + 6:]
    return name


def inspect(h, z, names, stats):
    check(h[5] == 1 and len(z[0x2C]) >= 100, "expected single geometry")
    geom, commands = z[0x2C], z[0x64]
    stats["models"] += 1
    stats["generated_path"] += geom[96] & 1
    refs, used = Counter(), set()

    def word(slot, pos):
        return unpack_from("<I", z[slot], pos)[0]

    for group, pos in (("A", 28), ("B", 40)):
        count, meshes, materials = unpack_from("<3I", geom, pos)
        stats[group] += count
        for i in range(count):
            sub = word(0x30, meshes + 4*i)
            check(sub % 56 == 0 and sub // 56 < h[6] and sub not in used, "submesh")
            used.add(sub)
            mat = word(0x48, materials + 4*i)
            passes = word(0x4C, mat + 4)
            check(passes == 1, "expected one pass")
            program = word(0x4C, mat + 8)
            check(program + 44 <= len(z[0x50]), "program span")
            refs[program] += 1
            yield "pairs", (group, i, sub, mat, program)
    check(len(used) == h[6], "submesh coverage")
    for program, uses in sorted(refs.items()):
        start = pos = word(0x50, program + 20)
        ops, shaders = [], []
        while True:
            check(pos < len(commands), "command terminator")
            op = commands[pos]
            if not op:
                break
            _, length, flags, _ = unpack_from("<4B", commands, pos)
            check(4 <= length <= len(commands) - pos, "command size")
            ops.append(op)
            if op in (1, 9):
                check(length == 12, "binding length")
                a, b = unpack_from("<II", commands, pos + 4)
                if op == 9:
                    shaders.append((flags, a, b))
                else:
                    check(flags == 0 and b % 64 == 0 and b // 64 < h[9], "texture reference")
                    off = word(0x70, b + 16)
                    end = z[0x78].find(b"\0", off)
                    check(end >= off, "texture name")
                    raw = z[0x78][off:end]
                    hits = [i for i, n in enumerate(names) if normalized(raw) == n]
                    status = ("unique" if len(hits) == 1 else "multiple" if hits else
                              "placeholder" if raw == b"NO_TEXTURE" else "unmatched")
                    slot = word(0x70, b + 12)
                    if status == "placeholder" and slot == 0 and a == 0:
                        stats["placeholder_stage_and_slot_zero"] += 1
                    stats[status] += 1
                    stats[f"stage_{a}"] += 1
                    yield "bindings", (program, pos, a, b, slot, status, "|".join(map(str, hits)))
            pos += length
        check(len(shaders) == 1, "expected one shader assignment")
        flags, vs, ps = shaders[0]
        stats[f"flags_{flags}"] += 1
        stats[f"pixel_{ps}"] += 1
        stats["draw_opcode"] += 8 in ops
        stats["no_draw_refs"] += uses if 8 not in ops else 0
        stats["programs"] += 1
        yield "programs", (program, uses, start, geom[96:100].hex(), f"{vs:08X}", ps,
                           flags, "-".join(f"{op:02X}" for op in ops))


def scan(path):
    archive = Bec(path)
    stats = Counter()
    rows = {"programs": [], "pairs": [], "bindings": []}
    try:
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if not data.startswith(b"VERS") or b"XRND" not in data:
                continue
            parts = list(read_chunks(data))
            names = []
            for tag, _, count, payload in parts:
                if tag == b"TXTR":
                    check(count * 152 <= len(payload), f"short TXTR {key:08X}")
                    for i in range(count):
                        names.append(normalized(payload[i*152:i*152+128].split(b"\0")[0]))
            for idx, (tag, version, _, payload) in enumerate(parts):
                if tag == b"XRND":
                    _, h, z = parse_xrnd(payload, version)
                    for kind, record in inspect(h, z, names, stats):
                        rows[kind].append((f"{key:08X}", idx, *record))
    finally:
        archive.f.close()
    check(stats["models"], "no XRND models")
    stats["vertex_keys"] = len({r[6] for r in rows["programs"]})
    stats["key_geometry_pairs"] = len({r[5:7] for r in rows["programs"]})
    return stats, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    verify(Xbe(args.xbe))
    if args.bec:
        stats, rows = scan(args.bec)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, fields in [("pairs", "group index submesh material program"),
                             ("bindings", "program command stage texture raw_slot status candidates"),
                             ("programs", "program uses start geometry vertex pixel flags ops")]:
            csvfile(args.out, "material_" + name, "key chunk " + fields, rows[name])
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
