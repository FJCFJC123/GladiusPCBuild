"""Check actor outfit selection, scene PTX callbacks, exclusion masks and material inputs in build 5558."""
import argparse
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path
from struct import pack, unpack_from

from audit_materials import inspect, normalized
from audit_protius import check, tagged, verify, visibility, word
from audit_texture_upload import chunks
from audit_tints import texture_file
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, T, path_hash
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks


CALLS = {
    # Actor and equipment paths
    0x51316: 0x50DE0, 0x51367: 0x50DE0, 0x50E44: 0x5D1A0, 0x50E98: 0x1AE8E0,
    0x50F27: 0x189810, 0x50FCD: 0x1BBFD0, 0x51002: 0x1BBFD0, 0x51049: 0x1A84E0,
    0x510CB: 0x1A84E0, 0x1A84FD: 0x1A7FD0, 0x1A8018: 0x1E48E0, 0x1A8607: 0x1E4B60,
    0x1A861D: 0x1A22E0, 0x1A8628: 0x1A7FD0, 0x1A87E1: 0x1A84E0, 0x1E6C12: 0x1E4B60,
    0xDA243: 0xD99A0, 0xDA415: 0xD99A0, 0xD9A28: 0x512D0,
    0x51338: 0x4F880, 0x51341: 0x4F840, 0x5147F: 0x4F880, 0x51492: 0x4F840,
    0x4F8BC: 0x540B0, 0x4F8F5: 0x540B0, 0x4F92E: 0x540B0, 0x4F968: 0x540B0,
    0x4F8CC: 0x78A40, 0x4F905: 0x78A40, 0x4F93E: 0x78A40, 0x78A9C: 0x1DA8A0,
    0x53F0D: 0x1A8650, 0x53F8B: 0x1E6B50, 0x51B30: 0x4F120, 0x51BEC: 0x4F120,
    0x4F19C: 0x4E940, 0x4F1F6: 0x4E920, 0x4F22E: 0x4E8E0, 0x1A5A5F: 0x1FBF10,
    # Preview and customization
    0x157CDA: 0x1C5300, 0x157E09: 0x1AE8E0, 0x157E8A: 0x1BBFD0, 0x157EA8: 0x1AE8E0,
    0x158AEF: 0x12D300, 0x158AFD: 0x12CDD0, 0x158B78: 0x12D300, 0x158B86: 0x12CDD0,
    0x15886D: 0x1C4730, 0x1588B7: 0x1C4CC0, 0x1588E4: 0x12D300, 0x1588F2: 0x12CDD0,
    0x15890A: 0x118930, 0x15891C: 0x1C5300, 0x12D311: 0x12CAE0, 0x12CDDE: 0x12CAE0,
    0x12CB11: 0x5D1A0, 0x12CB4E: 0x5D1A0, 0x12CD66: 0x5D1A0, 0x12CDB2: 0x118820,
    0x1188BE: 0x512D0,
    # Folded name hash used by both the bundle and texture caches
    0x1878E5: 0x187640, 0x1DCF81: 0x1878D0, 0x1796CD: 0x17A110, 0x1796EA: 0x1878D0,
    0x1796FA: 0x1878D0, 0x1797A8: 0x1EC600, 0x179842: 0x179220,
    # Config, callback window and actual file request
    0x1E4ACA: 0x1E5590, 0x1E5595: 0x1E5430, 0x1E55A9: 0x7A1E0, 0x7A1F5: 0x1E4D50,
    0x1E4D59: 0x274545, 0x1E4AE8: 0x13E10, 0x1E483C: 0x179BB0, 0x179BD5: 0x1AEA30,
    0x179BE7: 0x1DCF60, 0x10BBE9: 0x19F4B0, 0x10B802: 0x1E55C0, 0x10B825: 0x10B740,
    0x10B755: 0x5D610, 0x5D619: 0x274545, 0x10B836: 0x5D1A0, 0x10B880: 0x5D1A0,
    0x10B850: 0x189C90, 0x10B864: 0x189D30, 0x10B877: 0x1890F0, 0x10B893: 0x1BBFD0,
    0x10B8AC: 0x189BE0, 0x10B962: 0x1EA30, 0x10B982: 0x1AE8E0, 0x10B9AD: 0x13670,
    0x10BA88: 0x1E55C0, 0x10BAA6: 0x10B740, 0x10BAB3: 0x5D1C0, 0x10BABE: 0x5D1C0,
    0x10BAC8: 0x1C5270,
    # Incoming shader flags and material constants
    0x1CA2B: 0x514D0, 0x1CA7F: 0x1A5990, 0x1CAA3: 0x54330, 0x20B09B: 0x2A72E0,
    0x1EEF54: 0x1EEC90, 0x20A3A6: 0x1EEC90, 0x2268F7: 0x1EEC90,
    0x1EF157: 0x2A8640, 0x1EEEDD: 0x2A71E0,
}
OPS = {
    0x187659: "shr eax, 4", 0x18765C: "and ecx, 0xf", 0x1876D7: "mov eax, dword ptr [esp + eax*4]",
    0x187752: "xor eax, dword ptr [esp + ecx*4 + 0x40]", 0x1878DA: "xor ebx, ebx",
    0x1878E0: "and al, 0xdf", 0x1878E2: "xor al, bl", 0x1878EA: "shr ebx, 8", 0x1878ED: "xor ebx, eax",
    0x1DCF92: "mov ecx, dword ptr [ecx*8 + 0x4caef0]", 0x17970B: "mov ecx, dword ptr [edx*8 + 0x41e658]",
    0x179718: "cmp dword ptr [ecx + 0xc], eax", 0x179727: "mov esi, dword ptr [ecx + 0x10]",
    0x179763: "jne 0x179897", 0x179897: "inc dword ptr [esi + 8]",
    0x5D1A0: "mov eax, dword ptr [ecx + 0x20]", 0x5D1A3: "mov edx, dword ptr [eax + 0x28]",
    0x5D1A6: "test dh, dh", 0x5D1A8: "jns 0x5d1ad", 0x5D1AA: "xor al, al",
    0x5D1AD: "mov al, byte ptr [ecx + 0x9e]", 0x5D1B5: "jne 0x5d1bd",
    0x5D1B7: "mov al, byte ptr [ecx + 0x9d]", 0x50E50: "mov cl, byte ptr [0x395140]",
    0x50FC7: "push 0x341074", 0x50FFC: "push 0x341064", 0x51043: "add ecx, 0x8c",
    0x1A8616: "mov dword ptr [ebp + 0x28], eax", 0x53F04: "push 0",
    0x53F4C: "push 0x341300", 0x1E6C0A: "mov ecx, dword ptr [esp + 0x20]",
    0x1E6C0E: "push ecx", 0x1E6C0F: "push ecx", 0x1E6C1B: "mov dword ptr [esi + 0x18], eax",
    0xDA23D: "mov byte ptr [eax + 0x9e], cl", 0xDA259: "mov byte ptr [edx + 0x9e], al",
    0xDA40F: "mov byte ptr [eax + 0x9e], dl", 0xDA424: "mov byte ptr [eax + 0x9e], cl",
    0x78A65: "mov esi, 0x14", 0x78A84: "push 0x344d1c", 0x78A95: "push 1",
    0x78AA4: "or edi, eax", 0x78AA6: "cmp esi, 0x2c", 0x78AAC: "mov dword ptr [ebp + 0x14], edi",
    0x4F137: "mov eax, dword ptr [esi + 0x64]", 0x4F13E: "mov dword ptr [esi + 0xe4], eax",
    0x4F198: "lea edi, [ebp + 0x24]", 0x4F1B5: "test dword ptr [esi + 0x1b8], edx",
    0x4F1D9: "mov edx, dword ptr [ecx + 0x14]", 0x4F208: "test byte ptr [edx + 4], 2",
    0x4F217: "not eax", 0x4F219: "and ecx, eax", 0x4F224: "mov edx, dword ptr [ecx + 0x14]",
    0x4F23D: "mov ecx, dword ptr [eax + 0x14]", 0x4F240: "or dword ptr [esi + 0xe4], ecx",
    0x1A5A4B: "mov edx, dword ptr [esi + 0x58]", 0x1A5A4E: "mov dword ptr [ecx + 0x38], edx",
    0x157E84: "push 0x341074", 0x1580B6: "cmp eax, 6", 0x1580BD: "jle 0x157e63",
    0x1588CD: "mov byte ptr [edi + 0x9e], 0", 0x158B6F: "mov byte ptr [edi + 0x9e], cl",
    0x12CB47: "cmp dword ptr [esi + 8], ebp", 0x12CB56: "cmp dword ptr [esi + 0x18], edx",
    0x12CC37: "cmp ecx, 6", 0x12CD6E: "mov dword ptr [esi + 0x18], ecx",
    0x12D306: "lea esi, [ecx + 0x14]", 0x12D319: "jmp 0x118930", 0x12CDE6: "jmp 0x118930",
    0x1DCC39: "mov dword ptr [ebp + 0xc], eax", 0x1FC314: "or edx, eax",
    0x1E4AC4: "push 0x358ad0", 0x1E4ADA: "lea edi, [esi + 0xa8]",
    0x1E4AE2: "je 0x1e4ae7", 0x1E4AED: "test ebx, ebx", 0x1E4AF1: "mov eax, dword ptr [0x4caed8]",
    0x1E4AFA: "mov ecx, dword ptr [esi + 0x1c]", 0x1E4AFF: "call eax",
    0x1E4814: "mov eax, dword ptr [esi + 0xa8]", 0x179BCA: "push 0x3539ec",
    0x10BBBC: "mov dword ptr [0x4caed8], 0x10b7d0", 0x10BBC6: "mov dword ptr [0x4caedc], 0x10ba70",
    0x10BAFC: "xor ebx, ebx", 0x10BC3B: "mov dword ptr [0x4caed8], ebx",
    0x10BC41: "mov dword ptr [0x4caedc], ebx", 0x10B7DE: "mov eax, dword ptr [0x3ee8b0]",
    0x10B7F9: "mov ecx, dword ptr [eax + 0xc]", 0x10B7FC: "push 0x34e4a4",
    0x10B822: "add ecx, 0x20", 0x10B75E: "mov esi, dword ptr [esi + 0x10]",
    0x10B869: "push 0x34e4bc", 0x10B88D: "push 0x34e4b0", 0x10B98C: "je 0x10b9dd",
    0x5D1C0: "mov eax, dword ptr [ecx + 0xa4]", 0x5D1CA: "mov eax, dword ptr [ecx + 0xa0]",
    0x1EEB99: "xor edi, edi", 0x1EEBA5: "mov dword ptr [esi + 0xd00], edi",
    0x1EEF4C: "mov al, byte ptr [edi + 2]", 0x1EEC99: "movzx eax, byte ptr [ebp + 0x10]",
    0x1EECA0: "mov dword ptr [esi + 0xd00], eax", 0x1EF14A: "test byte ptr [esi + 0xd00], 2",
    0x20A388: "mov ebx, 4", 0x20A38D: "push ebx", 0x2268EE: "push 5",
    0x1CA30: "movss xmm0, dword ptr [0x33b414]", 0x1CA58: "xorps xmm0, xmm0",
    0x1CA65: "movss dword ptr [0x4b2c84], xmm0", 0x20B059: "movss xmm0, dword ptr [0x33b414]",
    0x20B076: "mov ecx, 0xa4", 0x1EF170: "mov ebx, 0x50aef8",
    0x1EF175: "movss xmm0, dword ptr [0x4b2c84]", 0x1EF17D: "ucomiss xmm0, dword ptr [0x33b410]",
    0x1EF197: "jnp 0x1ef21f", 0x1EF1A6: "movss xmm0, dword ptr [0x33ec34]",
    0x1EF1B4: "mov dword ptr [eax + 4], 0xa5", 0x1EF200: "movss xmm2, dword ptr [0x4b2c84]",
    0x1EF20C: "subps xmm1, xmm0", 0x1EF20F: "mulps xmm1, xmm2", 0x1EF212: "addps xmm0, xmm1",
    0x1EF215: "movups xmmword ptr [esi], xmm0", 0x1EF21D: "jmp 0x1ef24e",
    0x1EF231: "mov dword ptr [eax + 4], 0xa4", 0x1EF269: "mov dword ptr [eax + 4], 0xa5",
    0x1EEDFF: "movss xmm3, dword ptr [0x4b2c84]", 0x1EEE07: "ucomiss xmm3, dword ptr [0x33b414]",
    0x1EEE12: "jnp 0x1eeee2", 0x1EEE30: "movss xmm7, dword ptr [0x33b40c]",
    0x1EEEB0: "mov ecx, dword ptr [edi + 0x110]", 0x1EEEC4: "add ecx, 0x60",
}

