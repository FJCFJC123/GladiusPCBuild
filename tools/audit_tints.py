"""Verify Xbox material tint paths and compare PTX defaults, XRND programs and Protius masks."""
import argparse
import contextlib
import hashlib
import io
from collections import Counter, defaultdict
from pathlib import Path
from struct import unpack_from
from typing import NamedTuple
from unittest.mock import patch

from audit_materials import inspect, normalized
from audit_protius import (MemoryFile, PC_SHA, check, converters, pc_layout, tagged, verify,
                           visibility, word)
from audit_skinning import inspect as inspect_skin
from audit_texture_upload import chunks
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

XB_CALLS = {
    0x1EF128: 0x2A4D40, 0x1E462B: 0x218E40, 0x1E464E: 0x218FD0, 0x1E465A: 0x1E42D0, 0x1E4661: 0x1E4430,
    0x1E444C: 0x218D50, 0x1E46C2: 0x1E40D0, 0x1E40F7: 0x1C4FC0, 0x1E4109: 0x1C4C10,
    0x1E411A: 0x1C4730, 0x1C5033: 0x1DB300, 0x1C47CA: 0x1DB300, 0x1C4C26: 0x1C4B30,
    0x1C4B8B: 0x274545, 0x1C4BB2: 0x1DA8A0, 0x1C4BE1: 0x1B2790, 0x1C4BE8: 0x1B2540,
    0x1DBAD4: 0x1B2550, 0x1DBEB7: 0x1B2550, 0x11894D: 0x1E40D0, 0x118963: 0x1C4C10,
    0x118979: 0x1C4C10, 0x50BE4: 0x1C4C10, 0x50C03: 0x1C4C10, 0x1C4641: 0x1CB150,
    0x1C476E: 0x1CB150, 0x1C4791: 0x273C46, 0x1C483A: 0x1CB150, 0x1C484F: 0x1CB000,
    0x1C52AC: 0x15510, 0x1C52D8: 0x1C4820, 0x1C533C: 0x15510, 0x1C5361: 0x1C4820,
    0x1C4C4B: 0x1C4870, 0x1C48AC: 0x1ADBF0, 0x1C499F: 0x274545, 0x1C4A8C: 0x1ACE30,
    0xAD39B: 0x1C4CC0, 0xAD3DA: 0x1C4C40, 0xAD4E1: 0x1C4C60, 0x19E3CC: 0x1C4870,
    0x19E3E3: 0x1C4C10, 0x179A63: 0x1DB420, 0x20B147: 0x1DB420, 0x1E435C: 0x1DB420,
    0x1DB980: 0x1DB420, 0x1EEF6C: 0x20A9E0, 0x1EF711: 0x1EF330, 0x1EF395: 0x1EEF10,
    0x1EEF54: 0x1EEC90, 0x1EF36A: 0x2AD9D0, 0x1EF749: 0x1EEF10, 0x1EF157: 0x2A8640,
}
XB_OPS = {
    0x2A4D4A: "mov ecx, dword ptr [esi*4 + 0x342fc0]",
    0x2A4D92: "call dword ptr [esi*4 + 0x2ba330]",
    0x1EF744: "je 0x1ef74e", 0x1EF756: "add ecx, 4",
    0x1E450E: "xor ebx, ebx", 0x1E4625: "push -1", 0x1E4646: "push -1", 0x1E4648: "push ebx",
    0x218FD0: "mov eax, 0x5de4", 0x2190B1: "cmp dword ptr [ebp], edi", 0x2190B4: "je 0x2191c4",
    0x219100: "mov ecx, 0xb", 0x219107: "mov esi, dword ptr [esp + 0x5e04]",
    0x219111: "cmp esi, -1", 0x219118: "je 0x2191df", 0x21916A: "mov dword ptr [esi + 0x14], ecx",
    0x2191C1: "ret 0x10", 0x2191D3: "mov esi, dword ptr [esp + esi*4 + 0x2f10]",
    0x2191E4: "mov dword ptr [ecx + 0x14], ebx", 0x219200: "movzx edi, byte ptr [ecx + 1]",
    0x219217: "add ebp, 4", 0x219221: "rep movsd dword ptr es:[edi], dword ptr [esi]",
    0x1E4487: "mov ecx, 0x13", 0x1E449F: "mov cl, byte ptr [eax + 4]", 0x1E44A5: "cmp cl, 2",
    0x1E44AA: "mov dword ptr [edx + 0x48], eax", 0x1E44AD: "mov eax, dword ptr [esi + 0x10]",
    0x1E44B0: "mov dword ptr [edx + 0x40], eax", 0x1C4FFD: "mov eax, dword ptr [ebp + 0x20]",
    0x1C5002: "cmp eax, 6", 0x1C5009: "ja 0x1c51a7", 0x1C5026: "mov esi, dword ptr [ebp + 0x28]",
    0x1C50C9: "add esi, 6", 0x1C50CC: "add edi, 0xc", 0x1C4C1E: "mov edi, 6",
    0x1C4C2B: "add esi, 0xc", 0x1C4B66: "test byte ptr [eax], 8", 0x1C4BAD: "push 8",
    0x1DA8C5: "test word ptr [edi], ax", 0x1DA8F6: "cmp bl, al",
    0x1DA91B: "shl dword ptr [esp + 0x10], 1", 0x1C4BBF: "cmp word ptr [eax + 0x24], di",
    0x1C4BC5: "mov ecx, dword ptr [eax + 0x20]", 0x1C4BCF: "test dword ptr [esi + 0x40], ebx",
    0x1C4BD4: "mov cl, byte ptr [ebp + 8]", 0x1C52B8: "mov al, byte ptr [esi + 8]",
    0x1C4C9F: "mov byte ptr [esi], 0", 0x1C4CA4: "mov byte ptr [esi], 1", 0x1C4CA7: "add eax, 3",
    0x1B2790: "mov eax, dword ptr [ecx + 0x48]", 0x1B27BF: "fmul dword ptr [0x34af08]",
    0x1B2812: "fstp dword ptr [eax + 0x14]", 0x1B2815: "mov dword ptr [eax + 0x1c], ecx",
    0x1B281A: "mov dword ptr [eax + 0xc], edx", 0x1B281D: "fstp dword ptr [eax + 4]",
    0x1B2820: "fst dword ptr [eax + 0x18]", 0x1B2823: "fstp dword ptr [eax + 8]",
    0x1B2547: "mov byte ptr [eax + 2], 1", 0x1B2557: "mov byte ptr [eax + 2], 0",
    0x1EF14A: "test byte ptr [esi + 0xd00], 2", 0x1EF161: "cmp byte ptr [edi + 2], 1",
    0x1EF16B: "lea ebx, [edi + 4]", 0x1EF170: "mov ebx, 0x50aef8",
    0x1EF175: "movss xmm0, dword ptr [0x4b2c84]", 0x1EF231: "mov dword ptr [eax + 4], 0xa4",
    0x1EF1B4: "mov dword ptr [eax + 4], 0xa5", 0x1EF269: "mov dword ptr [eax + 4], 0xa5",
    0x1EF50D: "test byte ptr [ebp + 0x10], 1", 0x1EF5BA: "test dword ptr [ecx + 0x30], eax",
    0x1EF5C1: "jne 0x1ef74e", 0x1EF705: "mov eax, dword ptr [eax + 0x14]",
    0x179A76: "mov edx, 0x1000", 0x179A7B: "test word ptr [eax + 0xa], dx",
    0x179A9B: "or byte ptr [eax + 0xb], 2",
}
PC_CALLS = {
    0x603DFB: 0x6012E0, 0x603E0E: 0x600DE0, 0x603E1D: 0x601170, 0x60137F: 0x601220,
    0x601267: 0x5F8A50, 0x601280: 0x6006D0, 0x601293: 0x600700, 0x6012A6: 0x600730,
    0x6012B9: 0x6006A0, 0x600E2E: 0x600C40, 0x600D0E: 0x5FB460, 0x600D84: 0x62A6A0,
    0x600D8C: 0x601600, 0x629AF9: 0x62A950, 0x629B37: 0x62A950, 0x629BB7: 0x62A870,
    0x5F911D: 0x5F8E70, 0x5F91F3: 0x5F8E70,
}
PC_OPS = {
    0x60133C: "cmp dword ptr [eax + 0x20], 6", 0x601372: "imul ecx, ecx, 6",
    0x601378: "add ecx, dword ptr [edx + 0x24]", 0x600D03: "push 8",
    0x600D38: "mov cx, word ptr [eax + 0x2a]", 0x600D44: "mov ecx, dword ptr [eax + 0x1c]",
    0x600D59: "mov ecx, dword ptr [eax + 8]", 0x600D6F: "cmp dword ptr [eax + 8], 0",
    0x601626: "or ecx, 0x10", 0x62A6E4: "fstp dword ptr [edx + 0x3c]",
    0x62A702: "fstp dword ptr [edx + 0x30]", 0x62A720: "fstp dword ptr [edx + 0x34]",
    0x62A73E: "fstp dword ptr [edx + 0x38]", 0x5F8EA2: "cmp ecx, 0x2a",
    0x5F8EE7: "lea edx, [ecx + eax - 0xa]", 0x5F8F13: "lea edx, [ecx + eax - 0xa]",
}
CUSTOM = ("Cloth1", "Cloth2", "Armor1", "Armor2", "Skin", "Hair")
DELTAS = {ext: path_hash(ext) ^ path_hash("ptx") for ext in ("pax", "pao")}


