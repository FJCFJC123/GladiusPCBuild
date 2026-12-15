"""Verify retail shadow, reflection and render target paths. Survey a local Xbox BEC."""
import argparse
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path
from struct import pack, unpack_from

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

import audit_materials
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

TARGETS = {0x1CCA8A, 0x1CD481, 0x1CD5A1, 0x1CD60E, 0x1CD897, 0x1CD97F,
           0x209662, 0x209691, 0x2096AF}
CALLS = {
    0x1E59C0: [0x6DD29], 0x1E5870: [0x1E5A34], 0x1E5390: [0x1E58F8],
    0x1E51E0: [0x1E5970], 0x1E5350: [0x1E54D7], 0x1E5430: [0x1E55C5, 0x19D638],
    0x1E55C0: [0x50D1E], 0x1E3FA0: [0x6DF87], 0x1E3C90: [0x1E4004],
    0x1E3F90: [0x6E51A], 0x1E3260: [0x1E3BC3, 0x1E3C36], 0x1E3BC0: [0x1E3DFB],
    0x1E31B0: [0x1E3298, 0x1E32A6], 0x1E2DE0: [0x1E3D8A, 0x1E3D99],
    0x1E2CC0: [0x1E2E15], 0x274545: [0x1E2DFF, 0x1E3B47, 0x1E5367],
    0x1E3BB0: [0x50D30, 0x19D666], 0x1E3B30: [0x1E3BBA],
    0x17A440: [0x50D89, 0x19B33A], 0x19D600: [0x19E2FE, 0x19E8BB],
    0x1E2B70: [0x4F9B3, 0x19D676], 0x1E32E0: [0x4F9CD, 0x19D690],
    0x1E2F50: [0x4F9F2, 0x19D6B6], 0x15890: [0x1E2FF6, 0x1E3022],
    0x1E3320: [0x4FAB3, 0x51CC9, 0x19D6C8, 0x19E558, 0x19E592],
    0x1E2B90: [0x4FAC0, 0x51CCF, 0x19D6CE, 0x19E55E, 0x19E598],
    0x514D0: [0x1CA2B, 0x73B61, 0x94937, 0xD4CFC, 0x10C0F9, 0x10C3C4, 0x123CF6],
    0x1961A0: [0x19AC32], 0x1D5B90: [0x196245], 0x1E3A00: [0x51639, 0x196260],
    0x173527: [0x5150F, 0x1E33DF, 0x1E33FF], 0x273944: [0x515DF, 0x515F9],
    0x6FF00: [0x5163E], 0x1BD730: [0x6FF00], 0x1BD220: [0x196265],
    0x1BD470: [0x196220, 0x19626A], 0x1BD630: [0x1E3A60], 0x1BD970: [0x1E3A6C],
    0x1BD1E0: [0x1E3A71], 0x1BD260: [0x1E3A77, 0x6FF07, 0x178E1F],
    0x1BD770: [0x1E3A7F], 0x1BD6D0: [0x1E3A84], 0x1BD670: [0x1E3A89],
    0x178DF0: [0x1E3A97], 0x1EC1C0: [0x178E0C], 0x1BD3F0: [0x178EBF],
    0x1BD590: [0x178EDF], 0x1C2340: [0x1E3AD5, 0x1CD787, 0x1CDB6B],
    0x1C21C0: [0x1C2358], 0x20F140: [0x1C21EC], 0x1E3380: [0x1E3AF6],
    0x65FA0: [0x1E370B, 0x1E3786, 0x1E380A, 0x1E38BC, 0x1E391D, 0x1E3989, 0x1E39F2],
    0x1C24E0: [0x1E3B03, 0x1CD884, 0x1CDC68],
    0x20F600: [0x1EEB94], 0x2F0DE3: [0x20F0AE], 0x20EF90: [0x20F103],
    0x20F370: [0x20F6AA], 0x20F3C0: [0x20F6AF], 0x20F1B0: [0x20F6B4],
    0x20F2A0: [0x20F6B9], 0x20F200: [0x20F6BE], 0x20F410: [0x20F6C3],
    0x20F480: [0x20F6C8], 0x20F4F0: [0x20F6CD],
    0x2A8450: [0x1EE23A, 0x1EF2AB, 0x2259E9, 0x225B53, 0x225C6D, 0x225D7D,
               0x225E85, 0x225FEA, 0x226236, 0x24317A],
    0x2C8742: [0x1EF2BB], 0x2A72E0: [0x1EF2CD], 0x2A9AD0: [0x1CD49C],
    0x2A9340: TARGETS, 0x2A9E20: [0x209653, 0x209682], 0x2AE050: [0x209636],
    0x2AE410: [0x209641, 0x20965B, 0x20968A], 0x20A350: [0x1CD4A1],
    0x2A8770: [0x1CD772, 0x1CDAE0], 0x209760: [0x1CD62A, 0x1CD99E],
    0x2095D0: [0x1CD8A6], 0x700B0: [0x1CD7C9, 0x1CD808, 0x1CD83A, 0x1CD87C,
                                    0x1CDBAD, 0x1CDBEC, 0x1CDC1E, 0x1CDC60],
}
IMM = {
    0x6DD24: 0x343D58, 0x1E59F2: 0x380CD0, 0x1E3FD2: 0x380C7C,
    0x1E3E19: 0x14, 0x1E2E0C: 255, 0x1E2115: 0x358A34, 0x1E2130: 2,
    0x50D14: 0x340FCC, 0x19D644: 0x340FCC, 0x50D84: 0x340FB4, 0x19B335: 0x355AC4,
    0x51568: 0x41800000, 0x196252: 256, 0x196257: 0x3F800000,
    0x1E3A65: 4, 0x1E3A67: 0x204, 0x1BD64A: 0x40300, 0x1BD989: 0x4033C,
    0x1BD9B6: 0x40340, 0x1BD234: 0x40304, 0x1BD747: 0x4035C,
    0x1E3ACD: 12, 0x1E3AD3: 8, 0x1E3635: 16, 0x1E3638: 0xFFFFFF,
    0x1C21C5: 4, 0x1C21D7: 0x24, 0x20F603: 0x2800, 0x20F615: 0x84,
    0x20DE7A: 0x35C724, 0x20DF26: 0x35C684, 0x20DFD2: 0x35C684,
    0x1EF2C6: 0x60, 0x1EF2C4: 16, 0x2259E7: 0, 0x225B51: 0, 0x225C6B: 0,
    0x225D7B: 0, 0x225E83: 0, 0x225FE8: 0, 0x226234: 1, 0x243178: 1,
    0x20E2F3: 0x35C2A8, 0x20E301: 0x35C260, 0x20F4BF: 0x35CB68,
    0x20EF9A: 0x200260, 0x20EFBA: 0x800A60, 0x20EFD3: 0x417F8,
    0x20EFE2: 0x81E20, 0x20EFFE: 0x241E40, 0x20F01B: 0x81E74, 0x20F036: 0x80288,
    0x1CD609: 0x4E2304, 0x1CD61E: 0x43A00000, 0x1CD990: 0x44200000,
    0x1CD74B: 0x4E22C0, 0x1CDAB9: 0x4E22D4, 0x20967D: 2, 0x20969C: 4, 0x2096A1: 8,
}
OPS = {
    0x1E594D: "mov dword ptr [0x4cf144], eax", 0x1E54D2: "mov ecx, 0x4cf144",
    0x1E3DBC: "mov byte ptr [esi + 2], al", 0x1E3DD7: "mov byte ptr [esi + 3], al",
    0x1E3EEB: "shl eax, 2", 0x1E3F95: "jmp 0x1e3c20", 0x1E2F73: "je 0x1e3064",
    0x1E3033: "mov byte ptr [esi + 1], 0", 0x1E3037: "mov byte ptr [esi], 0",
    0x1E303C: "mov byte ptr [esi], al", 0x1E3044: "mov byte ptr [esi + 1], bl",
    0x5156E: "call eax", 0x51577: "movss xmm0, dword ptr [esi + 0x60]",
    0x515B5: "jb 0x51643", 0x515D9: "fmul dword ptr [0x33be40]",
    0x1E33BC: "mulss xmm0, dword ptr [0x33ec3c]", 0x1E362E: "imul esi, dword ptr [0x4ced00]",
    0x1E3663: "mulss xmm1, dword ptr [0x34a3b8]", 0x1E3ACF: "shl edx, 2",
    0x20F10C: "mov dword ptr [esi + ecx + 4], eax", 0x20F144: "mov eax, dword ptr [edx + 4]",
    0x20F153: "jmp 0x2aee50", 0x20F6D3: "jmp 0x20f590",
    0x1EF29A: "test byte ptr [esi + 0xd00], 2", 0x1EF2A3: "mov eax, dword ptr [edi + 4]",
    0x1CD441: "mov al, byte ptr [0x4e2891]", 0x1CD589: "mov al, byte ptr [0x4e2891]",
    0x1CD5FD: "jne 0x1cd94c", 0x1CD96A: "jne 0x1cdc6f",
    0x1CD889: "mov ecx, dword ptr [0x4e2300]", 0x1CD88F: "mov edx, dword ptr [0x4e22fc]",
    0x209631: "mov eax, dword ptr [esi + 0x14]", 0x2096AD: "push 0",
}
# Each push of a pixel index precedes a manager load and call to the assembler.
PIXEL_SITES = (0x20F660, 0x20F69E, 0x20F3B0, 0x20F400, 0x20F1F0, 0x20F307,
               0x20F291, 0x20F46A, 0x20F4DA, 0x20F574, 0x20F5EA)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    calls = {site: dest for dest, sites in CALLS.items() for site in sites}
    calls.update({s + 7: 0x20F070 for s in PIXEL_SITES})
    indices = {s: i for i, s in enumerate(PIXEL_SITES)}
    for site, value in {**calls, **IMM, **indices}.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
        check(ins and (site not in calls or ins.bytes[0] == 0xE8) and ins.operands
              and ins.operands[-1].type == X86_OP_IMM and ins.operands[-1].imm == value,
              f"instruction {site:08X}")
    for site, expected in OPS.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1))
        check(f"{ins.mnemonic} {ins.op_str}" == expected, f"operation {site:08X}")
    for addr, value in [(0x3410BC, -0.0625), (0x3410B8, 0.0625), (0x33B6AC, 2),
                        (0x33BE40, 256), (0x33B40C, 0.5), (0x33EC3C, 0.02), (0x34A3B8, 0.707)]:
        check(x.read(addr, 4) == pack("<f", value), f"float {addr:08X}")
    for addr, value in [(0x380C0C, 16), (0x1E25D4, 0x1E20F3), (0x3805C0, 1),
                        (0x380C80, 12), (0x380C88, 13), (0x380CD4, 12), (0x380CDC, 13)]:
        check(x.u32(addr) == value, f"table {addr:08X}")
    for addr, literal in [(0x340FC4, b"Basic\0"), (0x340FCC, b"shadowset\0"),
                          (0x35C2A8, b"dp4 oT%d.x"), (0x35C260, b"dp4 oT%d.y"),
                          (0x358A34, b"OFF\0")]:
        check(x.read(addr, len(literal)) == literal, f"literal {addr:08X}")
    for index, dest in [(1, 0x20DE3F), (2, 0x20DE5E), (3, 0x20DE97), (4, 0x20DF41),
                        (14, 0x20E2BD)]:
        check(x.u32(0x20E31C + (index - 1) * 4) == dest, f"coordinate selector {index}")
    check(b"1-t0.a" in x.read(0x35CB68, 56).split(b"\0")[0], "pixel 8 mask")
    # Count byte candidates separately from checking the instructions at known sites.
    _, base, _, offset, size, _ = next(s for s in x.sections if s[0] == ".text")
    code = x.data[offset:offset + size]
    candidates = {base + m.start() for m in re.finditer(b"[\xe8\xe9]", code[:-4])
                  if base + m.start() + 5 + unpack_from("<i", code, m.start() + 1)[0] == 0x2A9340}
    check(candidates == TARGETS, "relative SetRenderTarget sites")
    print(len(calls), "calls,", len(IMM) + len(indices), "immediates,", len(OPS),
          "operations, tables, literals and", len(TARGETS), "target sites checked")


