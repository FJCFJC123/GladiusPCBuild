"""Check the PAX material constructors, XRND shader inputs and optional in-memory PC conversions."""
import argparse
import contextlib
import hashlib
import io
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from struct import pack, unpack_from
from typing import NamedTuple
from unittest.mock import patch

from audit_materials import inspect, normalized
from audit_protius import (MemoryFile, PC_SHA, ROCK, SAMPLES, check, converters, pc_layout,
                           verify, word)
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

XB_CALLS = {
    0x1E6C12: 0x1E4B60, 0x1E4BD9: 0x1E4AA0, 0x1E4AB3: 0x1DD220, 0x1E4B2B: 0x1E47C0,
    0x1DD2BC: 0x1DCB30, 0x1DCCDB: 0x1DC240, 0x1DD30B: 0x1DC820, 0x1DD34C: 0x1DCEC0,
    0x1DB331: 0x181CA0, 0x1E47F9: 0x1DC240, 0x1E483C: 0x179BB0, 0x1E487C: 0x1DB1B0,
    0x1E489E: 0x179420, 0x1E48C7: 0x1E44E0, 0x179BE7: 0x1DCF60, 0x179C0D: 0x179420,
    0x1DCFF0: 0x1DB230, 0x1DD039: 0x1DC740, 0x1DB2E3: 0x1DB1B0, 0x1DB1DC: 0x1DA940,
    0x1DB1EB: 0x1DA940, 0x1DB309: 0x1DA9D0, 0x1E4982: 0x17A710, 0x17A72F: 0x17A620,
    0x1E49F5: 0x1DD060, 0x1DD07F: 0x1DCDC0, 0x1E4A25: 0x219BE0, 0x1E4A33: 0x1DD330,
    0x1DC0E2: 0x1B25D0, 0x1DC0FE: 0x1DBE70, 0x1DC172: 0x1B25D0, 0x1DC192: 0x1DBA90,
    0x1DBB57: 0x1D9FA0, 0x1DBBAF: 0x1D9FA0, 0x1DBB9B: 0x17A3B0, 0x1DBF77: 0x17A3B0,
    0x20AC76: 0x20B660, 0x20AD48: 0x20B970, 0x20ADBF: 0x20B970, 0x20AE2B: 0x20B970,
    0x20B9A0: 0x20B880, 0x1EE3E2: 0x20B630, 0x21983A: 0x20EF40, 0x20EF62: 0x20E810,
    0x20E95A: 0x20B210, 0x20EA6A: 0x20B210, 0x20EAEB: 0x20B270, 0x20EAFC: 0x20B270,
    0x20EB1C: 0x20B2B0, 0x20EBAE: 0x20C010, 0x20EC27: 0x20DE20, 0x20EC5D: 0x20DCE0,
    **dict.fromkeys((0x20C042, 0x20C105, 0x20C115, 0x20C125, 0x20C1EF, 0x20C1FF, 0x20C20F,
                     0x20C388, 0x20C398, 0x20C3A8, 0x20DD4F, 0x20DDA5, 0x20DDB5, 0x20DE55,
                     0x20DE6E, 0x20E2CD), 0x20B6C0),
}
XB_OPS = {
    0x1E6BA7: "push 0xac", 0x1DB304: "mov ecx, dword ptr [ecx + 0x2c]",
    0x1DC3C7: "cmp eax, 0x53484452", 0x1DC4AC: "mov dword ptr [esi + 0x18], edi",
    0x1DC495: "cmp eax, 0x53484432", 0x1DC4A0: "mov dword ptr [esi + 0x1c], edi",
    0x1DC4A3: "mov word ptr [esi + 0x7a], bp", 0x1DC4AF: "mov word ptr [esi + 0x7a], bp",
    0x1DC0E0: "push 0x4c", 0x1DC116: "mov word ptr [eax + 0x32], si",
    0x1DC11F: "add edi, 0xa4", 0x1DC170: "push 0x4c", 0x1DC1A3: "add edi, 0x20",
    0x1D9FA8: "mov edx, dword ptr [eax + 0xc]", 0x1D9FE1: "and dl, 0xc7",
    0x1DBEEC: "mov eax, dword ptr [ebp + 0x80]", 0x1DBEF2: "mov dword ptr [esi + 0x40], eax",
    0x1DBEFA: "lea eax, [ebp + 0x8c]", 0x1DBF26: "cmp al, 0xff",
    0x1DBF40: "mov ecx, dword ptr [eax + 0x10]", 0x1DBF83: "mov al, byte ptr [edi + ebp + 0x94]",
    0x1DBF8A: "cmp al, 5", 0x1DBF99: "mov ecx, dword ptr [eax*4 + 0x380c94]",
    0x1DBFAA: "mov dl, byte ptr [edi + ebp + 0x9c]", 0x1DBFC9: "cmp edi, 2",
    0x1DBFEE: "mov ecx, dword ptr [ebp + 0x84]", 0x1DC00B: "and al, 0xef",
    0x1DC00D: "or al, 0x28", 0x1DC017: "or byte ptr [esi + 0x31], 2",
    0x1DC01E: "mov bl, 4", 0x1DC025: "and cl, 0xc7", 0x1DC056: "mov byte ptr [esi + 0x30], 2",
    0x1DC071: "cmp byte ptr [esi + 0x3d], 1", 0x1DC077: "mov byte ptr [esi + 0x30], bl",
    0x21971D: "xor ebx, ebx", 0x219832: "push ebx", 0x1EE3DD: "mov ecx, 0x5239f0",
    0x20B664: "mov ecx, 0x10", 0x20B669: "mov edx, 2", 0x20B679: "add eax, 0x10",
    0x20E8D8: "and eax, 0xf", 0x20E8E1: "shr eax, 0xa", 0x20E8ED: "shr eax, 0xf",
    0x20E8F9: "shr eax, 0x14", 0x20E905: "shr ecx, 4", 0x20E90C: "shr edx, 7",
    0x20E90F: "shr eax, 0x19", 0x20E9A5: "mov byte ptr [esi + 0x123], al",
    0x20EAA8: "mov byte ptr [esi + 0x121], al", 0x20EB11: "mov byte ptr [esi + 0x122], al",
    0x20EB26: "mov dword ptr [esi + 0x118], eax", 0x20DE4D: "lea eax, [esi + 4]",
    0x20DE68: "push 4", 0x20DE77: "push 0", 0x20E2C7: "push 1",
    0x20E2F3: "push 0x35c2a8", 0x20E301: "push 0x35c260",
}
PC_CALLS = {
    0x603682: 0x5FA310, 0x6037CD: 0x5FA7F0, 0x5FA39E: 0x5FA7F0, 0x5FA94B: 0x5F9280,
    0x60388B: 0x5F9FF0, 0x6038C3: 0x5FA0E0, 0x5FA072: 0x5F9BA0, 0x5FA15F: 0x5F9590,
    0x5F9723: 0x5F94D0, 0x5F97AC: 0x5F94D0, 0x5F9D1B: 0x5F4560, 0x5F9E37: 0x6292A0,
    0x5F9E50: 0x5FFE30, 0x5F9E5A: 0x5FFE70, 0x5F9E6E: 0x5FFE30, 0x5F9E82: 0x5FFE30,
    0x5F9E8C: 0x5FFE70, 0x60D3C2: 0x60DB40, 0x60D3DF: 0x62A640, 0x60D423: 0x688520,
    0x60D4B8: 0x60DBD0, 0x62A674: 0x629A90, 0x62A686: 0x629A90, 0x629DC8: 0x684040,
    0x629E78: 0x684040, 0x629FE9: 0x684040, 0x62A508: 0x4062EE, 0x62A51A: 0x62AAB0,
    0x62A5B6: 0x405B00, 0x62A5BD: 0x404967, 0x62A5DD: 0x407770, 0x62A5E4: 0x404B7E,
}
PC_OPS = {
    0x5FA925: "imul eax, eax, 0x98", 0x5FABE4: "mov dword ptr [ecx + eax*4], edx",
    0x5FA063: "imul ecx, ecx, 0xa4", 0x5FA153: "shl ecx, 5",
    0x5F9C68: "mov edx, dword ptr [ecx + 0x80]", 0x5F9CBA: "mov cl, byte ptr [eax + 0x8c]",
    0x5F9D80: "mov cl, byte ptr [eax + 0x94]", 0x5F9D86: "cmp ecx, 5",
    0x5F9D9F: "mov ecx, dword ptr [ecx*4 + 0x9482a0]", 0x5F9DC6: "mov dl, byte ptr [ecx + 0x9c]",
    0x5F9E0F: "mov ecx, dword ptr [eax + 0x84]", 0x5F9F13: "mov dword ptr [eax + 0x1c], 2",
    0x5F9F96: "mov dword ptr [eax + 0x1c], 4", 0x5F9FA2: "mov dword ptr [eax + 0x1c], 3",
    0x60DB60: "mov ecx, dword ptr [eax + 0x1c]", 0x60DB66: "cmp dword ptr [ebp - 0x48], 2",
    0x60DB6E: "mov eax, 2", 0x60DB75: "mov eax, 1", 0x629DC2: "mov ecx, dword ptr [eax + 0x44]",
    0x629E72: "mov ecx, dword ptr [eax + 0x40]", 0x629FE3: "mov ecx, dword ptr [eax + 0x44]",
    0x629EAC: "push 0x2402", 0x629ECA: "push 0x2402", 0x62A4D8: "and ecx, 2",
    0x62A4FF: "and ecx, 4", 0x62A510: "push 0x3f000000", 0x62A515: "push 0x204",
    0x62A566: "and ecx, 0x41", 0x62A5AF: "and ecx, 0x10", 0x62A5CB: "and ecx, 8",
    0x4062EE: "jmp 0x441200", 0x405B00: "jmp 0x4419b0", 0x404967: "jmp 0x441100",
    0x407770: "jmp 0x441130", 0x404B7E: "jmp 0x46dc00",
}


