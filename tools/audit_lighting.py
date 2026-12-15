"""Check Gladius Xbox lighting, volume, vertex constant and fog paths."""
import argparse
from collections import Counter, defaultdict
import hashlib
from math import isfinite, tau
from pathlib import Path
import re
from struct import pack, unpack_from

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

import audit_materials
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe

WORLD_FILE = "Config/WorldMapTimeSettings.tok"

CALLS = {
    0xF5120: [0xF942E], 0x1AD0D0: [0xF5193], 0x43E70: [0xF529D], 0x43C80: [0xF5331],
    0xF57A0: [0xF7AFF, 0xF96F4], 0xF1A70: [0xF5BE1, 0xF5BEE],
    0x42460: [0xF1A7F, 0xF57F3, 0xF5827, 0xF598A, 0xF59DA],
    0x42AC0: [0xF1A8C, 0xF5800, 0xF5834, 0xF5997, 0xF59E7],
    0x19A4B0: [0x19F9BD], 0x19A160: [0x19FA27], 0x19B5B0: [0x19FD58],
    0x1ACE30: [0x19A2FF, 0x19A34D, 0x19A398, 0x196674, 0x1966B5, 0x19676F],
    0x1ACDB0: [0x19F8EA, 0x19669D], 0x193950: [0x1966E6, 0x19679A, 0x1967DB, 0x196803],
    0x188630: [0x196722, 0x19683C, 0x19A936], 0x1ED530: [0x19A592, 0x19A5E7, 0x19A63C],
    0x196590: [0x19A54B, 0x19A59A, 0x19A5EF, 0x19A644],
    0x1E66F0: [0x19B790], 0x1AE670: [0x19B7BF], 0x1FB600: [0x19B89F],
    0x1978B0: [0x19D00D], 0x199E40: [0x19D034], 0x199F10: [0x19D03B],
    0x1A5990: [0x19D04D], 0x196F80: [0x199E59], 0x1957D0: [0x196F99],
    0xF1F10: [0x199E9B], 0x195620: [0x199EF9], 0x1EDCE0: [0x199F67],
    0x1ED7C0: [0x1EDCFC], 0x1ECFB0: [0x11DB82, 0x19A985],
    0x1BD160: [0x1ED7E5], 0x1ED610: [0x1CEBEF], 0x1ED260: [0x1FC2B4, 0x21A94A],
    0x1E6DA0: [0x1968D4, 0x19691A, 0x19FFC2], 0x1ED200: [0x211136, 0x21A89D],
    0x20DA50: [0x21AC3A], 0x173417: [0x21ACCA, 0x21ADD4], 0x172DA7: [0x21ACF1, 0x21ADF9],
    0x173670: [0x1EF424], 0x173527: [0x1EF438, 0x1EF4CB, 0x1EF4FA, 0x1BD189],
    0x1EE100: [0x1EF43F], 0x1739FD: [0x1EF4BF], 0x173625: [0x1BDEAC, 0x1BDEF3],
    0x21AC50: [0x1EED6F], 0x21AD70: [0x1EEDC9], 0x20E360: [0x1EEEEC],
    0x2A71E0: [0x1EED9D, 0x1EEDE8, 0x1EEEDD], 0x2A72E0: [0x1EEDAF, 0x1EEDF3, 0x1EF508],
    0x20E650: [0x1EEB83], 0x20AA00: [0x1EEB8A], 0x20DAB0: [0x20E6D2],
    0x20B5C0: [0x20AA09, 0x20AA1A, 0x20AA2B, 0x20AA3C], 0x20B5E0: [0x20AA4A],
    0x20B520: [0x20E4FC], 0x20B550: [0x20C919, 0x20CA2D, 0x20CE19, 0x20CF47],
    0x20B300: [0x20D63D], 0x20B3F0: [0x20D667], 0x20D600: [0x20EE3F, 0x20EEDD],
    0x20D8C0: [0x20EE5F], 0x20BCA0: [0x20C979, 0x20CEA4], 0x20BD60: [0x20C95F, 0x20CE63],
    0x20BEB0: [0x20CE77, 0x20CEB8, 0x20CEDC], 0x20C900: [0x20D73C, 0x20DBA1],
    0x20C9F0: [0x20D7C2, 0x20D7FB, 0x20D84D, 0x20DC61], 0x20CD10: [0x20D7D5, 0x20D85E],
    0x20CE00: [0x20D768, 0x20DBAC], 0x20CF00: [0x20D882, 0x20DC80],
    0x20B880: [0x20DB60, 0x20DBE0, 0x20DCB8],
    0x225710: [0x209D5C], 0x225780: [0x209D74], 0x1BD9D0: [0x123CA9, 0x19A476],
    0x1BDA10: [0x1C114B], 0x1BDA90: [0x123CA1, 0x19A483], 0x1BCB20: [0x123C92, 0x19A48D],
    0x2A5610: [0x1BCB74, 0x225826], 0x2A7AE0: [0x2B62DA], 0x2B62D0: [0x2B71F4],
}
JUMPS = {0x1ECFB0: 0x1ED7C0, 0x1ED259: 0x21AB10, 0x1ED27C: 0x21AB10, 0x1ED428: 0x21AB10}
IMM = {
    0xF9427: 0x34D380, 0xF5187: 0x37E278, 0xF522A: 0x34CEA8, 0xF5277: 0x33FF1C,
    0x19B737: 0x355AEC, 0x19B7D7: 1, 0x19B84F: 44, 0x19B852: 8, 0x19B875: 4,
    0x196FA3: 44, 0x19675F: 68, 0x1ED57C: 2, 0x1ED810: 8, 0x1ED81E: 2,
    0x1EDC57: 1, 0x1EDADB: 0x12, 0x1EDC7A: 0x110, 0x1ED2F3: 2, 0x1ED392: 0x2A,
    0x1EDA7A: 2, 0x21AB69: 127, 0x21AC1D: 7, 0x21AC03: 64, 0x21AD06: 64,
    0x20AA43: 0x13, 0x20B5C3: 16, 0x20B5E6: 4, 0x20E886: 164, 0x20E8A0: 68,
    0x1EED24: 0xBB, 0x1EED8F: 96, 0x1EEDDA: 96, 0x1EEEC4: 96,
    0x1EF4FF: 48, 0x1EF503: 0xA8, 0x20BAB9: 76, 0x20BB32: 91, 0x20ECEC: 0x35C7EC,
    0x20E2F3: 0x35C2A8, 0x20E301: 0x35C260,
    0x22578B: 3, 0x1BDAD0: 0x2000, 0x2A5642: 0x402A8, 0x2B633C: 3, 0x2B636C: 0x2601,
    0x2B6398: 0x800, 0x2B63A5: 0x801, 0x2B63C2: 0x802A0, 0x2B63D2: 0x4029C,
    0x2B63DC: 0xC09C0, 0x2B6451: 0x402A4,
}
# Each directional descriptor adds a diffuse (bit 1) and direction (bit 4) pair.
for i, site in enumerate((0x20AA02, 0x20AA10, 0x20AA21, 0x20AA32)):
    IMM[site] = 1 | sum(0x12 << (7 * j) for j in range(1, i + 1))