SLOTS = {
    0x4CAED8: [0x10BBBE, 0x10BC3D, 0x1E4AF2], 0x4CAEDC: [0x10BBC8, 0x10BC43],
    0x4B2C84: [0x1CA69, 0x1EEE03, 0x1EF179, 0x1EF204], 0x4E27F0: [],
}
MASKS = ("set_Alive", "set_Wounded", "set_Dead", "set_shieldStrap", "set_shieldStraps", "set_helmetTassle")


def binary(path):
    check(hashlib.sha256(path.read_bytes()).hexdigest() == SHA, "expected build 5558")
    x = Xbe(path)
    check(x.u32(0x33C0AC) == 0x10BAE0, "scene initializer pointer")
    verify("Xbox", x.read, CALLS, OPS)
    hi, lo = ([0] + [x.u32(base + 8*i + 4) for i in range(15)] for base in (0x18765F, 0x1876DA))
    check([a ^ b for a in hi for b in lo] == T, "CRC tables")
    base, code = x.section_bytes(".text")
    for address, expected in SLOTS.items():
        hits = [base+m.start() for m in re.finditer(re.escape(pack("<I", address)), code)]
        check(hits == expected, f"literal address sites {address:08X}")
    for i, site in enumerate((0x158A4F, 0x158A6D, 0x158A88, 0x158AA3, 0x158ABE, 0x158AD9), 1):
        check(x.read(site, 7) == b"\xc6\x87\x9e\0\0\0" + bytes([i]), "outfit selection")
    for addr, value in {0x33B40C: 0.5, 0x33B410: 0.0, 0x33B414: 1.0, 0x33EC34: 0.7}.items():
        check(x.read(addr, 4) == pack("<f", value), "material and ambient weights")
    for base, pos in ((0x37FDC4, 0x1CA38), (0x50AEF8, 0x20B07B)):
        for i in range(4):
            check(x.read(pos+8*i, 8) == b"\xF3\x0F\x11\x05"+pack("<I", base+4*i), "white RGBA")
    literals = {0x341064: r"$c\%s\%s.pax", 0x341074: r"$c\%s\%s_var%02d.ptx",
                0x341098: r"$c\%sCinematic\%sCinematic.pax", 0x341300: r"$m\%s.ptx",
                0x358AD0: "PTXCallback", 0x34E4A4: "ActorName", 0x34E4BC: "_var",
                0x34E4B0: "_var0%d.ptx", 0x344D1C: "set_%s", 0x3539EC: "ptx"}
    literals.update(zip((0x340FF0, 0x340FE4, 0x340FD8, 0x341024, 0x341010, 0x340FFC), MASKS))
    for addr, string in literals.items():
        check(x.read(addr, len(string)+1) == string.encode()+b"\0", f"literal {addr:08X}")