def check_material_entries(x):
    """Constrain simple cross-references only. This cannot rule out computed entry."""
    base, data = x.section_bytes(".text")
    sites = {0x1DC0B0: [], 0x1DC140: [], 0x1DBE70: [], 0x1DBA90: []}
    for match in re.finditer(b"[\\xe8\\xe9]", data[:-4]):
        pos = match.start()
        target = base + pos + 5 + unpack_from("<i", data, pos + 1)[0]
        if target in sites:
            sites[target].append(base + pos)
    check(sites == {0x1DC0B0: [], 0x1DC140: [], 0x1DBE70: [0x1DC0FE], 0x1DBA90: [0x1DC192]},
          "direct references to Xbox material loops and constructors")
    for section in (".text", ".rdata", ".data"):
        _, data = x.section_bytes(section)
        check(all(pack("<I", a) not in data for a in sites), f"material pointer in {section}")


def binaries(xbe, pc):
    check(hashlib.sha256(xbe.read_bytes()).hexdigest() == SHA, "expected original build 5558")
    x = Xbe(xbe)
    verify("Xbox", x.read, XB_CALLS, XB_OPS)
    check_material_entries(x)
    check(unpack_from("<5I", x.read(0x380C94, 20)) == (4, 7, 3, 4, 14), "Xbox blend table")
    check(unpack_from("<4I", x.read(0x20B2E0, 16)) == (0x20B2C3, 0x20B2C9, 0x20B2CF, 0x20B2D5),
          "position selector dispatch")
    check(unpack_from("<6I", x.read(0x20C884, 24)) ==
          (0x20C030, 0x20C0B2, 0x20C0F3, 0x20C1DD, 0x20C376, 0x20C59A),
          "position generator dispatch")
    for selector, entry in [(1, 0x20DE3F), (2, 0x20DE5E), (14, 0x20E2BD)]:
        check(x.u32(0x20E31C + 4*(selector-1)) == entry, "texture selector dispatch")
    for a, part in [(0x358850, b"paxlist\0"), (0x3539EC, b"ptx\0"),
                    (0x35C724, b"mov oT%d, VERTEX_STREAM_UV%d"),
                    (0x35C2A8, b"dp4 oT%d.x, VERTEX_NORMAL_FOR_LIGHTING, c[VS_WORLDVIEW_MATRIX+0]"),
                    (0x35C260, b"dp4 oT%d.y, VERTEX_NORMAL_FOR_LIGHTING, c[VS_WORLDVIEW_MATRIX+1]")]:
        check(x.read(a, len(part)) == part, f"literal {a:08X}")
    if pc:
        import pefile
        data = pc.read_bytes()
        check(hashlib.sha256(data).hexdigest() == PC_SHA, "expected original Protius PE")
        with pefile.PE(data=data, fast_load=True) as pe:
            base = pe.OPTIONAL_HEADER.ImageBase
            verify("PC", lambda a, n: pe.get_data(a-base, n), PC_CALLS, PC_OPS)
            check(unpack_from("<5I", pe.get_data(0x9482A0-base, 20)) ==
                  (0x2100, 0x104, 0x1E01, 0x2100, 0x2101), "PC blend table")