def parse_sets(data):
    """Read the retail text grammar and preserve the first spelling of each interned name."""
    sets, interned = {}, {}
    current = None
    remaining = 0
    for line in data.decode("latin1").splitlines():
        line = line.partition("//")[0].strip()
        if not line:
            continue
        header = re.fullmatch(r'SHADOWSET:\s*"([^"]+)"\s+(\d+)', line)
        if header:
            current = header[1].lower()
            check(not remaining and current not in sets, f"set boundary {current}")
            sets[current] = []
            remaining = int(header[2])
            check(remaining <= 65535, "pair count")
            continue
        check(line.startswith("BONE:") and remaining, f"unexpected record in {current}")
        a, b, alpha, size = (v.strip() for v in line[5:].split(","))
        names = [interned.setdefault(s.lower(), s) for s in (a, b)]
        check(a and b and len(interned) <= 255, "joint name table")
        values = [max(0, min(int(v), 255)) for v in (alpha, size)]
        sets[current].append((*names, *values))
        remaining -= 1
    check(sets and not remaining, "incomplete set")
    return sets, len(interned)


def parse_models(data):
    """Keep duplicate models distinct. Lookup walks the prepended list from its head."""
    entries = defaultdict(list)
    current = None
    for line in data.decode("latin1").splitlines():
        line = line.partition("//")[0].strip()
        if not line:
            continue
        if line == "END:":
            check(current is not None, "unexpected model end")
            current = None
        elif line.startswith("PAX:"):
            match = re.fullmatch(r'PAX:\s*"([^"]+)"', line)
            check(match and current is None, "model header")
            current = {}
            entries[match[1].lower()].append(current)
        else:
            match = re.fullmatch(r'ATTR:\s*"([^"]+)"\s*"([^"]*)"', line)
            check(match and current is not None, "model attribute")
            current[match[1].lower()] = match[2]
    check(entries and current is None, "incomplete model list")
    return entries


