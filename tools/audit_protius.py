"""Compare Xbox PAX dispatch, Protius v14 draws and local converter output without running the game."""
import argparse
import contextlib
import hashlib
import io
from collections import Counter
from pathlib import Path
from struct import unpack_from
from types import ModuleType
from unittest.mock import patch

from capstone import Cs, CS_ARCH_X86, CS_MODE_32

from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

PC_SHA = "849aff9ea2f1057ef17c0b5216dc764f2c4e1d4146a3ea7b2b7b0331e7dfa0f0"
SCRIPTS = {
    "Converter_Simple.py": "4f5e81823e1051489595c65649470ca940cf78dda8ae2694b3fa30344e2e8bf0",
    "Converter_Character.py": "c6cfa30d3317a228234bbebd2f9c893da5eeb0d6cefe044b258668741c7fc53e",
    "Converter-Arena-Map.py": "cc04ba2b9ef5dc3d37e1ebdaa51dc94bef8578d2352e9c49e8d2d6b817bf70a4",
}
ROCK = "data/mesh/misc/rocks/rock_gen_01.pax"
SAMPLES = {path_hash(ROCK): "simple", 0x41D160ED: "simple", 0xAC8CD09E: "arena",
           0xBA71411A: "arena"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def word(data, offset=0):
    return unpack_from("<I", data, offset)[0]


def converters(folder):
    # Execute only the three explicitly requested, hash-pinned research scripts.
    modules = []
    for name, sha in SCRIPTS.items():
        path = folder / name
        source = path.read_bytes()
        check(hashlib.sha256(source).hexdigest() == sha, f"unexpected converter revision {name}")
        module = ModuleType(path.stem)
        module.__file__ = str(path)
        exec(compile(source, str(path), "exec"), module.__dict__)
        modules.append(module)
    simple, character, arena = modules
    return {"simple": simple.build_pax, "arena": arena.build_pax_from_pao,
            "character": character.build_pax_protius_style}, character


class MemoryFile:
    def __init__(self, name, data=b""):
        self.name = name
        self.stem = Path(name).stem
        self.data = data

    def read_bytes(self):
        return self.data

    def write_bytes(self, data):
        self.data = bytes(data)
        return len(data)


def visibility(tags):
    """Assign bit positions only to STYP entries matching type mask 1."""
    names = tags.get(b"SELS", (0, b""))[1].split(b"\0")
    count, payload = tags.get(b"STYP", (0, b""))
    bits, levels = [], {}
    for i in range(count):
        kind, idx = unpack_from("<HH", payload, i*4)
        if not kind & 1:
            continue
        name = names[idx] if idx != 0xffff else b"NoName"
        if name.startswith(b"set_LOD"):
            level = int(name[7:])
            check(level not in levels, "duplicate LOD suffix")
            levels[level] = 1 << len(bits)
        bits.append(name)
    check(len(bits) <= 32 and set(levels) == set(range(len(levels))), "visibility bit layout")
    union = sum(levels.values())
    return bits, [union ^ levels[i] for i in range(len(levels))] or [0], union


def memberships(bits, mask):
    # Include unknown high bits instead of silently erasing them.
    return sorted((bits[i].decode("latin1") if i < len(bits) else f"?bit{i}")
                  for i in range(32) if mask & (1 << i))


def tagged(parts):
    return {tag: (n, payload) for tag, _, n, payload in parts}


def rock_check(z, dest):
    # Reconstruct the expected list directly from the original descriptor.
    off, triangles, count, kind = unpack_from("<4I", z[0x38], 4)
    check(kind == 6 and count == 281 and triangles == 160, "rock index descriptor")
    strip = unpack_from(f"<{count}H", z[0x68], off)
    expected = []
    for i in range(count-2):
        tri = strip[i:i+3]
        if len(set(tri)) == 3:
            expected.extend(reversed(tri) if i & 1 else tri)
    check(len(expected) == 3*triangles and
          tuple(expected) == unpack_from("<480H", dest[b"INDX"][1]), "rock strip expansion")
    check(word(dest[b"ELEM"][1]) == 0x1E004 and word(dest[b"VFLG"][1]) == 0x15, "rock draw")
    raw, pc = z[0x6C], dest[b"VERT"][1]
    check(len(raw) == len(pc) == 134*24, "rock vertex count")
    for i in range(0, len(raw), 24):
        check(raw[i:i+12] + raw[i+16:i+24] + b"\xff"*4 == pc[i:i+24], f"rock vertex {i//24}")


def pc_layout(parts):
    """Check the subset emitted by these writers, including the PC per-element index route."""
    tags = tagged(parts)
    check(b"XRND" not in tags and unpack_from("<H", tags[b"VERS"][1], 4)[0] == 14, "PC version")
    flags = word(tags[b"VFLG"][1])
    stride = sum(size for i, size in enumerate((12, 12, 8, 8, 4)) if flags & (1 << i))
    verts = [(n, p) for t, _, n, p in parts if t == b"VERT"]
    idx = [(n, p) for t, _, n, p in parts if t == b"INDX"]
    for n, data in verts:
        check(1 <= n <= 65536 and n*stride == len(data), "PC vertex range")
    nmesh, mesh = tags[b"MESH"]
    nelem, elem = tags[b"ELEM"]
    nsh, shaders = tags[b"SHDR"]
    check(nmesh == nelem == len(idx) and nmesh*24 == len(mesh) and nelem*8 == len(elem)
          and len(shaders) == nsh*164, "PC mesh and material sizes")
    masks = []
    for i, (count, payload) in enumerate(idx):
        n, _, material, _, group, mask = unpack_from("<6I", mesh, i*24)
        check(material < nsh and group < len(verts), "PC array index")
        check(n == count and n % 3 == 0 and word(elem, i*8) == (n << 8 | 4), "PC ELEM")
        check(len(payload) == ((2*n+3) & ~3), "PC INDX byte length")
        check(max(unpack_from(f"<{n}H", payload), default=-1) < verts[group][0], "PC vertex index")
        masks.append(mask)
    return tags, masks, f"{flags:02X}", " ".join(str(n) for n, _ in verts), sum(n for n, _ in idx)


def compare_asset(key, raw, role, writers, character, levels, bits, union, masks, z, rows):
    name = Path(ROCK).name if key == path_hash(ROCK) else f"{key:08X}.pax"
    target = MemoryFile(name)
    selected = []
    decode = character.decode_xrnd_xbox_all

    def observe(*args, **kwargs):
        info = decode(*args, **kwargs)
        check(info["lod_levels"] == masks, "source mask order")
        selected.extend(m["orig_index"] for m in info["submeshes"])
        return info

    with patch.object(character, "decode_xrnd_xbox_all", observe), contextlib.redirect_stdout(io.StringIO()):
        writers[role](MemoryFile(name, raw), target, verbose=False)
    tags, pc_masks, flags, counts, indices = pc_layout(read_chunks(target.data))
    if key == path_hash(ROCK):
        rock_check(z, tags)
    rows["converted"].append((f"{key:08X}", role, len(masks), len(pc_masks), flags, counts, indices))
    if role != "character":
        return
    check(len(selected) == len(pc_masks) == len(set(selected)), "output membership")
    src_to_dst = dict(zip(selected, pc_masks))
    dst_bits, _, _ = visibility(tags)
    for j, mask in enumerate(masks):
        before = memberships(bits, mask & ~union)
        visible = not mask & levels[0]
        out = src_to_dst.get(j)
        after = memberships(dst_bits, out) if out is not None else []
        if out is None:
            status = "omitted" if visible else "other_level"
        elif not visible:
            status = "extra"
        else:
            status = "changed_sets" if before != after else "matched"
        rows["sets"].append((f"{key:08X}", j, f"{mask:08X}", f"{levels[0]:08X}",
                             "" if out is None else f"{out:08X}", status,
                             " ".join(before), " ".join(after)))


def scan(path, folder, out):
    writers, character = converters(folder) if folder else (None, None)
    rows = {"prefix": [], "converted": [], "sets": []}
    archive = Bec(path)
    try:
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if not data.startswith(b"VERS") or b"XRND" not in data:
                continue
            parts = read_chunks(data)
            chunks = tagged(parts)
            for tag, version, _, payload in parts:
                if tag != b"XRND":
                    continue
                prefix, h, z = parse_xrnd(payload, version)
                bits, levels, union = visibility(chunks)
                check(version == 1 and prefix == levels, f"LOD prefix {key:08X}")
                masks = [word(z[0x34], i*56+48) for i in range(h[6])]
                skel = b"SKEL" in chunks
                rows["prefix"].append((f"{key:08X}", int(skel), h[6], len(prefix),
                                       " ".join(f"{m:08X}" for m in prefix)))
                if writers and (skel or key in SAMPLES):
                    role = "character" if skel else SAMPLES[key]
                    try:
                        compare_asset(key, data, role, writers, character, levels, bits, union, masks, z, rows)
                    except Exception as exc:
                        raise ValueError(f"{role} {key:08X} failed: {exc}") from exc
    finally:
        archive.f.close()
    check(len(rows["prefix"]) == 1832, "expected the surveyed archive")
    csvfile(out, "protius_prefix", "key skeleton submeshes count exclusions", rows["prefix"])
    print("XRND prefix matches by length", dict(Counter(r[3] for r in rows["prefix"])))
    if writers:
        check(Counter(r[1] for r in rows["converted"]) == {"character": 439, "arena": 2, "simple": 2},
              "expected all selected assets")
        csvfile(out, "protius_converted", "key writer source_meshes pc_meshes flags vertices indices",
                rows["converted"])
        fields = "key source_index mask excluded_lod0 pc_mask result source_sets pc_sets"
        csvfile(out, "protius_sets", fields, rows["sets"])
        print("PC layouts checked", dict(Counter(r[1] for r in rows["converted"])))
        changes = [r for r in rows["sets"] if r[5] in ("changed_sets", "omitted", "extra")]
        csvfile(out, "protius_differences", fields, sorted(changes))
        flagged = {r[0] for r in changes}
        print("SKEL models with differences", len(flagged))
        for result, count in sorted(Counter(r[5] for r in rows["sets"]).items()):
            print(result, count, "submeshes in", len({r[0] for r in rows["sets"] if r[5] == result}), "assets")


# Addresses in the two binaries are independent. Keep PC import slots distinct
# from Xbox SDK functions and check both links through the PC debug thunk.
XB_CALLS = {
    0x1BDDDB: 0x1DB390, 0x1DC5DE: 0x1DB340, 0x1DAB1A: 0x1DA8A0,
    0x1E457F: 0x1DAA50, 0x1E45D9: 0x219C40, 0x1FC320: 0x1EF3E0,
    0x1EF711: 0x1EF330, 0x1EF36A: 0x2AD9D0,
}
PC_CALLS = {
    0x6032CA: 0x5FB140, 0x5FB1CF: 0x5FAE50, 0x5FB125: 0x5FB510, 0x60332B: 0x6033A0,
    0x5FBCCD: 0x5FD490, 0x5FBD1B: 0x5FD650, 0x5FBFEB: 0x5FD7D0, 0x5FC085: 0x5FFDC0,
    0x60388B: 0x5F9FF0, 0x5FA072: 0x5F9BA0, 0x6038C3: 0x5FA0E0, 0x6039D3: 0x687FA0,
    0x603A24: 0x688310, 0x603BC0: 0x60D850, 0x603BF0: 0x5FCC00, 0x5FCD0E: 0x5FB460,
    0x5FB4CB: 0x4082AB, 0x6024F4: 0x602220, 0x602520: 0x6025C0, 0x602586: 0x602840,
    0x602574: 0x602720, 0x602785: 0x6027A0, 0x60288D: 0x6027A0, 0x602822: 0x60D370,
    0x60D3DF: 0x62A640, 0x60D423: 0x688520, 0x60D4B8: 0x60DBD0,
    0x60DBFE: 0x604D50, 0x60DC07: 0x604D20,
}
XB_OPS = {
    0x1BDDCF: "push 0x1bc580", 0x1BDDD4: "push 0x444e5258",
    0x1DB39A: "mov dword ptr [eax + 8], ecx", 0x1DB39D: "mov dword ptr [eax + 0xc], edx",
    0x1DB376: "cmp dword ptr [eax + 8], ecx", 0x1DB38A: "jmp dword ptr [eax + 0xc]",
    0x1BC58B: "mov dword ptr [edx + 0x4c], eax", 0x1BC58E: "cmp dword ptr [ecx + 8], 1",
    0x1BC596: "lea eax, [eax + ecx*4 + 4]", 0x1BC59A: "mov dword ptr [edx + 0x4c], eax",
    0x1DC535: "cmp word ptr [edi + 4], 0xe", 0x1DC400: "mov dword ptr [esi + 0x34], edi",
    0x1DC43C: "mov dword ptr [esi + 0x30], edi", 0x1DC41E: "cmp eax, 0x494e4458",
    0x1DC423: "je 0x1dc60f", 0x1DC5BF: "cmp eax, 0x56455254", 0x1DC5C4: "je 0x1dc60f",
    0x1DC5C6: "cmp eax, 0x56464c47", 0x1DC5CB: "jne 0x1dc5db", 0x1DC5CD: "jmp 0x1dc60f",
    0x1E4587: "cmp dword ptr [eax + 0x4c], ebx", 0x1E458D: "mov dword ptr [esi + 0x28], ebx",
    0x1E45CB: "mov eax, dword ptr [edx + 0x4c]", 0x1DAB1F: "mov dword ptr [esi + edi*4 + 0x7c], eax",
    0x1FC304: "mov ecx, dword ptr [ebp + 0xa0]", 0x1FC30A: "mov edx, dword ptr [ebp + ecx*4 + 0x7c]",
    0x1FC30E: "mov eax, dword ptr [ebp + 0x38]", 0x1FC314: "or edx, eax",
    0x1EF5BA: "test dword ptr [ecx + 0x30], eax", 0x1EF5C1: "jne 0x1ef74e",
}
PC_OPS = {
    0x5FB99A: "cmp eax, 0xe", 0x5FBAC7: "mov dword ptr [eax + 0x18], ecx",
    0x5FBB6F: "mov dword ptr [eax + 0x30], ecx", 0x5FBBA7: "mov dword ptr [eax + 0x34], ecx",
    0x5FBC37: "mov word ptr [ebp - 0x2e], ax", 0x5FBC86: "mov dword ptr [eax + 8], ecx",
    0x5FBC90: "mov word ptr [eax + 0xc], cx", 0x5FBC9B: "mov word ptr [eax + 0xe], cx",
    0x5FBD05: "mov dword ptr [eax + 0xc], ecx", 0x5FBF95: "cmp dword ptr [ebp - 0x24], 1",
    0x5FBF99: "jle 0x5fc007", 0x5FBFFC: "mov dword ptr [edx + ecx*8 + 4], eax",
    0x5FC075: "mov dword ptr [eax + edx*8 + 4], ecx",
    0x5F9CBA: "mov cl, byte ptr [eax + 0x8c]", 0x5F9D80: "mov cl, byte ptr [eax + 0x94]",
    0x5F9DC6: "mov dl, byte ptr [ecx + 0x9c]", 0x5F9E0F: "mov ecx, dword ptr [eax + 0x84]",
    0x687CAB: "mov dword ptr [eax*4 + 0xa64ea0], ecx", 0x687CB8: "mov dword ptr [eax*4 + 0xa64f28], ecx",
    0x5FC92E: "mov eax, dword ptr [eax*4 + 0xa64f28]",
    0x603B68: "mov ecx, dword ptr [eax + edx + 8]", 0x603B78: "mov dword ptr [edx + 8], eax",
    0x603B96: "mov ecx, dword ptr [eax + edx + 0x10]", 0x603BA6: "mov dword ptr [edx], eax",
    0x603BB4: "lea ecx, [edx + eax*8]", 0x603BBA: "mov dword ptr [edx + 4], ecx",
    0x603BE0: "mov edx, dword ptr [eax + edx + 0x14]", 0x603BE4: "mov dword ptr [esi + ecx + 0x20], edx",
    0x4082AB: "jmp 0x51ab80", 0x51ABB9: "mov ax, word ptr [ecx + edx*4 + 2]",
    0x5FB4BE: "and eax, ecx", 0x5FB4EF: "shl eax, 1",
    0x5FCD1F: "mov dword ptr [ecx + eax*4 + 0x34], edx", 0x5FCE7A: "xor edx, dword ptr [ebp - 0x34]",
    0x602508: "mov ecx, dword ptr [eax + 0x58]", 0x602511: "mov edx, dword ptr [edx + 0x30]",
    0x602514: "or edx, dword ptr [eax + ecx*4 + 0x34]", 0x6027CE: "mov edx, dword ptr [eax + edx + 0x20]",
    0x6027D2: "and edx, dword ptr [ecx + 4]", 0x6027D7: "jne 0x602827",
    0x604D42: "and eax, 0xff", 0x604D72: "shr eax, 8",
    0x60DBF2: "mov ecx, dword ptr [eax + 4]", 0x60DBF6: "push 0x1403",
    0x60DC0D: "call dword ptr [0xa760b8]",
}


def verify(label, read, calls, ops):
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)
    for site, expected in {**ops, **{a: f"call {t:#x}" for a, t in calls.items()}}.items():
        _, _, op, arg = next(decoder.disasm_lite(read(site, 15), site, 1))
        check(f"{op} {arg}" == expected, f"{label} {site:08X} expected {expected}, got {op} {arg}")
    print(label, len(calls), "direct calls and", len(ops), "other instructions checked")


