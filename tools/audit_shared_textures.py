"""Verify shared PTTP providers, texture cache branches and resource retirement in Xbox build 5558."""
import argparse
import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from struct import unpack_from

from audit_appearance import hexkey, model, replace_suffix, suffix, texture_key
from audit_materials import normalized
from audit_protius import check, verify
from audit_texture_upload import chunks
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from xbe import Xbe


COMMON = 0x8A7F1F21
EXTERNAL = 0xFFFFFFFF
EYE = 0x1B9E1C29
STRAPS = 0xD80C0044
SKY = 0xF798E2EF
TEETH = 0xB1D8DFDD
CALLS = {
    # Display setup, parallel PTX requests and immediate/deferred model loads.
    0x1CEB4E: 0x1BDCC0, 0x1BDE09: 0x179BB0, 0x179BD5: 0x1AEA30, 0x179BE7: 0x1DCF60,
    0x179C0D: 0x179420, 0x179C55: 0x1AEA30, 0x179C67: 0x1DCF60, 0x179C8D: 0x179420,
    0x1E483C: 0x179BB0, 0x1E487C: 0x1DB1B0, 0x1E489E: 0x179420, 0x179471: 0x1DB1B0,
    0x1DCF81: 0x1878D0, 0x1DCFF0: 0x1DB230, 0x1DD039: 0x1DC740, 0x1DC763: 0x1878D0,
    0x1DC78C: 0x1DA2A0, 0x1DC7B6: 0x1DA2A0,
    # Walk the PFHD table, normalize, look up or construct, publish and bind.
    0x179533: 0x176BC0, 0x179573: 0x1D9EB0, 0x1796CD: 0x17A110, 0x1796EA: 0x1878D0,
    0x1796FA: 0x1878D0, 0x1797A8: 0x1EC600, 0x1EC74F: 0x215510, 0x1EC79E: 0x215280,
    0x179842: 0x179220, 0x179243: 0x1878D0, 0x17926C: 0x178610, 0x179296: 0x178610,
    0x1798DF: 0x17A510, 0x17997A: 0x1DD060, 0x179B5E: 0x1DA940, 0x179B74: 0x1DA940,
    0x179B8C: 0x176C80, 0x219657: 0x20B0C0, 0x1EEF6C: 0x20A9E0,
    # Other users of the same texture cache.
    0x1791DD: 0x1ECC30, 0x1791EA: 0x179CE0, 0x17A4BA: 0x1ECDC0, 0x17A4F7: 0x179D90,
    0x179DB3: 0x1EC960, 0x179DBE: 0x178340, 0x1ECC75: 0x17A110, 0x1ECD43: 0x1EC880,
    0x1ECD70: 0x179220, 0x1ECDE5: 0x17A110, 0x1ECEBB: 0x1ECA90, 0x1ECEE2: 0x1EC120,
    0x1ECF68: 0x179220, 0x1ECB31: 0x1AE630, 0x1ECB46: 0x1AE670, 0x1ECB8B: 0x1EC960,
    # Distinguish wrapper, bundle and file references from actual reclamation.
    0x1E4982: 0x17A710, 0x17A72F: 0x17A620, 0x1E49F5: 0x1DD060, 0x1DD07F: 0x1DCDC0,
    0x1DD0FB: 0x17A110, 0x1DD115: 0x1878D0, 0x1DD125: 0x1878D0, 0x1DD18E: 0x17A620,
    0x1DD1D6: 0x1DCDC0, 0x1DCDCC: 0x1878D0, 0x17A65F: 0x17A110, 0x17A687: 0x17A580,
    0x17A58C: 0x1878D0, 0x17A68E: 0x179D00, 0x1CD566: 0x1BC4F0, 0x1BC4F0: 0x1ECBA0,
    0x1BC4F5: 0x1DCAC0, 0x1BC500: 0x1ECBA0, 0x1BC505: 0x1DCAC0, 0x1ECBF1: 0x1EC120,
    0x1EC14C: 0x176CA0, 0x1EC16A: 0x2AE5D0, 0x1EC174: 0x2198B0, 0x1EC18C: 0x20AA50,
    0x1EC19B: 0x172127, 0x1DCB0E: 0x1DA7F0, 0x1DCB14: 0x1782A0, 0x1DA81D: 0x176CA0,
    0x179A63: 0x1DB420, 0x29C3CB: 0x27363F, 0x29D67B: 0x27363F, 0x179350: 0x187620,
    0x17935C: 0x187980, 0x1DC990: 0x187620, 0x1DC99C: 0x187980, 0x1FD0D9: 0x1FCEC0,
    0x1FD114: 0x1FCF20, 0x1FD1A0: 0x1FCF80, 0x1FD1AF: 0x1FCFD0,
    0x1DCD3E: 0x1D9FF0, 0x1DCD44: 0x1D9B20, 0x1DCD4B: 0x176360,
}
OPS = {
    0x1ADEE8: "mov ecx, dword ptr [0x356104]", 0x1BDCEB: "xor ebx, ebx",
    **{a: "push ebx" for a in range(0x1BDE00, 0x1BDE04)}, 0x1BDE04: "push 0x356bac",
    0x179BEF: "test bl, bl", 0x179BF2: "jne 0x179c15",
    0x1DCF92: "mov ecx, dword ptr [ecx*8 + 0x4caef0]", 0x1DCFA0: "cmp dword ptr [ecx + 0xc], eax",
    0x1DCFAF: "mov eax, dword ptr [ecx + 0x10]", 0x1DCFB9: "inc ecx",
    0x1DCFBB: "mov dword ptr [eax + 0xc], ecx", 0x1DC7D9: "and esi, 0x1f",
    0x1E482E: "lea edx, [esi + 0x18]", 0x1E4891: "lea edx, [esi + 0x18]",
    0x179469: "test byte ptr [edi + 0x14], 8", 0x179485: "jne 0x17949a", 0x17948E: "jne 0x17949a",
    0x179490: "cmp dword ptr [edi + 0xc], 1", 0x179494: "jg 0x179b9b",
    0x179529: "lea edi, [ebx*4 + 4]", 0x17953F: "mov dword ptr [ecx], eax",
    0x1795D9: "test dh, 4", 0x1795EF: "mov dword ptr [ebp + 0x14], ecx",
    0x179647: "cmp dword ptr [eax + 0x18], 2", 0x17964B: "jne 0x1796c1", 0x179684: "cmp eax, -1",
    0x17970B: "mov ecx, dword ptr [edx*8 + 0x41e658]", 0x179718: "cmp dword ptr [ecx + 0xc], eax",
    0x179727: "mov esi, dword ptr [ecx + 0x10]", 0x179763: "jne 0x179897",
    0x1797A1: "push 0x100", 0x1EC60C: "xor esi, esi", 0x1EC627: "mov dword ptr [ebp + 8], 1",
    0x1EC6A7: "mov eax, dword ptr [edi + 0x10]", 0x1EC6AA: "cmp eax, esi", 0x1EC6AC: "jbe 0x1ec7d8",
    0x1EC6B2: "add eax, edi", 0x1EC779: "test byte ptr [ebp + 0x1d], 1",
    0x1EC7CA: "rep movsd dword ptr es:[edi], dword ptr [esi]", 0x1EC86B: "or eax, 8",
    0x1792B9: "and esi, 0x1f", 0x179897: "inc dword ptr [esi + 8]", 0x17989E: "je 0x179915",
    0x1798F7: "mov word ptr [eax + 0xe], 3", 0x1798FD: "mov dword ptr [eax + 0x10], esi",
    0x179912: "mov dword ptr [ecx + edx*4], eax", 0x1799BD: "mov dword ptr [edi + 0x24], eax",
    0x1799C7: "or ecx, 0x400", 0x179B57: "push 0x4e414d45", 0x179B6D: "push 0x4e4d5054",
    0x179B68: "mov dword ptr [ebx + 0x2c], eax", 0x179B7C: "mov dword ptr [ebx + 0x2c], eax",
    0x20A9E4: "mov eax, dword ptr [ecx + 4]", 0x20A9E9: "jne 0x20a9fd",
    0x20A9EB: "mov eax, dword ptr [0x4cf130]", 0x20A9F7: "mov ecx, dword ptr [ecx + 0xc]",
    0x20A9FA: "mov eax, dword ptr [eax + ecx*4]",
    0x179CCC: "jmp 0x1ec960", 0x179DCA: "mov word ptr [esi + 0xe], 3",
    0x1ECCBE: "mov ecx, dword ptr [ecx*8 + 0x41e658]", 0x1ECCE6: "inc dword ptr [esi + 8]",
    0x1ECE2E: "mov ecx, dword ptr [ecx*8 + 0x41e658]", 0x1ECE56: "inc dword ptr [esi + 8]",
    0x1ECED7: "test byte ptr [esi + 0x8c], 0x20", 0x17A40F: "inc dword ptr [ecx + 8]",
    0x179CEA: "inc dword ptr [eax + 0x30]", 0x179CF3: "or dword ptr [eax + 0x14], 0x100",
    0x179D0B: "dec dword ptr [eax + 0x30]", 0x179D77: "mov dword ptr [edx + 0x98], ecx",
    0x1DD063: "dec dword ptr [esi + 0xc]", 0x1DD084: "or dword ptr [esi + 0x14], 0x10",
    0x1DD0DC: "mov eax, dword ptr [ebp + 0x24]", 0x1DD0E0: "mov edi, dword ptr [ebp + 0x2c]",
    0x1DD0E5: "add edi, 0x10", 0x1DD136: "mov ecx, dword ptr [ecx*8 + 0x41e658]",
    0x1DD143: "cmp dword ptr [ecx + 0xc], eax", 0x1DD18B: "push ebx",
    0x1DD1A4: "lea edi, [edi + eax + 1]", 0x1DD1BA: "dec dword ptr [ebp + 0xc]",
    0x1DD1DB: "or dword ptr [ebp + 0x14], 0x10", 0x1DCDE8: "cmp dword ptr [esi + 0xc], eax",
    0x17A646: "jne 0x17a64b", 0x17A648: "dec dword ptr [esi + 8]", 0x17A650: "jne 0x17a6f2",
    0x17A5A8: "cmp dword ptr [esi + 0xc], eax", 0x17A693: "or dword ptr [esi + 0x8c], 0x10",
    0x1BC4FA: "jmp 0x1dccf0", 0x1BC50A: "jmp 0x1dccf0",
    0x1D9E87: "cmp ecx, dword ptr [eax + 4]", 0x1D9E9D: "and ecx, 0xfffffffe",
    0x1D9EA0: "or ecx, 2", 0x1D9EA6: "mov dword ptr [eax + 0x14], ecx",
    0x1EBF57: "cmp ecx, dword ptr [eax + 4]", 0x1EBF70: "and ecx, 0xfffffffe",
    0x1EBF73: "or ecx, 2", 0x1EBF79: "mov dword ptr [eax + 0x8c], ecx",
    0x1ECBB0: "test byte ptr [esi + 0x8c], 0xa", 0x1ECC14: "mov dword ptr [0x41e774], esi",
    0x1EC129: "test al, 0x20", 0x1EC132: "mov edi, 0x200", 0x1EC137: "test word ptr [esi + 0x1c], di",
    0x1EC13D: "test al, 8", 0x1EC160: "cmp dword ptr [esi + 0x78], -1",
    0x179A7B: "test word ptr [eax + 0xa], dx", 0x179A81: "or word ptr [eax + 0xa], dx",
    0x179A90: "or byte ptr [eax + 0xb], bl", 0x179A9B: "or byte ptr [eax + 0xb], 2",
    0x179B7F: "mov dword ptr [esi + edi - 0x10], 0x2e444e45",
    0x29C390: "mov eax, 0x41e658", 0x29C395: "mov edx, 0x20", 0x29C3C6: "push 0x29f210",
    0x29D640: "mov eax, 0x4caef0", 0x29D645: "mov edx, 0x20", 0x29D676: "push 0x29f850",
    0x29F210: "mov ecx, 0x41e658", 0x29F215: "jmp 0x179300",
    0x29F850: "mov ecx, 0x4caef0", 0x29F855: "jmp 0x1dc940",
    0x1FD0CF: "push 0x1fcd30", 0x1FD10A: "push 0x1fcca0",
    0x1FCEF5: "call ebp", 0x1FCF0D: "cmp edi, 0x20", 0x1FCF55: "call ebp",
    0x1FCF6D: "cmp edi, 0x20", 0x1FCD4A: "mov esi, dword ptr [eax + 8]",
    0x1FCCCA: "mov ecx, dword ptr [ecx + 0xc]", 0x1FCD7F: "push 0x359828",
    0x1DCAD0: "test byte ptr [esi + 0x14], 0xa", 0x1DCD00: "test byte ptr [esi + 0x14], 0xa",
}