def resolve_pair(joints, a, b):
    left, right = joints.get(a, 255), joints.get(b, 255)
    if left == right == 255:
        return 0, 0, "zero"
    if left == 255 or right == 255:
        joint = right if left == 255 else left
        return joint, joint, "single"
    return left, right, "both"


def survey_models(archive, stats):
    sets, stats["interned"] = parse_sets(archive.get(path_hash("data/config/shadowsets.tok")))
    cfg = parse_models(archive.get(path_hash("data/config/pax.cfg")))
    classes = archive.get(path_hash("data/config/classdefs.tok")).decode("latin1")
    meshes = Counter(m.lower() for m in re.findall(r'^\s*MESH:\s*"([^"]+)"', classes, re.M | re.I))
    stats.update(sets=len(sets), pairs=sum(map(len, sets.values())), mesh_fields=sum(meshes.values()),
                 mesh_names=len(meshes), config_names=len(cfg), config_entries=sum(map(len, cfg.values())))
    check(meshes, "no class meshes")
    records, pairs, used = [], [], Counter()
    for name in sorted(set(meshes) | set(cfg)):
        entries = cfg.get(name, [])
        attrs = entries[-1] if entries else {}
        selected = attrs.get("shadowset", "Basic").lower()
        check(selected in sets, f"unresolved shadow set for {name}")
        key = path_hash(f"data/characters/{name}/{name}.pax")
        origin = "class" if name in meshes else "config_only"
        totals = Counter()
        status, count = "path_miss", 0
        if key in archive.ents:
            chunks = {t: (n, p) for t, _, n, p in read_chunks(archive.get(key))}
            count = chunks.get(b"SKEL", (0,))[0]
            status = "no_skeleton"
            if count:
                names = chunks[b"NAME"][1].decode("latin1").split("\0")[:count]
                check(len(names) == count and all(names) and count <= 255, f"skeleton {name}")
                joints = {}
                for i, joint in enumerate(names):
                    joints.setdefault(joint, i)
                used[selected] += 1
                status = "candidate" if sets[selected] else "empty_set"
                for i, (a, b, alpha, size) in enumerate(sets[selected]):
                    left, right, result = resolve_pair(joints, a, b)
                    totals[result] += 1
                    pairs.append((name, selected, i, a, b, alpha, size, left, right, result))
        stats[origin + "_" + status] += 1
        for result, n in totals.items():
            stats[origin + "_pairs_" + result] += n
            stats[origin + "_models_" + result] += 1
        records.append((name, meshes[name], len(entries), "shadowset" in attrs, selected,
                        f"{key:08X}", count, status, totals["both"], totals["single"], totals["zero"]))
    summary = [(k, len(v), sum(a == b for a, b, _, _ in v), used[k]) for k, v in sets.items()]
    return {
        "sets": ("name pairs same_joint candidate_models", summary),
        "models": ("name class_refs config_records explicit_set selected key joints status both single zero",
                   records),
        "pairs": ("model set pair a b alpha size resolved_a resolved_b result", pairs),
    }