def binaries(xbe, pc):
    check(hashlib.sha256(xbe.read_bytes()).hexdigest() == SHA, "expected build 5558")
    x = Xbe(xbe)
    verify("Xbox", x.read, XB_CALLS, XB_OPS)
    check(x.u32(0x34AF08) == 0x3B808081 and x.u32(0x33B410) == 0, "scale and zero")
    check(x.u32(0x342FC0 + 4*60) == 0x40300, "alpha test method")
    check(x.u32(0x2BA330 + 4*147) == 0x2A5660, "cull setter")
    for i, name in enumerate(CUSTOM):
        label = b"set_tint" + name.encode() + b"\0"
        check(x.read(0x356D48 - 16*i, len(label)) == label, "custom tint order")
    for i, token in enumerate((b"TINTING:", b"TINT:", b"COLOR:", b"ENABLED:")):
        check(x.read(x.u32(0x380060 + 8*i), len(token)) == token, "tint tokens")
    if pc:
        import pefile
        data = pc.read_bytes()
        check(hashlib.sha256(data).hexdigest() == PC_SHA, "expected original Protius PE")
        with pefile.PE(data=data, fast_load=True) as pe:
            base = pe.OPTIONAL_HEADER.ImageBase
            verify("PC", lambda a, n: pe.get_data(a-base, n), PC_CALLS, PC_OPS)