OPS = {
    0x19F8FD: "movss dword ptr [0x37fafc], xmm0", 0x19A3A7: "mulss xmm0, dword ptr [0x37fafc]",
    0x19B868: "mov dword ptr [edi + edx + 0x24], ebp", 0x19B87A: "mov dword ptr [eax + 0x28], ebp",
    0x19B886: "lea ebp, [ebp + eax*4]", 0x19D37E: "mov dword ptr [ecx + 0x2c], eax",
    0x1ED7C5: "xor ebx, ebx", 0x1ED83C: "cmp dword ptr [ebx], 0",
    0x1ED375: "jbe 0x1ed406", 0x1ED389: "mov dword ptr [0x4e1128], esi",
    0x1B5752: "movss dword ptr [ebx + 0x380d30], xmm0",
    0x1B8D84: "movss dword ptr [eax*4 + 0x380d30], xmm0",
    0x21AD2B: "movss dword ptr [eax + esi], xmm0", 0x1EEEB0: "mov ecx, dword ptr [edi + 0x110]",
    0x20E8AF: "mov dword ptr [esi + 0x110], eax", 0x20E8B7: "mov dword ptr [esi + 0x114], ecx",
    0x20E9DC: "mov byte ptr [esi + 0x11d], al", 0x20E9F5: "mov byte ptr [esi + 0x11e], al",
    0x1BDAA9: "movss xmm1, dword ptr [0x341abc]", 0x1BDAEE: "mov dword ptr [0x2c5548], eax",
    0x1BDB19: "mov dword ptr [0x2c554c], eax", 0x2B6362: "fld dword ptr [0x2c44d0]",
    0x2B6392: "fmul dword ptr [0x366428]", 0x2B639F: "fmul dword ptr [0x366424]",
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    calls = {site: dest for dest, sites in CALLS.items() for site in sites}
    for site, value in {**calls, **JUMPS, **IMM}.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
        opcode = 0xE8 if site in calls else 0xE9 if site in JUMPS else None
        check(ins and (opcode is None or ins.bytes[0] == opcode) and ins.operands
              and ins.operands[-1].type == X86_OP_IMM and ins.operands[-1].imm == value,
              f"instruction {site:08X}")
    for site, expected in OPS.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1))
        check(f"{ins.mnemonic} {ins.op_str}" == expected, f"operation {site:08X}")
    for addr, value in [(0x37FC98, tau), (0x33BE40, 256), (0x34AF08, 1/255),
                        (0x341ABC, 300), (0x2C44D0, 8192), (0x33B40C, 0.5)]:
        check(x.read(addr, 4) == pack("<f", value), f"constant {addr:08X}")
    check(x.read(0x3405A0, 8) == pack("<d", 0.5), "sample height")
    path = ("$d/" + WORLD_FILE).replace("/", "\\").encode() + b"\0"
    check(x.read(0x34D380, len(path)) == path, "world settings path")
    tokens = {
        0x37E278: ("TIME", 12), 0x37E280: ("CLOUD", 13), 0x37E2A0: ("FOGCOLOR", 17),
        0x37FB10: ("LIGHTS", 13), 0x37FB18: ("FOG", 14), 0x37FB48: ("AMBIENT", 21),
        0x37FB50: ("PARALLEL", 22), 0x37FB58: ("VOLUMETRIC", 23), 0x37FB70: ("STARTSTOP", 19),
        0x37FB80: ("COLOR", 26), 0x37FB88: ("BACKCOL", 20), 0x37FBB0: ("SCALE", 32),
        0x37FBB8: ("LIGHTINGVOLUMES", 33),
    }
    for addr, (tag, expected) in tokens.items():
        ptr, token = unpack_from("<II", x.read(addr, 8))
        check(token == expected and x.read(ptr, len(tag)+2) == tag.encode() + b":\0", tag)
    tables = {0x355A34: 0x19A2B0, 0x355A50: 0x19A410, 0x355A74: 0x196600,
              0x355A90: 0x19A890, 0x355874: 0x19B6B0, 0x35587C: 0x19D370}
    for addr, value in tables.items():
        check(x.read(addr, 4) == pack("<I", value), f"virtual slot {addr:08X}")
    for token, target in [(13, 0x19F996), (14, 0x19FA03), (32, 0x19F8DF), (33, 0x19FD30)]:
        index = x.read(0x1A0070 + token - 5, 1)[0]
        check(x.read(0x1A0028 + 4*index, 4) == pack("<I", target), f"scene token {token}")
    check(x.read(0x2258D8, 16) == pack("<I", 0x2257A1)*4, "fog mode switch")
    print(len(calls), "calls,", len(JUMPS), "jumps,", len(IMM), "immediates,",
          len(OPS), "operations, constants and tables checked")