def verify_pc(path):
    import pefile
    data = path.read_bytes()
    check(hashlib.sha256(data).hexdigest() == PC_SHA, "expected the original Protius PE")
    with pefile.PE(data=data, fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        imports = {i.address: i.name for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports}
        check(imports.get(0xA760B8) == b"glDrawElements", "unexpected PC draw import")
        base = pe.OPTIONAL_HEADER.ImageBase
        check(unpack_from("<5I", pe.get_data(0x949CA0-base, 20)) == (12, 12, 8, 8, 4), "component sizes")
        verify("PC", lambda a, n: pe.get_data(a-base, n), PC_CALLS, PC_OPS)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("--pc", type=Path, help="Original Protius executable")
    p.add_argument("--bec", type=Path, help="Surveyed Xbox archive")
    p.add_argument("--converters", type=Path, help="Execute pinned local scripts for an in-memory comparison")
    p.add_argument("--out", type=Path, default=ROOT/"build/graphics-audit/protius")
    args = p.parse_args()
    if args.converters and not args.bec:
        p.error("--converters requires --bec")
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        p.error("expected original build 5558 default.xbe")
    verify("Xbox", Xbe(args.xbe).read, XB_CALLS, XB_OPS)
    if args.pc:
        verify_pc(args.pc)
    if args.bec:
        args.out.mkdir(exist_ok=True, parents=True)
        scan(args.bec, args.converters, args.out)


if __name__ == "__main__":
    main()