def live_flags(flags, textured):
    result = (flags >> 2) & 1
    if textured and result:
        result = (result | 0x28) & ~0x10
    if flags & 1:
        result |= 2
    if flags & 2:
        result = (result | 4) & ~0x38
    return result


def material(rec):
    """Predict PC mode assuming all named wrappers resolve. FF ends the list."""
    ids = []
    for index in rec[0x8C:0x8E]:
        if index == 255:
            break
        ids.append(index)
    blend, coords = rec[0x94:0x96], rec[0x9C:0x9E]
    mode = len(ids)
    if mode == 2:
        if blend == b"\x00\x04" and coords == b"\x04\x00":
            mode = 2
        elif blend == b"\x00\x03" and coords == b"\x00\x01":
            mode = 4
        else:
            mode = 3
    flags = word(rec, 0x84)
    return ids, mode, (blend.hex(), coords.hex(), f"{flags:08X}", f"{live_flags(flags, ids):02X}")


class Conversion(NamedTuple):
    key: str
    role: str
    mesh: int
    material: int
    vflg: str
    texture_ids: str
    blend: str
    coords: str
    flags: str
    live_flags: str
    mode: int
    passes: int
    submesh: int | str
    vertex: str
    pixel: int | str
    tc1: int | str
    name_order: str
    xbox_names: str
    pc_names: str