def verify_preload(image):
    verify("Xbox", image.read, CALLS, OPS)
    root = image.read(0x356104, 32).split(b"\0")[0]
    request = image.read(0x356BAC, 64).split(b"\0")[0]
    check(image.read(0x359828, 32).split(b"\0")[0] == b"(%4d,%4d)[%4d,%4d] Ref: %3d\n",
          "listing format")
    check(root == rb"\data\texture" and request == rb"$t\xbox\common\CommonTextures.ptx", "preload")
    check(path_hash((root[1:] + request[2:]).decode("ascii")) == COMMON, "common path key")


@dataclass(frozen=True)
class Entry:
    file: int
    index: int
    position: int
    name: bytes
    release_name: bytes
    key: int
    meta: tuple  # full format word, mip word, width, height, stored length
    offset: int
    digest: str


def records(data, key):
    parts = list(chunks(data))
    check(parts[0][3] == 3, f"PTTP version at {key:08X}")
    by_tag = {tag: (s, e, n) for tag, s, e, _, n in parts}
    check(len(by_tag) == len(parts), "duplicate chunk")
    start, end, count = by_tag[b"PFHD"]
    check(start + count * 32 <= end, "short PFHD")
    if not count:
        return
    # The loader uses PFHD offsets into NMPT. Standalone release advances a string pointer.
    ns, ne, _ = by_tag[b"NMPT"]
    rs, re_, _ = by_tag.get(b"NAME", by_tag[b"NMPT"])
    check(max(ne, re_) <= start, "late string table")
    lo, hi, _ = by_tag[b"PTDT"]
    cursor = rs
    for i in range(count):
        pos = start + 32*i
        fmt, levels, _, _, w, h, size, offset, name_offset = unpack_from("<6H3I", data, pos)
        a = ns + name_offset
        name = data[a:data.index(b"\0", a, ne)]
        check(name, "empty PFHD name")
        last = data.index(b"\0", cursor, re_)
        release_name = data[cursor:last]
        cursor = last + 1
        digest = ""
        if offset not in (0, EXTERNAL):
            first = pos + offset
            check(size and lo <= first < first + size <= hi, f"inline range {key:08X}/{i}")
            digest = hashlib.sha256(data[first:first+size]).hexdigest()
        if key == COMMON and i >= 17:
            check(not any(data[pos:pos+32]), "expected two zero rows")
        yield Entry(key, i, pos, name, release_name, texture_key(name)[0],
                    (fmt, levels, w, h, size), offset, digest)