def survey_reflections(archive, materials, stats):
    bindings = defaultdict(list)
    for key, chunk, program, _, stage, offset, _, status, _ in materials["bindings"]:
        if stage == 1:
            bindings[key, chunk, program].append((offset, status))
    selectors = defaultdict(Counter)
    rows, missing = [], {}
    last_chunk = None
    for key, chunk, program, uses, _, _, vertex, pixel, _, ops in materials["programs"]:
        coords = tuple((int(vertex, 16) >> shift) & 31 for shift in (10, 15, 20, 25))
        selectors[coords, pixel].update(programs=1, assignments=uses,
                                        transform_commands=ops.split("-").count("07"))
        if 14 not in coords and pixel != 8:
            continue
        check(coords == (1, 14, 0, 0) and pixel == 8, f"unexpected environment program {key} {program}")
        if (key, chunk) != last_chunk:
            tag, version, _, payload = list(read_chunks(archive.get(int(key, 16))))[chunk]
            check(tag == b"XRND", "expected XRND")
            _, _, blocks = parse_xrnd(payload, version)
            last_chunk = key, chunk
        refs = bindings[key, chunk, program]
        check(len(refs) <= 1, "multiple stage one writes")
        name, status = "", "no_local_bind"
        if refs:
            offset, status = refs[0]
            start = unpack_from("<I", blocks[0x70], offset + 16)[0]
            name = blocks[0x78][start:].split(b"\0", 1)[0].decode("latin1")
        else:
            missing[key, chunk, program] = ops
        rows.append((key, chunk, program, vertex, pixel, uses, name, status))
        stats["environment_" + status] += uses
    check(rows, "no environment programs")
    stats["environment_programs"] = len(rows)
    stats["environment_keys"] = len({r[3] for r in rows})
    indexed = {(r[0], r[1], r[2]): r[6] for r in rows}
    # This tracks file order only. Visibility and replay can change the actual predecessor.
    gaps, previous = [], {}
    for key, chunk, group, index, _, _, program in materials["pairs"]:
        if (key, chunk, program) in missing:
            prior = previous.get((key, chunk, group))
            prior_name = indexed.get((key, chunk, prior), "")
            gaps.append((key, chunk, group, index, program, missing[key, chunk, program],
                         prior, prior_name))
        previous[key, chunk, group] = program
    check(len(gaps) == stats["environment_no_local_bind"], "missing bind assignment count")
    return {
        "reflections": ("key chunk program vertex pixel assignments stage1 status", rows),
        "neighbors": ("key chunk group index program ops prior_program prior_stage1", gaps),
        "coordinates": ("t0 t1 t2 t3 pixel programs assignments transform_commands",
                        [(*coords, pixel, c["programs"], c["assignments"], c["transform_commands"])
                         for (coords, pixel), c in sorted(selectors.items())]),
    }


def scan(path):
    stats = Counter()
    _, materials = audit_materials.scan(path)
    archive = Bec(path)
    try:
        texture = archive.get(path_hash("data/texture/shadow.tga"))
        parts = {tag: payload for tag, _, _, payload in read_chunks(texture)}
        header = parts[b"PFHD"]
        check(header[1] == 0x43 and unpack_from("<HHI", header, 8) == (64, 64, 4096)
              and len(parts[b"PTDT"]) == 4096, "shadow texture header and payload")
        reports = survey_models(archive, stats)
        reports.update(survey_reflections(archive, materials, stats))
        return stats, reports
    finally:
        archive.f.close()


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
        stats, reports = scan(args.bec)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, (header, rows) in reports.items():
            csvfile(args.out, "shadow_" + name, header, rows)
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
