"""Trace Xbox atlas ownership, UI texture switches and alternate sources in build 5558."""
import argparse
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path
from struct import unpack_from

import numpy as np
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from PIL import Image

from audit_appearance import hexkey, texture_key
from audit_protius import check, verify
from audit_shared_textures import records
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from fx_archive import pack_members
from xbe import Xbe


CALLS = {
    # Preload and acquire, then release and retire.
    0x6DCE8: 0x179C30, 0x6DD04: 0x179C30, 0x6DD15: 0x179C30, 0x100F79: 0x179C30,
    0x179C67: 0x1DCF60, 0x179C8D: 0x179420, 0x179573: 0x1D9EB0, 0x1796CD: 0x17A110,
    0x1797A8: 0x1EC600, 0x179842: 0x179220, 0x11D760: 0x17A440, 0x17A4BA: 0x1ECDC0,
    0x1ECDE5: 0x17A110, 0x1ECEBB: 0x1ECA90, 0x17A72F: 0x17A620, 0x1DD18E: 0x17A620,
    0x17A687: 0x17A580, 0x17A68E: 0x179D00, 0x1ECBF1: 0x1EC120, 0x1EC16A: 0x2AE5D0,
    0x1EC19B: 0x172127, 0x1DD1D6: 0x1DCDC0,
    # File fallback, optional active pack and basename probe.
    0x1DB2A0: 0x1AE630, 0x1DB2B2: 0x1AE670, 0x1ECB31: 0x1AE630, 0x1ECB46: 0x1AE670,
    0x1AE64E: 0x1AE440, 0x1AE67E: 0x1FA620, 0x1AE68A: 0x1E5DE0, 0x1AE692: 0x1E5E00,
    0x1AE757: 0x1AE440, 0x1AE465: 0x1ADE00, 0x1AE474: 0x1C8990, 0x1AE5BB: 0x1C8CC0,
    0x1AE5CB: 0x1C8E50, 0x1FA621: 0x1E5B10, 0x1FA650: 0x1E60F0, 0x1FA65D: 0x1E5F50,
    0x1FA665: 0x1E5AB0, 0x1E61D1: 0x274545,
    # Regional UI and the School override.
    0x4220F: 0x11FEC0, 0x42218: 0x11E2F0, 0x429E9: 0x422E0, 0x429FA: 0x11FEC0,
    0x42A03: 0x11E2F0, 0x422EB: 0x274545, 0x422FF: 0x274545, 0x42318: 0x274545,
    0x42331: 0x274545, 0x12BF69: 0x11E2F0, 0x134A96: 0x11FEC0, 0x11E40A: 0x189BE0,
    0x11E458: 0x189BE0, 0x11E46D: 0x1EA30, 0x11E483: 0x1EA30, 0x11E4A5: 0x179C30,
    0x12056E: 0x1DD0C0, 0x153DDF: 0x11FEC0, 0x153DE6: 0x145150, 0x153DF0: 0x421C0,
    0x153DFF: 0x11E2F0, 0x1595ED: 0x11FEC0, 0x1595F4: 0x145E50, 0x1595FE: 0x42230,
    0x159604: 0x11E2F0, 0x145272: 0x421C0, 0x145871: 0x421C0, 0x139D86: 0x42230,
    0x13A3B3: 0x1AE8E0, 0x10D44D: 0x179C30, 0x10F1C5: 0x1DD0C0, 0x139C54: 0x179C30,
    0x13AAB8: 0x1DD0C0, 0x145174: 0x179C30, 0x1464A6: 0x1DD0C0, 0x15963D: 0x179C30,
    0x15A7B3: 0x1DD0C0,
    # Current town and the optional arena image.
    0x6E01B: 0xC9E30, 0xC9EC4: 0x1AD0D0, 0xC9ED2: 0x1AD730, 0xC9F53: 0xC9AE0,
    0xC9AFC: 0xC8E10, 0xC9F75: 0x1ACCC0, 0xC9FAF: 0x13E10, 0xC8E33: 0x274545,
    0xC8E73: 0x274545, 0xC9316: 0xC8E10, 0xC9323: 0xC8E50, 0xC8BC9: 0x230F0,
    0x13A35D: 0xC8860, 0x13A380: 0xC8860, 0x13A38D: 0x189840, 0x13A39B: 0x189810,
    0x13A3D2: 0x11D710, 0x14264C: 0x9D3F0, 0x142677: 0x117760, 0x1426A5: 0x117760,
    0x1426DB: 0x117760, 0x14270A: 0x1177E0, 0x117824: 0x6FDF0, 0x117861: 0x716E0,
    0x6FE61: 0x6FAC0,
    # Panel submission, stage state and the separate XRND table path.
    0x15DCFA: 0x117760, 0x15DD23: 0x117760, 0x15DD4B: 0x117760, 0x15DD73: 0x117760,
    0x14060D: 0x117760, 0x139197: 0x117760, 0x1177A1: 0x6FAC0, 0x1177D1: 0x71160,
    0x70D8C: 0x178DF0, 0x178E0C: 0x1EC1C0, 0x1EC206: 0x2A8770, 0x219657: 0x20B0C0,
    0x6FC05: 0x1BFE90, 0x1BFECF: 0x1BF730, 0x1BE664: 0x178DF0, 0x1BE696: 0x1C2700,
    0x71286: 0x1C2700,
    0x1EEF6C: 0x20A9E0, 0x1BE6BB: 0x178DF0, 0x71253: 0x178DF0,
}
OPS = {
    0x1794A6: "mov dword ptr [0x41e644], esi", 0x1BF774: "mov dword ptr [eax + 0x1c], ecx",
    0x1BE65D: "mov ecx, dword ptr [esi + 0x1c]", 0x1C2710: "mov edx, dword ptr [0x41e640]",
    0x1D9EBF: "jb 0x1d9ed2", 0x1D9ED8: "mov edx, dword ptr [eax + 0x40]",
    0x1D9EDF: "or dword ptr [ecx + 0x14], 0x80", 0x1D9EE6: "mov dword ptr [ecx + 0x30], 0",
    0x179763: "jne 0x179897", 0x179897: "inc dword ptr [esi + 8]",
    0x1797CE: "cmp dword ptr [ebp + 0x10], ebx", 0x1797D1: "jbe 0x1797d9",
    0x1797D3: "mov dword ptr [0x41e644], esi", 0x1797E8: "mov dword ptr [eax + 0x34], esi",
    0x1797F4: "mov dword ptr [esi + 0x94], ecx", 0x1797FA: "mov dword ptr [eax + 0x98], esi",
    0x179804: "mov dword ptr [esi + 0x98], ebx", 0x1EC621: "mov dword ptr [ebp + 0x94], esi",
    0x1EC6AC: "jbe 0x1ec7d8", 0x1EC7DC: "mov word ptr [ebp + 0xc], ax",
    0x1EC7E4: "mov word ptr [ebp + 0xe], cx", 0x1EC7F5: "mov word ptr [ebp + 0x9c], ax",
    0x1EC809: "mov word ptr [ebp + 0x9e], dx", 0x1EC814: "mov word ptr [ebp + 0x18], ax",
    0x1EC81C: "mov word ptr [ebp + 0x1a], di", 0x1EC82F: "sub dx, word ptr [ebp + 0xe]",
    0x1EC833: "or byte ptr [ebp + 0x1d], 2", 0x1EC83A: "sub edx, edi",
    0x1EC83C: "mov word ptr [ebp + 0xe], dx", 0x1EC840: "mov eax, dword ptr [0x41e644]",
    0x1EC845: "add eax, 0x74", 0x1EC84A: "mov dword ptr [ecx], edx",
    0x1EC84F: "mov dword ptr [ecx + 4], edx", 0x1EC855: "mov dword ptr [ecx + 8], edx",
    0x1EC85B: "mov dword ptr [ecx + 0xc], edx", 0x1EC861: "mov dword ptr [ecx + 0x10], eax",
    0x1ECE56: "inc dword ptr [esi + 8]", 0x17A4C9: "mov ecx, dword ptr [eax + 0x94]",
    0x17A4D3: "inc dword ptr [ecx + 0x30]", 0x17A4DC: "or dword ptr [eax + 0x14], 0x100",
    0x17A40F: "inc dword ptr [ecx + 8]", 0x17A41F: "inc dword ptr [edx + 0x30]",
    0x17A648: "dec dword ptr [esi + 8]", 0x17A650: "jne 0x17a6f2",
    0x179D0B: "dec dword ptr [eax + 0x30]", 0x179D19: "jne 0x179d40",
    0x179D2E: "mov dword ptr [eax + 0x94], 0", 0x179D77: "mov dword ptr [edx + 0x98], ecx",
    0x1DD1BA: "dec dword ptr [ebp + 0xc]", 0x1EC132: "mov edi, 0x200",
    0x1EC137: "test word ptr [esi + 0x1c], di", 0x1EC13B: "jne 0x1ec1b3",
    0x1E5ABD: "dec dword ptr [eax + 0xc]", 0x1E5DF0: "mov eax, dword ptr [eax + 8]",
    0x1E5E11: "mov eax, dword ptr [eax + 4]", 0x1E5E14: "add eax, ecx",
    0x1E5AE9: "mov dword ptr [0x4cf1dc], 0", 0x1E5AF3: "mov dword ptr [0x4cf1e0], 0",
    0x1E5AFD: "mov dword ptr [0x4cf1e4], 0", 0x1AE6BB: "rep movsd dword ptr es:[edi], dword ptr [esi]",
    0x421C0: "mov eax, dword ptr [ecx + 0x4c]", 0x421D0: "cmp dword ptr [ecx + 0x4c], 1",
    0x421F4: "mov dword ptr [ecx + 0x4c], eax", 0x4220D: "je 0x42220",
    0x42215: "mov dword ptr [esi + 0x50], edi", 0x42230: "mov eax, dword ptr [ecx + 0x50]",
    0x429F8: "je 0x42a0b", 0x42A00: "mov dword ptr [edi + 0x50], esi",
    0x42A10: "mov eax, dword ptr [ecx + 0x50]", 0x12BB56: "mov byte ptr [0x41864c], 1",
    0x134AA4: "mov byte ptr [0x41864c], bl", 0x134AB9: "jmp 0x1bc500",
    0x11E317: "mov dword ptr [0x37e57c], edi", 0x11E31D: "je 0x11fea0",
    0x11F349: "cmp edi, 3", 0x11F34C: "jne 0x11f510", 0x12057A: "jmp 0x1bc500",
    0x153DFA: "setne cl", 0x153DFD: "inc ecx", 0x145879: "jne 0x145a3d",
    0x6E011: "push 0x343c78", 0xC9EB0: "push 0x37ded4", 0xC9EE8: "add eax, -0xc",
    0xC9EF4: "jmp dword ptr [eax*4 + 0xca15c]", 0xC9FAC: "lea ecx, [edi + 0x20]",
    0xC9FB9: "mov word ptr [edi + 0x26], dx", 0xC9BB4: "mov dword ptr [esi + 0x1c], eax",
    0xC8E20: "mov eax, dword ptr [esi + 0x1c]", 0xC8E60: "mov eax, dword ptr [esi + 0x20]",
    0xC9334: "jmp 0xc8d50", 0xC8DAF: "mov dword ptr [0x410d90], edi",
    0xC8860: "mov eax, dword ptr [0x410d90]", 0xC8BB4: "mov ecx, dword ptr [ecx + 0x20]",
    0x13A36A: "push 0x34ce64", 0x13A385: "add eax, 0x20", 0x13A3BD: "je 0x13a3df",
    0x13A3DA: "mov dword ptr [0x418870], eax", 0x142680: "jge 0x1426ac",
    0x142687: "mov ecx, dword ptr [0x41886c]", 0x1426B2: "test byte ptr [edx + 0x2a], 2",
    0x1426BD: "mov ecx, dword ptr [0x418870]", 0x1426E8: "mov eax, dword ptr [0x418870]",
    0x1426EE: "push 0x3ecccccd", 0x6FDF9: "mulss xmm0, dword ptr [esp + 0x1c]",
    0x6FE39: "and esi, 0xffffff", 0x6FE3F: "shl eax, 0x18",
    0x1405EF: "mov ecx, dword ptr [0x418878]", 0x139156: "mov ecx, dword ptr [0x41887c]",
    0x13917A: "mov eax, dword ptr [0x418880]", 0x117778: "je 0x1177ac",
    0x1EC1D5: "lea eax, [esi + 0x74]", 0x1EC1E5: "cmp ecx, eax", 0x1EC1E7: "je 0x1ec240",
    0x1BE6F0: "movzx edx, word ptr [ecx + 0xe]", 0x1C2A91: "movzx ecx, word ptr [eax + 0xe]",
    0x70DBB: "movzx ecx, word ptr [eax + 0xe]", 0x70DCE: "divss xmm3, xmm0",
    0x70E0B: "movzx edx, word ptr [esi + 0xe]", 0x70E16: "add ecx, edx",
    0x1C2751: "movzx ecx, word ptr [eax + 0xe]", 0x1C2764: "divss xmm1, xmm2",
    0x1C27B4: "movzx ecx, word ptr [ecx + 0xe]", 0x1C27B8: "add edx, ecx",
    0x20B1A4: "mov dword ptr [edi + 0xc], ebp", 0x20B1A7: "mov dword ptr [edi + 4], ebx",
    0x1FBF40: "mov dword ptr [0x4cf130], eax", 0x21A8A5: "mov dword ptr [0x4cf130], eax",
    0x21A97A: "mov dword ptr [0x4cf130], edx", 0x21A9CF: "mov dword ptr [0x4cf130], ecx",
}