def texture_key(raw):
    # The texture cache keeps the variant text. The later XRND comparator can strip it.
    name = raw.replace(b"\\", b"/").split(b"/")[-1].upper().replace(b".TGA", b"")
    value = 0
    for ch in name:
        value = T[(value ^ (ch & 0xdf)) & 255] ^ (value >> 8)
    return value, name.decode("latin1")


def cache_rows(files):
    for key, (_, names, _, descriptors) in files.items():
        for idx, (name, (dims, storage, digest)) in enumerate(zip(names, descriptors)):
            if name:
                value, token = texture_key(name)
                yield (hexkey(value), value & 31, token, hexkey(key), idx, dims, storage,
                       digest.hex() if digest else "")


def replace_suffix(key, old, new):
    """Cancel the old suffix, advance the shared prefix by the length difference, then add new."""
    check(len(new) >= len(old), "expected an equal or longer suffix")
    state = key ^ path_hash(old)
    for _ in range(len(new)-len(old)):
        state = T[state & 255] ^ (state >> 8)
    return state ^ path_hash(new)


def character(stem):
    return f"data/characters/{stem}/{stem}"


def suffix(number):
    return f"_var{number:02d}.ptx" if number else ".ptx"


def hexkey(key):
    return f"{key:08X}"


def bundle(data, key):
    colors, names = texture_file(data, key, [])
    spans = [(s, e) for tag, s, e, _, _ in chunks(data) if tag == b"PTDT"]
    payloads = [hashlib.sha256(data[s:e]).digest() for s, e in spans]
    descriptors = []
    for tag, start, end, _, count in chunks(data):
        if tag != b"PFHD":
            continue
        for i in range(count):
            pos = start + i*32
            width, height, size, offset = unpack_from("<HHII", data, pos+8)
            if offset in (0, 0xffffffff):
                kind, digest = ("zero" if not offset else "sentinel"), None
            else:
                check(any(s <= pos+offset and pos+offset+size <= e for s, e in spans), "inline range")
                kind, digest = "inline", hashlib.sha256(data[pos+offset:pos+offset+size]).digest()
            descriptors.append((f"{width}x{height}", kind, digest))
    check(len(descriptors) == len(names), "PFHD metadata")
    return colors, names, payloads, descriptors