def read_archive(archive):
    files, models = {}, {}
    for key in sorted(archive.ents, key=archive.ents.get):
        data = archive.get(key)
        if data.startswith(b"PTTP"):
            files[key] = list(records(data, key))
        elif data.startswith(b"VERS") and b"XRND" in data:
            parsed = model(data)
            if parsed is not None:
                models[key] = parsed[0]
    check(len(files) == 3775 and len(models) == 1832, "expected Xbox PTTP and XRND populations")
    return files, models


def candidates(models, files, consumers):
    # Join by suffix CRC, then compare XRND names against the entire PFHD table.
    # Neither the CRC nor the command count proves an outfit was requested or drawn.
    for key, objects in models.items():
        for ext in (".pax", ".pao"):
            for number in range(7):
                ptx = replace_suffix(key, ext, suffix(number))
                if ptx not in consumers:
                    continue
                table = files[ptx]
                for entry in table:
                    if entry.offset != EXTERNAL:
                        continue
                    token = normalized(entry.name)
                    slots = [r.index for r in table if normalized(r.name) == token]
                    matches = [(i, stages) for i, (name, stages) in objects.items() if name == token]
                    counts = sum((c for _, c in matches), Counter())
                    yield (hexkey(ptx), entry.index, hexkey(entry.key), hexkey(key), ext, number,
                           "|".join(map(str, slots)), "|".join(str(i) for i, _ in matches),
                           counts[0], counts[1])