# Ranges end just after each return. Addresses are Xbox VAs.
# Releases are scanned up to the bundle drop or regional teardown call. Last field is slot count.
STATES = {
    "formation": (0x10D440, 0x10D632, 0x10EA80, 0x10F1C5, 31),
    "league": (0x139C30, 0x13A49A, 0x13A4A0, 0x13AAB8, 26),
    "school": (0x145150, 0x145E4E, 0x145E50, 0x1464A6, 27),
    "shop": (0x159630, 0x159687, 0x15A6B0, 0x15A7B3, 4),
    "regional": (0x11E2F0, 0x11FEB1, 0x11FEC0, 0x12056E, 28),
    "base": (0x12BB40, 0x12BF70, 0x133E00, 0x134A96, 49),
}
FOLDERS = ("classes/large", "gui", "gui/exp", "gui/imp", "gui/nor", "gui/ste",
           "gui/tourns", "gui/menus", "buttons", "hud", "swingmeter")
REGIONS = ("exp", "imp", "nor", "ste")
HUD = 0x1B2C9B41
SCHOOL = 0xA60AB03C
SHOP = 0x1FC388CE
LEAGUE = 0x7FF76CCB
MENU = 0xCD3033C7


def wrapper_sites(image):
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)

    def instructions(start, end):
        ins = list(decoder.disasm_lite(image.read(start, end-start), start))
        check(ins[-1][0] + ins[-1][1] == end, "incomplete instruction range")
        return ins

    def literal(address):
        return image.read(address, 128).split(b"\0")[0].decode("ascii")

    check(tuple(literal(a) for a in (0x34A1B4, 0x34A1B0, 0x34A1AC, 0x34A1A8)) == REGIONS,
          "region strings")
    check(literal(0x34F638) == "$t\\bundles\\InterfaceModule_LoadRegional_", "regional bundle")
    for state, (start, end, release, stop, count) in STATES.items():
        ins = instructions(start, end)
        writes, drops = {}, {}
        for i, (site, _, op, arg) in enumerate(ins):
            if (op, arg) != ("call", "0x11d710"):
                continue
            # Retained EAX into a global wrapper slot. Indirect paths use a constructed name.
            store, slot = next((a, int(m[1], 16)) for a, _, o, s in ins[i+1:i+7] if o == "mov"
                               and (m := re.fullmatch(r"dword ptr \[(0x41[0-9a-f]{4})\], eax", s)))
            push = next(s for _, _, o, s in reversed(ins[:i]) if o == "push")
            if push == "eax":
                stem = next(literal(int(s, 16)) for _, _, o, s in reversed(ins[:i])
                            if o == "push" and re.fullmatch(r"0x3[3-7][0-9a-f]{4}", s)
                            and literal(int(s, 16)) != ".tga")
                path = ""
            else:
                path = literal(int(push, 16)).lower().replace("\\", "/")
                check(path.startswith("$t/") and path.endswith(".tga"), "UI path")
                path, stem = "data/texture/" + path[3:], ""
            check(slot not in writes, "duplicate UI slot")
            writes[slot] = site, store, path, stem
        ins = instructions(release, stop)
        for i, (site, _, op, arg) in enumerate(ins):
            if (op, arg) != ("call", "0x17a710"):
                continue
            load, slot = next((a, int(m[1], 16)) for a, _, o, s in reversed(ins[:i]) if o == "mov"
                              and (m := re.fullmatch(r"ecx, dword ptr \[(0x41[0-9a-f]{4})\]", s)))
            check(site-load <= 31 and slot not in drops, "release source")
            drops[slot] = load, site
        check(writes.keys() == drops.keys() and len(writes) == count, state)
        for slot, (site, store, path, stem) in writes.items():
            yield state, slot, site, store, *drops[slot], path, stem