def read_lgm(data):
    """Follow 0019B84C. Serialized pointer words are replaced, never followed."""
    check(len(data) >= 8, "short LGM header")
    version, count = unpack_from("<II", data)
    cursor = 8 + 44*count
    check(version == 1 and cursor <= len(data), "LGM version or record span")
    rows = []
    for i in range(count):
        *fields, planes = unpack_from("<8fI", data, 8 + 44*i)
        weights = cursor + 16*planes
        end = weights + 4*planes
        check(end <= len(data) and all(map(isfinite, fields)), f"LGM volume {i}")
        x, y, z = fields[4:7]
        outside = zero = 0
        residual = 0.0
        for j in range(planes):
            a, b, c, d = unpack_from("<4f", data, cursor + 16*j)
            w, = unpack_from("<f", data, weights + 4*j)
            signed = a*x + b*y + c*z - d
            check(isfinite(signed) and isfinite(w), f"LGM volume {i} plane {j}")
            outside += signed*w < 0
            zero += w == 0
            residual = max(residual, abs(signed - w))
        rows.append((i, planes, outside, zero, residual))
        cursor = end
    check(cursor == len(data), "unexpected LGM tail")
    return rows


def scene_rows(archive):
    stats, scenes, volumes = Counter(), [], []
    ranges, switches, seen = Counter(), Counter(), set()
    candidates = set()
    for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
        data = archive.get(key)
        # Cross-check references against version-1 layouts by content, independent of paths.
        if len(data) >= 8 and data[:4] == pack("<I", 1):
            count, = unpack_from("<I", data, 4)
            header = 8 + count*44
            if count and header <= len(data):
                planes = sum(unpack_from("<I", data, 40 + 44*i)[0] for i in range(count))
                if header + 20*planes == len(data):
                    candidates.add(key)
        if b"\0" in data[:100] or b"FOG:" not in data.upper() or b"LIGHTS:" not in data.upper():
            continue
        fields = defaultdict(list)
        for line in data.splitlines():
            tag, sep, value = line.partition(b"//")[0].partition(b":")
            if sep:
                fields[tag.strip().upper()].append(value.strip())
        if not fields[b"FOG"] or not fields[b"LIGHTS"]:
            continue
        if key == path_hash("data/" + WORLD_FILE):
            times = list(zip(fields[b"TIME"], fields[b"CLOUD"]))
            check(len(times) == len(set(times)) == len(fields[b"FOG"]), "world settings rows")
            print(f"{key:08X} world settings,", len(times), "time and cloud pairs,",
                  len(fields[b"FOGCOLOR"]), "FOGCOLOR and", len(fields[b"COLOR"]), "COLOR fields")
            continue
        if len(fields[b"FOG"]) > 1:
            print(f"{key:08X} separate multi-block entry, {len(fields[b'FOG'])} fog blocks")
            continue
        name = f"{key:08X}"
        check(fields[b"VERSION"] == [b"14"] and len(fields[b"LIGHTS"]) == 1, name)
        header = data.splitlines()[0].lower().replace(b"\\", b"/")
        match = re.search(rb"data/.*?\.scn", header)
        check(match, f"{name} scene path")
        path = match.group().decode("ascii")
        same = path_hash(path) == key
        stats["header_hash_matches"] += same
        scale = float(fields[b"SCALE"][0])
        start, end = (int(v)*scale for v in fields[b"STARTSTOP"][0].split(b","))
        check(all(map(isfinite, (start, end, scale))), name)
        ranges[start, end] += 1
        stats["fallback"] += end <= start
        stats["scale_one"] += scale == 1
        effective = (1, 300) if end <= start else (start, end)
        ambient = tuple(map(int, fields[b"AMBIENT"][0].split(b",")))
        check(len(ambient) == 3 and len(fields[b"AMBIENT"]) == 1, name)
        black = 0
        for row in fields[b"PARALLEL"]:
            yaw, pitch, r, g, b = row.split(b",")
            check(isfinite(float(yaw)) and isfinite(float(pitch)), name)
            black += not any(map(int, (r, g, b)))
        count = len(fields[b"PARALLEL"])
        stats[f"parallel_{count}"] += 1
        stats["all_parallel_black"] += count > 0 and black == count
        stats["zero_color_fallback"] += not any(ambient) and black == count
        flags = "".join(str(int(int(v) != 0)) for v in fields[b"VOLUMETRIC"])
        switches[flags] += 1
        candidate, status = "", "none"
        if fields[b"LIGHTINGVOLUMES"]:
            check(len(fields[b"LIGHTINGVOLUMES"]) == 1, name)
            stem = fields[b"LIGHTINGVOLUMES"][0].decode("ascii")
            lgm = path_hash(path.rsplit("/", 1)[0] + "/" + stem + ".lgm")
            candidate = f"{lgm:08X}"
            status = "present" if lgm in archive.ents else "unresolved"
            stats[status] += 1
            if status == "present" and lgm not in seen:
                seen.add(lgm)
                for row in read_lgm(archive.get(lgm)):
                    volumes.append((candidate, *row))
        scenes.append((name, int(same), scale, start, end, *effective, count, black,
                       flags, candidate, status))
    check(scenes, "no supported scene entries")
    print(len(candidates), "LGM layout candidates,", len(candidates - seen), "unreferenced")
    print(len(scenes), "scenes,", len(ranges), "ranges,", dict(switches), dict(stats))
    print(len(seen), "LGM files,", len(volumes), "volumes,", sum(r[2] for r in volumes),
          "planes,", sum(r[3] for r in volumes), "center rejects,", sum(r[4] for r in volumes),
          "zero weights, max residual", max((r[5] for r in volumes), default=0))
    return scenes, volumes