def texture_file(data, key, rows):
    parts = {tag: (count, data[s:e]) for tag, s, e, _, count in chunks(data)
             if tag in (b"NAME", b"DTNT", b"NMPT", b"PFHD")}
    check(word(data, 8) == 3, "expected PTTP v3")
    strings = parts.get(b"NAME", (0, b""))[1].split(b"\0")
    count, payload = parts.get(b"DTNT", (0, b""))
    check(count in (0, 6) and 6*count <= len(payload), "retail DTNT layout")
    defaults = {}
    for i in range(count):
        idx, r, g, b, a = unpack_from("<H4B", payload, 6*i)
        name = strings[idx].decode("latin1")
        check(name and name not in defaults, "missing or duplicate DTNT name")
        defaults[name] = f"{a:02X}{r:02X}{g:02X}{b:02X}"
        rows.append((f"{key:08X}", i, idx, name, defaults[name]))
    if count:
        check(set(defaults) == {"set_tint" + label for label in CUSTOM}, "retail default names")
    n, pfhd = parts[b"PFHD"]
    names = parts.get(b"NMPT", (0, b""))[1]
    check(32*n <= len(pfhd), "PFHD span")
    wrappers = []
    for i in range(n):
        off = word(pfhd, i*32 + 20)
        end = names.find(b"\0", off)
        wrappers.append(names[off:end] if end > off else b"")
    return defaults, wrappers