def model(data):
    parts = read_chunks(data)
    tags = tagged(parts)
    if b"XRND" not in tags:
        return None
    (version, payload), = [(v, p) for t, v, _, p in parts if t == b"XRND"]
    _, header, blocks = parse_xrnd(payload, version)
    bits, _, _ = visibility(tags)
    masks = [1 << bits.index(name.encode()) if name.encode() in bits else 0 for name in MASKS]
    selections = [word(blocks[0x34], 56*i+48) for i in range(header[6])]
    hits = [sum(bool(mask & sel) for sel in selections) for mask in masks]
    objects = {}
    for i in range(header[9]):
        offset = word(blocks[0x70], 64*i+16)
        name = blocks[0x78][offset:].split(b"\0")[0]
        if name != b"NO_TEXTURE":
            objects[i] = (normalized(name), Counter())
    stats = Counter()
    for kind, row in inspect(header, blocks, [], stats):
        if kind == "bindings" and row[3]//64 in objects:
            objects[row[3]//64][1][row[2]] += 1
        if kind == "programs":
            ops = row[-1].split("-")
            check(row[-2] == 5 and ("02" not in ops or ops.index("02") < ops.index("09")),
                  "incoming shader flags")
    return objects, masks, hits, stats["programs"], len(selections)


def config(archive, models, files):
    data = archive.get(path_hash("data/config/pax.cfg")).decode("latin1")
    records = {}
    for stem, body in re.findall(r'PAX:\s*"([^"]+)"(.*?)END:', data, re.S | re.I):
        attr = {k.lower(): v for k, v in re.findall(r'ATTR:\s*"([^"]+)"\s*"([^"]*)"', body, re.I)}
        records[stem.lower()] = attr
    for stem, attrs in records.items():
        if "ptxcallback" not in attrs:
            continue
        base = character(stem)
        key = path_hash(base+".pax")
        opts = [i for i in range(1, 7) if path_hash(base+suffix(i)) in files]
        for i in range(7):
            check(replace_suffix(key, ".pax", suffix(i)) == path_hash(base+suffix(i)), "CRC substitution")
        yield (stem, attrs.get("actorname", ""), attrs["ptxcallback"], attrs.get("tintcallback", ""),
               hexkey(key), int(key in models), int(path_hash(base+".ptx") in files), " ".join(map(str, opts)))


def slot_rows(key, number, objects, base, variant):
    """Compare candidates before cache hits, runtime remaps and explicit texture pointers."""
    _, bn, _, bd = base
    _, vn, _, vd = variant
    bnorm, vnorm = ([normalized(name) for name in names] for names in (bn, vn))
    for obj, (name, commands) in objects.items():
        check(bnorm.count(name) == 1, "base candidate")
        src = bnorm.index(name)
        choices = [i for i, item in enumerate(vnorm) if name == item]
        original, before, p = bd[src]
        target, new, after, status, raw, change = "", "", "", "missing", "", ""
        if choices:
            target = choices[0]
            new, after, q = vd[target]
            raw = vn[target].decode("latin1")
            if p is not None and q is not None:
                change = int(p != q)
            status = "multiple" if len(choices) > 1 else "moved" if src != target else "same"
        yield (hexkey(key), number, obj, name.decode("latin1"), commands[0], commands[1],
               src, " ".join(map(str, choices)), status, bn[src].decode("latin1"), raw,
               original, new, before, after, change)


def compare(archive, models, files, slots):
    seen = set()
    for key, (objects, *_) in models.items():
        for ext in (".pax", ".pao"):
            bk = replace_suffix(key, ext, ".ptx")
            # Test the full unsigned variant byte range, even for a missing unnumbered file.
            for number in range(1, 256):
                vk = replace_suffix(key, ext, suffix(number))
                if vk not in files:
                    continue
                check(bk in files and vk not in seen, "absent base or ambiguous variant")
                seen.add(vk)
                bc, bn, bp, _ = files[bk]
                vc, vn, vp, _ = files[vk]
                bnorm, vnorm = ([normalized(name) for name in names] for names in (bn, vn))
                rows = list(slot_rows(key, number, objects, files[bk], files[vk]))
                slots.extend(rows)
                unique = sum(r[8] in ("same", "moved") for r in rows)
                moved = sum(r[8] == "moved" for r in rows)
                changed = [name for name in sorted(set(bc) | set(vc)) if bc.get(name) != vc.get(name)]
                yield (hexkey(key), ext[1:], number, hexkey(bk), hexkey(vk),
                       int(archive.ents[bk] == archive.ents[vk]), int(bp != vp), int(bn != vn),
                       int(bnorm != vnorm), len(objects), unique, moved, int(bool(vc)), "|".join(changed))


def variant_paths(path, variants):
    """Read candidate path strings as text. Validate both keys, including the inferred counterpart."""
    entries = re.findall(r'0x([0-9A-Fa-f]{8})\s*:\s*"([^"]+)"', path.read_text(encoding="latin1"))
    names = {int(k, 16): s for k, s in entries if path_hash(s) == int(k, 16)}
    for key, ext, number, base, vk, *_ in variants:
        left = names.get(int(key, 16))
        right = names.get(int(vk, 16))
        if left is None and right is None:
            yield key, number, vk, "unknown", "", "", ""
            continue
        end = suffix(number)
        stem = left[:-4] if left else right[:-len(end)]
        model_path, base_path, variant_path = stem+"."+ext, stem+".ptx", stem+end
        check(all(hexkey(path_hash(p)) == k for p, k in
                  ((model_path, key), (base_path, base), (variant_path, vk))), "path hash mismatch")
        source = "both" if left and right else "model" if left else "variant"
        yield key, number, vk, source, model_path, base_path, variant_path


def scan(path, out, names=None):
    archive = Bec(path)
    files, models = {}, {}
    try:
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if data.startswith(b"PTTP"):
                files[key] = bundle(data, key)
            elif data.startswith(b"VERS") and b"XRND" in data:
                row = model(data)
                if row is not None:
                    models[key] = row
        callbacks = list(config(archive, models, files))
        slots = []
        variants = list(compare(archive, models, files, slots))
        bases = {replace_suffix(k, ext, ".ptx") for k in models for ext in (".pax", ".pao")} & files.keys()
        numbered = {int(v[4], 16) for v in variants}
        tint = {k for k, (colors, *_) in files.items() if colors}
        remaining = tint - bases - numbered
        stem = character("channelerexp")
        defs = archive.get(path_hash("data/config/classdefs.tok"))
        check(re.search(rb'MESH:\s*"channelerexp"', defs, re.I), "expected class mesh")
        check(all(path_hash(stem+ext) not in archive.ents for ext in (".pax", ".pao")), "model appeared")
        aliases = [(stem+suffix(i), path_hash(stem+suffix(i))) for i in range(6)]
        check(remaining == {k for _, k in aliases} and len({archive.ents[k] for k in remaining}) == 1,
              "unpaired default tint keys")
        offsets = [(p, hexkey(k), *archive.ents[k]) for p, k in aliases]
    finally:
        archive.f.close()
    check(len(files) == 3775 and len(models) == 1832 and len(callbacks) == 11, "expected archive")
    check(len(tint) == 475 and len(tint & bases) == 115 and len(tint & numbered) == 354
          and not bases & numbered, "tinted bundle populations")
    check(sum(r[3] for r in models.values()) == 8378 and sum(r[4] for r in models.values()) == 83280,
          "program and assignment coverage")
    check(Counter(r[2] for r in variants) == {1: 92, 2: 92, 3: 92, 4: 92, 5: 23, 6: 17},
          "outfit counts")
    masks = [(hexkey(k), *map(hexkey, mask), *hits) for k, (_, mask, hits, _, _) in models.items()]
    check(Counter(r[8] for r in slots) == {"same": 2073, "moved": 70, "multiple": 4, "missing": 12},
          "normalized texture candidates")
    check(all(r[4]+r[5] > 0 for r in slots), "unreferenced variant texture object")
    check(len({r[0] for r in variants}) == 92 and sum(v[6] for v in variants) == 273
          and sum(bool(v[13]) for v in variants) == 258, "payload and DTNT comparison")
    cache = list(cache_rows(files))
    tokens, digests = defaultdict(set), defaultdict(set)
    for key, _, name, _, _, _, _, digest in cache:
        tokens[key].add(name)
        if digest:
            digests[key].add(digest)
    shared = {k for k, hashes in digests.items() if len(hashes) > 1}
    check(len(cache) == 9082 and len(tokens) == 4245 and all(len(t) == 1 for t in tokens.values()),
          "PFHD token coverage and hash collisions")
    check(len(shared) == 108 and "588C037C" in shared, "same names with different inline payloads")
    check({r[0] for r in slots if r[9] == r[10] and r[15] == 1} == {"96957955"},
          "changed inline data under an identical PFHD spelling")
    print("Distinct texture hashes, with multiple inline digests", len(tokens), len(shared))
    out.mkdir(parents=True, exist_ok=True)
    tables = {
        "cache": ("hash bucket token ptx index dimensions storage inline_sha256", cache),
        "slots": ("key outfit texture name stage0_commands stage1_commands base_index variant_indices "
                  "status base_name first_name base_dimensions dimensions base_kind kind inline_changed", slots),
        "callbacks": ("stem actor ptx_callback tint_callback expected_pax has_xrnd has_ptx variants", callbacks),
        "variants": ("key extension outfit base_ptx ptx shared_storage ptdt_changed names_changed "
                     "normalized_order_changed objects unique moved has_tints changed_tints", variants),
        "aliases": ("path key offset stored_size size", offsets),
        "masks": ("key "+" ".join(n+end for end in ("_mask", "_hits") for n in MASKS), masks),
    }
    if names:
        tables["paths"] = ("key outfit ptx source model_path base_path variant_path",
                           list(variant_paths(names, variants)))
    for name, (header, rows) in tables.items():
        check(all(len(r) == len(header.split()) for r in rows), name)
        csvfile(out, "appearance_"+name, header, rows)
        print(name, len(rows))
    print("Models with numbered bundles", len({v[0] for v in variants}))
    print("Bundle storage shared with base", sum(v[5] for v in variants))
    print("Changed PTDT, changed tint sets", sum(v[6] for v in variants), sum(bool(v[13]) for v in variants))
    print("Objects, unique name matches, moved", *(sum(v[i] for v in variants) for i in (9, 10, 11)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("--bec", type=Path)
    p.add_argument("--names", type=Path, help="Optional gcnamehashes.py path list, read as text")
    p.add_argument("--out", type=Path, default=ROOT/"build/graphics-audit/appearance")
    args = p.parse_args()
    binary(args.xbe)
    if args.bec:
        scan(args.bec, args.out, args.names)


if __name__ == "__main__":
    main()