def variants(state, slot, path, stem):
    if path:
        yield "literal", path
    elif slot == 0x418870:
        # The active arena is selected at runtime. Its paths are in the arenas table.
        yield "tournament", ""
    else:
        regions = ("imp", "nor") if state == "school" else REGIONS
        for region in regions:
            if stem in ("frame_back_left", "frame_back_right") and region != "ste":
                continue
            if stem in ("orn_school7", "orn_school8") and region != "imp":
                continue
            folder = "classes/large" if stem == "empty" else "gui/" + region
            yield region, f"data/texture/{folder}/{stem.lower()}{region[0]}.tga"


def scan(archive):
    files, atlases, packs = {}, {}, {}
    for key in sorted(archive.ents, key=archive.ents.get):
        data = archive.get(key)
        if data.startswith(b"PTTP"):
            table = list(records(data, key))
            files[key] = table
            if len(table) >= 2 and table[1].offset == 0:
                atlases[key] = [(r, *unpack_from("<HH", data, r.position+4)) for r in table]
        elif data.startswith(b"PAK1"):
            members = pack_members(data)
            packs[key] = set(members)
    check(len(files) == 3775 and len(atlases) == 11, "PTTP population")
    check(len(packs) == 119 and sum(map(len, packs.values())) == 3479, "pack population")
    return files, atlases, packs