def tint_names(tags):
    """Like the type-1 lookup, but with its own index for entries intersecting mask 8."""
    strings = tags.get(b"SELS", (0, b""))[1].split(b"\0")
    count, styp = tags.get(b"STYP", (0, b""))
    names = []
    for j in range(count):
        kind, idx = unpack_from("<HH", styp, 4*j)
        if kind & 8:
            names.append("NoName" if idx == 65535 else strings[idx].decode("latin1"))
    check(len(names) <= 32, "selection word")
    return names


def resolve(mask, names):
    return sorted(names[i] if i < len(names) else f"?bit{i}"
                  for i in range(32) if mask & (1 << i))


def texture_candidates(z, h, tags, wrappers, key, rows):
    """Candidate name matches in serialized tables, before overrides or cache reuse."""
    n, raw = tags.get(b"TXTR", (0, b""))
    check(n*152 <= len(raw), "TXTR span")
    txtr = [raw[i*152:i*152+128].split(b"\0")[0] for i in range(n)]
    pf = [normalized(name) for name in wrappers]
    tx = [normalized(name) for name in txtr]
    for i in range(h[9]):
        offset = word(z[0x70], i*64+16)
        end = z[0x78].find(b"\0", offset)
        check(end >= offset, "XRND name")
        name = z[0x78][offset:end]
        norm = normalized(name)
        hits = [j for j, item in enumerate(pf) if item == norm and item]
        matches = [j for j, item in enumerate(tx) if item == norm and item]
        status = ("placeholder" if name == b"NO_TEXTURE" else "no_pair" if not key else
                  "no_match" if not hits else "multiple" if len(hits) > 1 else "unique")
        rows.append((i, name.decode("latin1"), status, " ".join(map(str, hits)),
                     " ".join(map(str, matches)), wrappers[hits[0]].decode("latin1") if hits else "",
                     txtr[matches[0]].decode("latin1") if matches else ""))


def pc_slots(tags, material):
    raw = tags[b"SHDR"][1]
    count, tx = tags[b"TXTR"]
    out = []
    for slot in raw[164*material+140:164*material+142]:
        if slot == 255:
            break
        check(slot < count, "TXTR index")
        name = tx[152*slot:152*slot+128].split(b"\0")[0]
        out.append(normalized(name).decode("latin1"))
    return out


def slot_probe(name, raw, writer, character, sub, prior, expected, mesh, tags):
    """For one retained draw, supply the preceding writer's slots at the decoder boundary."""
    parse = character._parse_submeshdata3_xbox
    details = []

    def substitute(*args, **kwargs):
        info = parse(*args, **kwargs)
        slots = list(info["material_slots"])

        def block(index):
            off = info["offset_list"][index] // character._MMO_OFFSET_BLOCK_SIZE
            return info["mesh_material_offsets"][off]["converted"]

        target, parent = block(sub), block(prior)
        check(slots[parent] and not slots[target], "writer and continuation slots")
        forward = next((j for j in range(target, len(slots)) if slots[j]), "")
        details.extend([target, parent, forward])
        slots[target] = list(slots[parent])
        return dict(info, material_slots=slots)

    dest = MemoryFile(name)
    with patch.object(character, "_parse_submeshdata3_xbox", substitute), contextlib.redirect_stdout(io.StringIO()):
        writer(MemoryFile(name, raw), dest, verbose=False)
    trial, *_ = pc_layout(read_chunks(dest.data))
    check(len(details) == 3 and tags[b"MESH"] == trial[b"MESH"] and tags[b"TXTR"] == trial[b"TXTR"],
          "trial changed mesh or texture tables")
    material = word(trial[b"MESH"][1], mesh*24 + 8)
    out = pc_slots(trial, material)
    check(out == expected, "prior writer slot trial")
    return (*details, "|".join(out))