def convert(key, data, role, writers, character, source, rows):
    name = Path(ROCK).name if key == path_hash(ROCK) else f"{key:08X}.pax"
    target = MemoryFile(name)
    ordinals = []
    decode = character.decode_xrnd_xbox_all

    def observe(*args, **kwargs):
        info = decode(*args, **kwargs)
        ordinals.extend(s["orig_index"] for s in info["submeshes"])
        return info

    with patch.object(character, "decode_xrnd_xbox_all", observe), contextlib.redirect_stdout(io.StringIO()):
        writers[role](MemoryFile(name, data), target, verbose=False)
    tags, masks, vflg, _, _ = pc_layout(read_chunks(target.data))
    count, textures = tags.get(b"TXTR", (0, b""))
    check(len(textures) >= count*152, "PC texture name range")
    names = [normalized(textures[i*152:i*152+128].split(b"\0")[0]) for i in range(count)]
    if role == "character":
        check(len(masks) == len(ordinals) == len(set(ordinals)), "character mesh order")
    for i in range(len(masks)):
        mat = word(tags[b"MESH"][1], 24*i + 8)
        ids, mode, fields = material(tags[b"SHDR"][1][164*mat:164*(mat+1)])
        textures_ok = all(j < count for j in ids)
        pc_names = [names[j] for j in ids] if textures_ok else []
        # Simple and arena writers can regroup geometry. Do not assume ordinal identity.
        ordinal, vs, ps, tc, xbox_names = "", "", "", "", []
        status = "unpaired"
        if role == "character":
            ordinal = ordinals[i]
            vs, ps, tc, xbox_names = source[ordinal]
            if not textures_ok:
                status = "pc_index_outside_txtr"
            elif not xbox_names:
                status = "no_local_binding"
            elif xbox_names == pc_names:
                status = "ordered"
            elif xbox_names == pc_names[::-1]:
                status = "reversed"
            else:
                status = "different"
        rows.append(Conversion(f"{key:08X}", role, i, mat, vflg, " ".join(map(str, ids)), *fields,
                               mode, 2 if mode == 2 else 1, ordinal, vs, ps, tc, status,
                               b"|".join(xbox_names).decode("latin1"),
                               b"|".join(pc_names).decode("latin1")))