def decode(data, row):
    fmt, levels, w, h, size = row.meta
    check(fmt in (0x4100, 0x4300) and not levels, "expected single-level BC1 or BC3")
    width, height = (max(4, 1 << (n-1).bit_length()) for n in (w, h))
    first = row.position + row.offset
    codec = 1 if fmt == 0x4100 else 3
    check(row.digest and size >= width*height // (2 if codec == 1 else 1), "BC span")
    decoded = Image.frombytes("RGBA", (width, height), data[first:first+size], "bcn", codec)
    return np.asarray(decoded, dtype=np.int16)


def errors(page, single, x, y, w, h):
    # Compare only pixels valid in both images. All hypotheses use the same local pixels.
    height, width = page.shape[:2]
    origin = height-y-h
    left, right = 0, min(w, width-x)
    top, bottom = max(0, -origin), min(h, height-y)
    check(left < right and top < bottom, "empty comparison")
    sample = single[top:bottom, left:right]

    def mae(u, v):
        rect = page[v+top:v+bottom, u+left:u+right]
        check(rect.shape == sample.shape, "comparison bounds")
        return float(np.abs(rect - sample).mean())

    return ((bottom-top)*(right-left), mae(x, origin), mae(x, y),
            mae(min(x, width-w), max(0, origin)))


def compare(archive, files, atlases, packs):
    inline, uses = defaultdict(list), defaultdict(list)
    for table in files.values():
        for row in table:
            if row.digest:
                inline[row.key].append(row)
    pages, aliases, scores = [], [], []
    names, paths = set(), set()
    for key, table in sorted(atlases.items()):
        data = archive.get(key)
        bundle = table[0][0].name.decode("ascii").lower().removesuffix("_1.tga") + ".ptx"
        check(path_hash("data/texture/bundles/" + bundle) == key, "bundle stem")
        names.add(bundle)
        check(len({r.key for r, _, _ in table}) == len(table), "duplicate key inside atlas")
        owner = None
        for r, x, y in table:
            check(r.name == r.release_name and r.meta[:2] == (0x4300, 0), "atlas name or format")
            token = r.name.decode("ascii")
            names.add(token.lower())
            w, h = r.meta[2:4]
            if r.offset:
                check(inline[r.key] == [r], "page name also supplied elsewhere")
                owner = r
                page = decode(data, owner)
                height, width = page.shape[:2]
                check((width, height) == (w, h), "unexpected page padding")
                pages.append((hexkey(key), bundle, r.index, token, hexkey(r.key),
                              width, height, r.meta[-1], r.digest))
                continue
            check(owner is not None and r.meta[-1] == 0, "unowned alias or stored bytes")
            uses[r.key].append((key, r.index, owner.index))
            source, = [v for v in inline[r.key] if len(files[v.file]) == 1]
            check(source.name.lower() == r.name.lower() and source.meta[2:4] == (w, h),
                  "standalone name or dimensions")
            candidates = (f"data/texture/{d}/{token.lower()}" for d in FOLDERS)
            path, = [v for v in candidates if path_hash(v) == source.file]
            paths.add(path)
            extra = [s for s in inline[r.key] if s != source]
            check(all(s.file == MENU and s.meta[2:4] == (w, h) for s in extra), "other provider")
            single = decode(archive.get(source.file), source)
            n, actual, raw_y, shifted = errors(page, single, x, y, w, h)
            signed = height-y-h
            stored = signed & 0xFFFF
            edge = "right" if x+w > width else "top" if signed < 0 else "inside"
            check(0 <= x and x+w <= width+1 and signed >= -1, "atlas rectangle")
            scores.append((edge, actual, raw_y, shifted))
            aliases.append((hexkey(key), r.index, owner.index, token, hexkey(r.key), x, y, w, h,
                            width, height, signed, stored, x/width, (x+w)/width, stored/height,
                            (stored+h)/height, edge, hexkey(source.file), path, hex(source.meta[0]),
                            int(r.name == source.name), "|".join(hexkey(s.file) for s in extra),
                            n, round(actual, 6), round(raw_y, 6), round(shifted, 6)))
    check((len(pages), len(aliases), len(uses), len(paths)) == (19, 533, 532, 532), "atlas census")
    check(sum(p[7] for p in pages) == 3915776, "page bytes")
    check(not any(members & names for members in packs.values()), "matching member in pack")
    check(Counter(r[17] for r in aliases) == {"inside": 520, "right": 10, "top": 3}, "edge counts")
    check([(r[0], r[1]) for r in aliases if r[12] == 65535] ==
          [("7FF76CCB", i) for i in (60, 61, 62)], "unsigned origin")
    check(Counter(r[20] for r in aliases) == {"0x4300": 461, "0x4100": 72}, "standalone formats")
    check(sum(bool(r[22]) for r in aliases) == 6 and sum(r[21] for r in aliases) == 274,
          "inline alternatives")
    check(uses[0xDEAEAB3E] == [(HUD, 90, 0), (SCHOOL, 30, 0)], "shared HUD alias")
    inside = [(a, b) for e, a, b, _ in scores if e == "inside"]
    check(sum(a < b for a, b in inside) == 513 and all(a <= b for a, b in inside),
          "in-bounds decoded alignment")
    check(all(a < c for e, a, _, c in scores if e != "inside"), "edge overlap alignment")
    print("Mean absolute error per alias, transformed and original Y", np.mean(inside, axis=0))
    print("In-bounds lower, equal, exact", sum(a < b for a, b in inside),
          sum(a == b for a, b in inside), sum(a == 0 for a, _ in inside))
    print("Edge overlaps lower than shifted rectangle", sum(a < c for e, a, _, c in scores if e != "inside"))
    return pages, aliases, uses


def routes(image, files, uses):
    sites = list(wrapper_sites(image))
    rows = []
    for state, slot, request, write, load, release, path, stem in sites:
        for variant, candidate in variants(state, slot, path, stem):
            addresses = [hexkey(a) for a in (slot, request, write, load, release)]
            if not candidate:
                rows.append((state, *addresses, variant, "", "", "", ""))
                continue
            key = path_hash(candidate)
            record, = files[key]
            check(record.digest and record.key == texture_key(candidate.encode("ascii"))[0], candidate)
            options = "|".join(f"{k:08X}/{i}/{p}" for k, i, p in uses.get(record.key, []))
            rows.append((state, *addresses, variant, candidate, hexkey(key), hexkey(record.key), options))
    check(len({s[1] for s in sites}) == 165 and len(rows) == 271, "UI wrapper pairings")
    check(len({r[8] for r in rows if r[8]}) == 270, "distinct archive paths")
    check([r[1] for r in rows if not r[7]] == ["00418870"], "runtime tournament path")
    check([r[-1] for r in rows if r[0] == "shop"] ==
          [f"1FC388CE/{i}/{p}" for i, p in ((2, 0), (3, 0), (1, 0), (5, 4))], "shop bindings")
    check([r[-1] for r in rows if r[6] == "nor" and 0x418878 <= int(r[1], 16) <= 0x418880] ==
          [f"7FF76CCB/{i}/33" for i in (60, 61, 62)], "League edge bindings")
    matches = Counter(r[0] for r in rows if r[-1])
    check(matches == {"base": 48, "regional": 106, "formation": 31, "league": 43,
                      "school": 37, "shop": 4}, "UI atlas routes")
    check([r[1] for r in rows if r[7] and not r[-1]] == ["0041862C"], "standalone-only name")
    check([r[1] for r in rows if "|" in r[-1]] == ["0041889C"], "shared atlas candidate")
    print("Requests with atlas candidates", matches)
    return rows


def arena_routes(image, archive, files, uses):
    def string(a):
        return image.read(a, 80).split(b"\0")[0].decode("ascii")

    check(string(0x343C78).lower() == "$d\\config\\world.tok", "world input")
    check(string(0x34CE64) == "$t\\gui\\tourns\\tourn_" and string(0x342428) == ".tga",
          "tournament path")
    for i, keyword in enumerate(("TOWN", "ARENA")):
        addr, code = unpack_from("<II", image.read(0x37DED4+8*i, 8))
        check(string(addr) == keyword and code == 12+i, "town keyword")
    check(unpack_from("<II", image.read(0xCA15C, 8)) == (0xC9EFB, 0xC9F62), "town switch")
    world = archive.get(path_hash("data/config/world.tok")).decode("latin1")
    rows, found = [], set()
    region = town = ""
    for tag, value in re.findall(r'^(REGION|TOWN|ARENA)\s+"([^"]+)"', world, re.M):
        if tag == "REGION":
            region = value
            continue
        if tag == "TOWN":
            town = value
            continue
        check(town and region, "arena without town or region")
        league = path_hash(f"data/towns/leagues/{value}_leagues.tok")
        check(league in archive.ents, "league key")
        path = f"data/texture/gui/tourns/tourn_{value.lower()}.tga"
        key = path_hash(path)
        present = key in archive.ents
        index = page = ""
        if present:
            record, = files[key]
            check(record.digest and record.key == texture_key(path.encode("ascii"))[0], "tournament")
            (bundle, index, page), = uses[record.key]
            check(bundle == LEAGUE, "expected League page")
            found.add(index)
        rows.append((region, town, value, hexkey(league), path, hexkey(key), int(present), index, page))
        town = ""
    check(len(rows) == len({r[2].lower() for r in rows}) == 44, "arena count")
    check(sum(r[6] for r in rows) == len(found) == 18, "tournament images")
    check(Counter(r[0] for r in rows if r[6]) ==
          {"Expanse": 2, "Imperia": 6, "Nordagh": 6, "Steppes": 4}, "regional tournament images")
    return rows


def remaining_sites(image, aliases, ui, arenas):
    """Separate untraced names from the selected UI roots. Byte matches are leads only."""
    linked = {tuple(opt.split("/")[:2]) for row in ui for opt in row[-1].split("|") if opt}
    linked.update((hexkey(LEAGUE), str(r[7])) for r in arenas if r[6])
    check(len(linked) == 288, "distinct UI candidates")
    sections = {name: (va, image.data[off:off+raw]) for name, va, _, off, raw, _ in image.sections}
    base, strings = sections[".rdata"]
    text, code = sections[".text"]
    literals, sites = defaultdict(list), defaultdict(list)
    for m in re.finditer(rb"[\x20-\x7e]{4,}\x00", strings):
        name = m[0][:-1].decode("ascii").lower().replace("\\", "/")
        if name.startswith("$t/"):
            literals["data/texture/" + name[3:]].append(base + m.start())
    for m in re.finditer(b"\x68(?=....)", code, re.S):
        addr = unpack_from("<I", code, m.start()+1)[0]
        if base <= addr < base + len(strings):
            sites[addr].append(text + m.start())
    result = []
    for row in aliases:
        key, index, page, name, value = row[:5]
        if (key, str(index)) in linked:
            continue
        path = row[19]
        addresses = literals[path]
        matches = [site for addr in addresses for site in sites[addr]]
        result.append((key, index, page, name, value, path, "|".join(map(hexkey, addresses)),
                       "|".join(map(hexkey, matches))))
    check(len(result) == 245 and sum(bool(r[-1]) for r in result) == 82, "remaining names")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit/atlases")
    args = parser.parse_args()
    check(hashlib.sha256(args.xbe.read_bytes()).hexdigest() == SHA, "expected original build 5558")
    image = Xbe(args.xbe)
    verify("Xbox", image.read, CALLS, OPS)
    archive = Bec(args.bec)
    try:
        files, atlases, packs = scan(archive)
        pages, aliases, uses = compare(archive, files, atlases, packs)
        ui = routes(image, files, uses)
        arenas = arena_routes(image, archive, files, uses)
        remaining = remaining_sites(image, aliases, ui, arenas)
        league = {int(r[1]) for r in aliases if r[0] == hexkey(LEAGUE)}
        menu_slots = {int(opt.split("/")[1]) for r in ui for opt in r[-1].split("|")
                      if opt.startswith("7FF76CCB/")}
        check(len(menu_slots) == 43 and menu_slots | {r[7] for r in arenas if r[6]} == league,
              "League slot coverage")
    finally:
        archive.f.close()
    tables = {
        "remaining": ("ptx slot page name hash path literals possible_pushes", remaining),
        "arenas": ("region town arena league_key tournament_path candidate_key in_bec slot page", arenas),
        "pages": ("ptx bundle slot name hash width height bytes sha256", pages),
        "aliases": ("ptx slot page name hash x y width height page_width page_height mathematical_y "
                    "stored_y u0 u1 v0 v1 edge standalone path format same_spelling extra_inline "
                    "compared_pixels mae_transformed mae_raw_y mae_shifted", aliases),
        "interface": ("state wrapper request store load release variant path standalone hash "
                      "candidate_bundle_slot_page", ui),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (header, rows) in tables.items():
        check(all(len(row) == len(header.split()) for row in rows), name)
        csvfile(args.out, name, header, rows)
        print(name, len(rows))


if __name__ == "__main__":
    main()