def convert(key, raw, writer, character, source, inherited, rows):
    """Pair only the writer's retained character meshes via the original ordinal."""
    name = f"{key:08X}.pax"
    dest = MemoryFile(name)
    selected = []
    decode = character.decode_xrnd_xbox_all

    def observe(*args, **kwargs):
        info = decode(*args, **kwargs)
        selected.extend(m["orig_index"] for m in info["submeshes"])
        return info

    with patch.object(character, "decode_xrnd_xbox_all", observe), contextlib.redirect_stdout(io.StringIO()):
        writer(MemoryFile(name, raw), dest, verbose=False)
    tags, masks, _, _, _ = pc_layout(read_chunks(dest.data))
    names = tint_names(tags)
    check(len(selected) == len(masks) == len(set(selected)), "retained ordinals")
    for i, sub in enumerate(selected):
        prog, original, effective, src_names = source[sub]
        material = word(tags[b"MESH"][1], 24*i+8)
        mask = word(tags[b"SHDR"][1], 164*material + 128)
        pc = resolve(mask, names)
        probe = ("", "", "", "")
        prior, texture_status, pc_textures = "", "", ""
        predicted = src_names
        if sub in inherited:
            prior, bound = inherited[sub]
            predicted = source[prior][3]
            out = pc_slots(tags, material)
            pc_textures = "|".join(out)
            texture_status = "ordered" if out == bound else "reversed" if out[::-1] == bound else "different"
            if texture_status == "different":
                probe = slot_probe(name, raw, writer, character, sub, prior, bound, i, tags)
        rows.append((f"{key:08X}", sub, prog, i, f"{original:08X}", f"{effective:08X}",
                     f"{mask:08X}", "|".join(src_names), "|".join(pc), prior, "|".join(predicted),
                     int(pc == predicted), pc_textures, texture_status, *probe))


class Program(NamedTuple):
    field: bool
    textures: list
    vertex: str
    pixel: int
    mask: int
    ops: str
    before: dict
    after: dict


def state_writes(cmds, pos):
    """Separate leading state from the caller's trailing state after 0C."""
    before, after = {}, {}
    target = before
    while cmds[pos]:
        op, length = cmds[pos:pos+2]
        if op == 12:
            target = after
        elif op == 3:
            check(length == 12, "state command size")
            slot, value = unpack_from("<II", cmds, pos+4)
            target[slot] = value
        pos += length
    return before, after


def trace_list(key, group, pairs, programs, levels, lanes, rows):
    """Track last requested states per transformed list. Unknown initial state stays blank."""
    inherited = {}
    for lod, exclude in [("all", 0), *enumerate(levels)]:
        previous, writer, state = None, None, {}
        for index, sub, selection, offset in pairs:
            if selection & exclude:
                continue
            code = programs[offset]
            if code.textures:
                writer = sub, selection, offset, code
            state.update(code.before)
            if not code.textures:
                check(writer and code.ops in ("0E-09-08-0C", "0E-09-08-0C-03", "0E-09-08"),
                      "expected a prior writer and shader-only continuation")
                parent, parent_sel, prog, first = writer
                check(group == "A" and first.ops.endswith("-08") and first.field,
                      "expected material writer with embedded draw and no trailing state")
                check(parent_sel == selection and first.mask == code.mask, "selection or tint changed")
                check(first.vertex[:-1] == code.vertex[:-1] and first.pixel == code.pixel,
                      "shader change outside position selector")
                check(len(first.textures) == (1 if code.pixel == 3 else 2), "prior stages")
                check(lanes[parent] != lanes[sub] and lanes[parent] == int(first.vertex[-1])-1
                      and lanes[sub] == int(code.vertex[-1])-1, "occupied lanes")
                if lod == "all":
                    inherited[sub] = parent, first.textures
                else:
                    check(inherited[sub][0] == parent, "LOD changed prior writer")
                rows.append((key, group, index, lod, f"{selection:08X}", sub, offset, previous, parent,
                             prog, first.vertex, code.vertex, code.pixel, lanes[parent], lanes[sub],
                             f"{code.mask:08X}", "|".join(first.textures), state.get(60, ""),
                             state.get(147, ""), code.after.get(60, ""), code.after.get(147, "")))
            state.update(code.after)
            previous = sub
    return inherited