def variant_probe(key, data, writers, character, source, baseline):
    """Change only decoded lookup suffixes for one asset, leaving input and writers untouched."""
    decode = character.decode_xrnd_xbox_all

    def variant(*args, **kwargs):
        info = decode(*args, **kwargs)
        names = info["tex_names_xrnd"]
        adjusted = [name.replace("_var01", "_var04") for name in names]
        check(sum(a != b for a, b in zip(names, adjusted)) == 2, "variant name scope")
        return dict(info, tex_names_xrnd=adjusted)

    trial = []
    with patch.object(character, "decode_xrnd_xbox_all", variant):
        convert(key, data, "character", writers, character, source, trial)
    check(len(trial) == len(baseline) == 20, "variant sample")
    rows = []
    for before, after in zip(baseline, trial):
        check(before._replace(texture_ids=after.texture_ids, name_order=after.name_order,
                              pc_names=after.pc_names) == after, "unrelated material fields changed")
        rows.append((before.key, before.submesh, before.texture_ids, after.texture_ids, before.xbox_names,
                     before.pc_names, after.pc_names, before.name_order, after.name_order))
    check(sum(b != a for _, _, b, a, *_ in rows) == 18, "variant slot changes")
    check(all(r[-1] in ("ordered", "reversed") for r in rows), "variant texture set")
    return rows


def uv_tail(z, sub, vb):
    """Look only at vertices referenced by this assignment, including strip joins."""
    header, count = unpack_from("<II", z[0x3C], vb)
    base = word(z[0x40], header+4)
    ib = word(z[0x34], sub+8)
    offset, _, size = unpack_from("<3I", z[0x38], ib+4)
    indices = set(unpack_from(f"<{size}H", z[0x68], offset))
    nonzero = different = 0
    for i in indices:
        check(i < count, "vertex outside stream")
        u, v, a, b = unpack_from("<4f", z[0x6C], base + 36*i + 20)
        check(math.isfinite(a) and math.isfinite(b), "nonfinite tail")
        nonzero += (a, b) != (0, 0)
        different += (a, b) != (u, v)
    return len(indices), nonzero, different