def shader_rows(path):
    _, material = audit_materials.scan(path)
    counts, rows = Counter(), []
    for _, _, _, uses, _, geom, vertex, *_ in material["programs"]:
        flags, joints, matrices, capacity = bytes.fromhex(geom)
        check(flags & 1 and 3*joints + 4*matrices + capacity <= 164, "generation budget")
        counts[vertex, 68 - 4*matrices - capacity, capacity] += uses
    totals = Counter()
    for (vertex, base, capacity), uses in sorted(counts.items()):
        k = int(vertex, 16)
        color0, color1 = (k >> 4) & 7, (k >> 7) & 7
        tex = [(k >> shift) & 31 for shift in (10, 15, 20, 25)]
        fog = (k & 15) != 1
        totals["uses"] += uses
        totals["fog_source"] += uses * fog
        totals["selector_E"] += uses * (14 in tex)
        totals[f"color_{color0}_{color1}"] += uses
        rows.append((vertex, uses, base, capacity, color0, color1, int(fog), *tex))
    print(len(rows), "key and light budget combinations,", dict(totals))
    return rows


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
        archive = Bec(args.bec)
        try:
            scenes, volumes = scene_rows(archive)
        finally:
            archive.f.close()
        keys = shader_rows(args.bec)
        args.out.mkdir(parents=True, exist_ok=True)
        csvfile(args.out, "scene_lighting", "key header_match scale start end effective_start "
                "effective_end directional black_directional volume_flags lgm status", scenes)
        csvfile(args.out, "light_volumes", "lgm index planes center_rejects zero_weights max_residual", volumes)
        csvfile(args.out, "light_programs", "key uses base capacity color0 color1 fog_source t0 t1 t2 t3", keys)


if __name__ == "__main__":
    main()