def model(key, h, z, tags, defaults, rows):
    stats, groups, bindings, programs = Counter(), defaultdict(list), defaultdict(list), {}
    source, inherited = {}, {}
    lanes = {r[0]: r[-1] for r in inspect_skin(h, z, tags, Counter())}
    names = tint_names(tags)
    label = f"{key:08X}"
    _, levels, _ = visibility(tags)
    for kind, record in inspect(h, z, [], stats):
        if kind == "pairs":
            group, index, offset, _, prog = record
            groups[group].append((index, offset//56, word(z[0x34], offset+48), prog))
        elif kind == "bindings":
            prog, _, stage, tex, *_ = record
            check(stage == len(bindings[prog]), "nonsequential stage")
            offset = word(z[0x70], tex+16)
            raw = z[0x78][offset:].split(b"\0")[0]
            bindings[prog].append(normalized(raw).decode("latin1"))
        else:
            prog, uses, start, _, vertex, pixel, _, ops = record
            mask = word(z[0x50], prog+16)
            cmds = z[0x64]
            check(cmds[start:start+2] == b"\x0e\x04", "state prefix")
            field = cmds[start+4] == 2
            if field:
                check(cmds[start+5] == 72, "material command size")
            check(field == bool(bindings[prog]), "material/texture presence")
            check(not field or cmds[start+6] == 0, "unexpected initial tint enable")
            check(not mask or (mask.bit_count() == 1 and mask < (1 << len(names))), "tint bit range")
            check(set(ops.split("-")) <= {"0E", "02", "01", "09", "03", "08", "0C"},
                  "unexpected state or callback")
            programs[prog] = Program(field, bindings[prog], vertex, pixel, mask, ops,
                                     *state_writes(cmds, start))
            effective = mask if field else 0
            selected = resolve(effective, names)
            matches = [name for name in defaults if name in selected]
            last = matches[-1] if matches else ""
            rows["programs"].append((label, prog, uses, f"{mask:08X}", int(field),
                                     cmds[start+6] if field else "", "|".join(resolve(mask, names)),
                                     "|".join(selected), last, defaults.get(last, "")))
    for group, pairs in groups.items():
        for _, sub, _, prog in pairs:
            mask = programs[prog].mask
            effective = mask if programs[prog].field else 0
            source[sub] = prog, mask, effective, resolve(effective, names)
        inherited.update(trace_list(label, group, pairs, programs, levels, lanes, rows["prior"]))
    check(len(source) == h[6], "submesh coverage")
    return source, inherited


FIELDS = {
    "defaults": "ptx entry name_index name argb",
    "models": "key extension ptx skel type8_names ptx_names common",
    "textures": "key ptx texture name status pfhd_slots txtr_slots first_pfhd first_txtr",
    "programs": "key program uses raw_mask has_02 initial_enable raw_names effective_names last_default argb",
    "prior": ("key group index lod selection submesh program previous writer writer_program "
              "writer_vertex vertex pixel writer_lanes lanes tint_mask textures alpha_at_draw "
              "cull_at_draw alpha_tail cull_tail"),
    "converted": ("key submesh program mesh raw_mask local_mask pc_mask local_names pc_names writer "
                  "predicted_names tint_match pc_textures texture_status block prior_block next_block trial_textures"),
}


def scan(path, folder, out):
    writers, character = converters(folder) if folder else (None, None)
    archive = Bec(path)
    rows = defaultdict(list)
    files, models = {}, []
    try:
        # path_hash is an uncomplemented CRC. Equal length suffix changes cancel the common prefix.
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if data.startswith(b"PTTP"):
                files[key] = texture_file(data, key, rows["defaults"])
            elif data.startswith(b"VERS") and b"XRND" in data:
                models.append(key)
        for key in models:
            raw = archive.get(key)
            parts = read_chunks(raw)
            tags = tagged(parts)
            if b"XRND" not in tags:
                continue
            try:
                pairs = [(ext, key ^ delta) for ext, delta in DELTAS.items() if key ^ delta in files]
                check(len(pairs) <= 1, "ambiguous suffix")
                ext, pk = pairs[0] if pairs else ("", None)
                defaults, wrappers = files.get(pk, ({}, []))
                ptx = f"{pk:08X}" if pk is not None else ""
                names = tint_names(tags)
                skel = b"SKEL" in tags
                rows["models"].append((f"{key:08X}", ext, ptx, int(skel), "|".join(names),
                                       "|".join(defaults), len(set(names).intersection(defaults))))
                xrnd, = [(v, p) for t, v, _, p in parts if t == b"XRND"]
                _, h, z = parse_xrnd(xrnd[1], xrnd[0])
                textures = []
                texture_candidates(z, h, tags, wrappers, ptx, textures)
                rows["textures"].extend((f"{key:08X}", ptx, *r) for r in textures)
                source, inherited = model(key, h, z, tags, defaults, rows)
                if skel and writers:
                    convert(key, raw, writers["character"], character, source, inherited,
                            rows["converted"])
            except Exception as exc:
                raise ValueError(f"model {key:08X}: {exc}") from exc
    finally:
        archive.f.close()
    check(len(files) == 3775 and len(rows["models"]) == 1832, "expected surveyed archive")
    check(len(rows["defaults"]) == 2850 and len(rows["textures"]) == 4835, "PTX/XRND coverage")
    check(len(rows["programs"]) == 8378 and sum(r[2] for r in rows["programs"]) == 83280,
          "material coverage")
    check(sum(r[3] == "all" for r in rows["prior"]) == 170, "no-bind assignments")
    if writers:
        converted = rows["converted"]
        check(len(converted) == 2852 and all(r[4] == r[6] and r[11] for r in converted),
              "retained character tint masks")
        check(Counter(r[13] for r in converted) == {"": 2806, "ordered": 38, "different": 8},
              "prior writer texture comparison")
    out.mkdir(parents=True, exist_ok=True)
    for table, data in rows.items():
        check(all(len(row) == len(FIELDS[table].split()) for row in data), table)
        csvfile(out, "tint_" + table, FIELDS[table], data)
        print(table, len(data))
    print("PTX candidates", Counter(r[1] for r in rows["models"]))
    print("XRND texture objects", Counter(r[4] for r in rows["textures"]))
    if writers:
        print("Prior texture comparison", Counter(r[13] or "local" for r in rows["converted"]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("--pc", type=Path)
    p.add_argument("--bec", type=Path)
    p.add_argument("--converters", type=Path, help="Use the hash-pinned local character writer in memory")
    p.add_argument("--out", type=Path, default=ROOT/"build/graphics-audit/tints")
    args = p.parse_args()
    if args.converters and not args.bec:
        p.error("--converters requires --bec")
    binaries(args.xbe, args.pc)
    if args.bec:
        scan(args.bec, args.converters, args.out)


if __name__ == "__main__":
    main()