def paths(source):
    # Optional names are hints only. Verify keys without executing the Python file.
    if not source:
        return {}
    pairs = re.findall(r'0x([0-9a-fA-F]{8})\s*:\s*"([^"]+)"', source.read_text(encoding="latin1"))
    return {int(k, 16): v for k, v in pairs if path_hash(v) == int(k, 16)}


def survey(archive, files, models, names):
    rows = [r for table in files.values() for r in table]
    inline = defaultdict(list)
    external = []
    for r in rows:
        if r.digest:
            inline[r.key].append(r)
        elif r.offset == EXTERNAL:
            external.append(r)
    check(len(rows) == 9082 and sum(map(len, inline.values())) == 5974, "entry counts")
    check(sum(bool(t) for t in files.values()) == 3630, "nonempty tables")
    check([(r.file, r.index) for r in rows if r.name != r.release_name] ==
          [(COMMON, 17), (COMMON, 18)], "standalone name walk exceptions")
    common = files[COMMON]
    # Cold, successful preload hypothesis. Repeated names add a reference even without wrappers.
    owners = {}
    refs = Counter()
    for r in common:
        if r.key not in owners:
            check(r.digest, "preload first occurrence lacks payload")
            owners[r.key] = r
        refs[r.key] += 1
    check(len(common) == 19 and len(owners) == 17 and refs[SKY] == 3, "common layout")
    check(all(r.key == SKY and r.release_name == b"" for r in common[-2:]), "trailing names")
    check(sum(r.meta[-1] for r in owners.values()) == 612096, "common inline bytes")
    check({r.key for r in external} == owners.keys(), "unresolved common keys")
    hits = Counter(r.key for r in external)
    check(len(external) == 2573 and hits[EYE] == 348 and hits[STRAPS] == 210, "external counts")
    consumers = {r.file for r in external}
    physical = {(archive.ents[r.file], r.position): r for r in external}
    only = [k for k in consumers if all(r.offset == EXTERNAL for r in files[k])]
    check((len(consumers), len({archive.ents[k] for k in consumers}), len(physical),
           len(only), sum(len(files[k]) for k in only)) == (1308, 1032, 1909, 61, 72), "alias counts")
    check(sum(r.meta[-1] for r in external) == 74645184 and
          sum(r.meta[-1] for r in physical.values()) == 52651648, "declared sizes")
    differences = Counter()
    detail = []
    for r in external:
        owner = owners[r.key]
        check(inline[r.key] == [owner] and owner.name == r.name, "ambiguous inline provider")
        same = r.meta == owner.meta
        if not same:
            differences[r.key, r.meta[2], r.meta[3]] += 1
        detail.append((hexkey(r.file), r.index, r.position, *archive.ents[r.file], names.get(r.file, ""),
                       r.name.decode("latin1"), hexkey(r.key), hexkey(owner.file), owner.index,
                       *r.meta, *owner.meta, int(same)))
    check(differences == {(EYE, 64, 64): 18, (EYE, 32, 32): 4, (TEETH, 32, 32): 2, (SKY, 16, 16): 4}
          and len({r[0] for r in detail if not r[-1]}) == 26, "metadata exceptions")
    summary = [(r.index, r.name.decode("latin1"), hexkey(key), *r.meta, hits[key],
                len({s.file for s in external if s.key == key}),
                sum(n for (k, _, _), n in differences.items() if k == key), refs[key], r.digest)
               for key, r in owners.items()]
    bindings = list(candidates(models, files, consumers))
    check((len(bindings), len({r[:2] for r in bindings}), len({r[0] for r in bindings}),
           len({r[3] for r in bindings})) == (2551, 2551, 1298, 923), "model candidates")
    check(all(bool(r[7]) == bool(r[8] + r[9]) and "|" not in r[7] for r in bindings),
          "XRND object and stage counts")
    check(Counter(r[2] for r in bindings if not r[7]) ==
          {"5F8C49FA": 8, "D80C0044": 4, "F798E2EF": 1}, "unmatched objects")
    check(Counter(r[3] for r in bindings if "|" in r[6]) == {"B1325455": 8}, "ambiguous slots")
    check(Counter(r[2] for r in bindings if r[7] and r[2] in (hexkey(EYE), hexkey(STRAPS))) ==
          {"1B9E1C29": 342, "D80C0044": 206}, "eye and strap candidates")
    example = [r[1:] for r in bindings if r[0] == "B5BD42BA" and r[3] == "8208A4AE"]
    check((3, hexkey(EYE), "8208A4AE", ".pax", 0, "3", "4", 1, 0) in example and
          (5, hexkey(STRAPS), "8208A4AE", ".pax", 0, "5", "5", 1, 0) in example, "Valens example")
    return summary, detail, bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path, required=True)
    parser.add_argument("--names", type=Path, help="optional path dictionary, parsed as text")
    parser.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit/shared-textures")
    args = parser.parse_args()
    check(hashlib.sha256(args.xbe.read_bytes()).hexdigest() == SHA, "expected original build 5558")
    verify_preload(Xbe(args.xbe))
    archive = Bec(args.bec)
    try:
        files, models = read_archive(archive)
        common, refs, bindings = survey(archive, files, models, paths(args.names))
    finally:
        archive.f.close()
    paired = {(p, slot): (slots, objects) for p, slot, _, _, _, _, slots, objects, _, _ in bindings}
    counts = Counter()
    for i, row in enumerate(refs):
        slots, objects = paired.get(row[:2], ("", ""))
        status = ("no_model" if not slots else "no_object" if not objects else
                  "multiple_slots" if "|" in slots else "unique")
        refs[i] = (*row, status)
        counts[status] += 1
    tables = {
        "providers": ("slot name hash format mip width height bytes references files mismatches "
                      "cold_preload_refs inline_sha256", common),
        "references": ("ptx slot pfhd_position bec_offset compressed_size unpacked_size path name hash "
                       "provider provider_slot format mip width height bytes shared_format shared_mip "
                       "shared_width shared_height shared_bytes same_metadata binding_candidate", refs),
        "model_candidates": ("ptx slot hash model extension outfit matching_slots objects stage0 stage1",
                             bindings),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (header, rows) in tables.items():
        check(all(len(row) == len(header.split()) for row in rows), name)
        csvfile(args.out, name, header, rows)
        print(name, len(rows))
    print("Binding candidates", counts)
    print("Metadata differences", sum(not r[-2] for r in refs))
    print("Named PTX keys", len({r[0] for r in refs if r[6]}))


if __name__ == "__main__":
    main()