def model(key, idx, h, z, skel, stats, layouts, programs):
    groups, names, source = defaultdict(list), defaultdict(list), {}
    # inspect validates the parallel arrays, command spans and stage references.
    # Ignore its TXTR candidate column. Here we compare program names directly.
    for kind, record in inspect(h, z, [], stats):
        if kind == "pairs":
            _, _, sub, _, prog = record
            groups[prog].append(sub)
        elif kind == "bindings":
            prog, _, stage, tex, *_ = record
            check(stage == len(names[prog]), "unexpected texture stage order")
            name = z[0x78][word(z[0x70], tex+16):].split(b"\0")[0]
            names[prog].append(normalized(name))
        else:
            prog, uses, _, geom, vs, ps, flags, ops = record
            k = int(vs, 16)
            pos, color, second = k & 15, (k >> 4) & 7, (k >> 7) & 7
            tc0, tc1, tc2, tc3 = ((k >> shift) & 31 for shift in (10, 15, 20, 25))
            check(pos in (0, 2, 3, 4) and bool(pos) == skel, "position selector")
            check(color in (2, 3) and second == 0 and (tc0, tc2, tc3) == (1, 0, 0),
                  "unexpected color or coordinate selector")
            check({0: 3, 1: 7, 2: 7, 14: 8}.get(tc1) == ps and flags == 5, "pixel/key pair")
            check(geom == ("052d0119" if skel else "05000119"), "generator parameters")
            lanes = pos - 1 if pos else 0
            # Attribute 1 already exists for colors 2 and 3. A repeated request for
            # UV0 (selector 2) or normal (14) does not allocate another attribute.
            uv0 = 16 + 4*(color == 3)
            end = uv0 + 8 + 8*(tc1 == 1) + lanes
            program = (f"{key:08X}", idx, prog, vs, ps, geom, pos, lanes, color, tc1, len(names[prog]),
                       int("08" in ops.split("-")), uses)
            programs.append(program)
            check(len(groups[prog]) == uses, "program reference count")
            for sub in groups[prog]:
                vb = word(z[0x34], sub+4)
                link, stride = unpack_from("<II", z[0x3C], vb+12)
                stride1 = 0 if link == 0xFFFFFFFF else word(z[0x3C], link+16)
                check(stride1 == (6 if skel else 0) and 2*lanes <= stride1, "linked stride")
                check(stride >= end and (not skel or stride == uv0 + 12), "stream zero size")
                tail = uv_tail(z, sub, vb) if stride == 36 else (0, 0, 0)
                layout = (vs, ps, lanes, color, tc1, uv0, end, 2*lanes, stride, stride1)
                totals = layouts[layout]
                totals.update(assignments=1, vertices=tail[0], nonzero=tail[1], different=tail[2])
                source[sub//56] = vs, ps, tc1, names[prog]
    check(len(source) == h[6], "submesh to program coverage")
    return source


def scan(path, folder, out):
    writers, character = converters(folder) if folder else (None, None)
    layouts, stats, tags = defaultdict(Counter), Counter(), Counter()
    programs, converted, probe = [], [], []
    archive = Bec(path)
    try:
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if not data.startswith(b"VERS") or b"XRND" not in data:
                continue
            parts = read_chunks(data)
            for idx, (tag, version, _, payload) in enumerate(parts):
                if tag != b"XRND":
                    continue
                try:
                    present = {p[0] for p in parts}
                    tags.update(present)
                    skel = b"SKEL" in present
                    _, h, z = parse_xrnd(payload, version)
                    source = model(key, idx, h, z, skel, stats, layouts, programs)
                    if writers and (skel or key in SAMPLES):
                        role = "character" if skel else SAMPLES[key]
                        start = len(converted)
                        convert(key, data, role, writers, character, source, converted)
                        if key == 0x8208A4AE:
                            probe = variant_probe(key, data, writers, character, source, converted[start:])
                except Exception as exc:
                    raise ValueError(f"{key:08X} chunk {idx}: {exc}") from exc
    finally:
        archive.f.close()
    check((tags[b"XRND"], tags[b"SHDR"], tags[b"SHD2"]) == (1832, 0, 0), "archive tag scope")
    check(len({r[0] for r in programs}) == 1832 and len({r[3] for r in programs}) == 18,
          "asset and vertex key coverage")
    check(len(programs) == 8378 and sum(r[-1] for r in programs) == 83280, "program coverage")
    out.mkdir(parents=True, exist_ok=True)
    csvfile(out, "bridge_programs", "key chunk program vertex pixel geometry position lanes color "
            "tc1 bindings embedded_draw assignments", programs)
    csvfile(out, "bridge_layouts", "vertex pixel lanes color tc1 uv0 end0 end1 stride0 stride1 "
            "assignments tail_vertices tail_nonzero tail_different",
            [(*layout, t["assignments"], t["vertices"], t["nonzero"], t["different"])
             for layout, t in sorted(layouts.items())])
    print("XRND blocks", tags[b"XRND"], "SHDR", tags[b"SHDR"], "SHD2", tags[b"SHD2"])
    print("Programs by (pixel, tc1, bindings)", dict(Counter((r[4], r[9], r[10]) for r in programs)))
    print("Layouts", len(layouts), "assignments", sum(r[-1] for r in programs))
    if writers:
        check(len({r.key for r in converted}) == 443, "expected the surveyed conversion sample")
        check(probe, "variant sample missing")
        csvfile(out, "bridge_variant", "key submesh original_ids trial_ids xbox_names original_names "
                "trial_names original_order trial_order", probe)
        csvfile(out, "bridge_converted", " ".join(Conversion._fields), converted)
        print("Converted meshes by (role, mode)", dict(Counter((r.role, r.mode) for r in converted)))
        print("Character (tc1, mode, name order)", dict(Counter((r.tc1, r.mode, r.name_order)
              for r in converted if r.role == "character")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--pc", type=Path)
    parser.add_argument("--bec", type=Path)
    parser.add_argument("--converters", type=Path, help="Run hash-checked local converters in memory")
    parser.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit/protius")
    args = parser.parse_args()
    if args.converters and not args.bec:
        parser.error("--converters requires --bec")
    binaries(args.xbe, args.pc)
    if args.bec:
        scan(args.bec, args.converters, args.out)


if __name__ == "__main__":
    main()
