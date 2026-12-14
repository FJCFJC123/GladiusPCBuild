"""Compare a local Xbox XBE with user-supplied x86 COFF libraries, without linking them."""
import argparse
import hashlib
import struct
from collections import defaultdict
from pathlib import Path

from audit_xbe_graphics import ROOT, SHA, csvfile
from xbe import Xbe

LIBRARIES = (("D3D", "d3d8.lib", b"D3D8"), ("D3DX", "d3dx8.lib", b"D3DX8"),
             ("XGRPH", "xgraphics.lib", b"XGRAPHC"))
DISPATCH = 0x002B71B0


def objects(data):
    """Iterate standard i386 objects, skipping archive indexes and other formats."""
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("Expected a COFF archive")
    pos = 8
    while pos < len(data):
        if data[pos+58:pos+60] != b'\x60\n':
            raise ValueError(f"Invalid archive member at {pos}")
        size = int(data[pos+48:pos+58])
        obj = data[pos+60:pos+60+size]
        if size < 0 or len(obj) != size:
            raise ValueError("Invalid member length")
        pos += 60 + size + (size & 1)
        if obj[:2] == b"L\x01":
            yield obj


def functions(obj):
    """Bound code fragments by function symbols and the end of each code section."""
    _, count, _, ptr, num, optional, _ = struct.unpack_from("<HHIIIHH", obj)
    strings = ptr + 18*num
    symbols = {}
    by_section = defaultdict(list)
    i = 0
    while i < num:
        raw, off, sec, typ, storage, aux = struct.unpack_from("<8sIhHBB", obj, ptr + 18*i)
        if raw.startswith(b"\0"*4):
            p = strings + int.from_bytes(raw[4:], "little")
            raw = obj[p:obj.index(b"\0", p)]
        name = raw.rstrip(b"\0").decode("ascii", "replace")
        symbols[i] = name
        if sec > 0 and (typ & 32 or storage == 2):
            by_section[sec].append((off, name))
        i += 1 + aux

    for idx in range(count):
        header = 20 + optional + 40*idx
        size, start, reloc, _, nr, _, flags = struct.unpack_from("<IIIIHHI", obj, header+16)
        if not flags & 32 or not start or not size:
            continue
        parts = sorted(by_section[idx+1])
        relocs = []
        for j in range(nr):
            off, symbol, kind = struct.unpack_from("<IIH", obj, reloc+10*j)
            relocs.append((off, symbols[symbol], kind))
        for j, (off, name) in enumerate(parts):
            end = parts[j+1][0] if j+1 < len(parts) else size
            if off < end <= size:
                fields = sorted((a-off, s, k) for a, s, k in relocs if off <= a < end)
                yield name, obj[start+off:start+end], fields


def fixed_parts(code, fields):
    """Exclude only four-byte DIR32 and REL32 relocations."""
    last = 0
    for off, _, kind in fields:
        if kind not in (6, 20) or off < last or off+4 > len(code):
            raise ValueError("Unsupported relocation layout")
        if off > last:
            yield last, code[last:off]
        last = off + 4
    if last < len(code):
        yield last, code[last:]


def unique_offset(section, size, parts):
    off, key = max(parts, key=lambda pair: len(pair[1]))
    pos = section.find(key)
    match = None
    while pos >= 0:
        start = pos - off
        if (0 <= start <= len(section)-size and
                all(section.startswith(data, start+j) for j, data in parts)):
            if match is not None:
                return None
            match = start
        pos = section.find(key, pos+1)
    return match


def compare(image, folder, out):
    matches = []
    calls = set()
    consumers = []
    for section, filename, tag in LIBRARIES:
        lib = (folder / filename).read_bytes()
        marker = tag.ljust(8, b"\0") + b"\x01\0\0\0"
        offset = lib.find(marker)
        build = struct.unpack_from("<H", lib, offset+12)[0] if offset >= 0 else "unknown"
        base, data = image.section_bytes(section)
        candidates = defaultdict(set)
        fragments = defaultdict(list)
        for obj in objects(lib):
            for symbol, code, fields in functions(obj):
                parts = list(fixed_parts(code, fields))
                stable = sum(len(part) for _, part in parts)
                if section == "D3D" and "LazySet" in symbol:
                    fragments[symbol].append((code, fields, parts))
                if stable < 32:
                    continue
                start = unique_offset(data, len(code), parts)
                if start is not None:
                    va = base + start
                    candidates[va].add((symbol, len(code), stable))
                    for pos, callee, kind in fields:
                        if kind != 20 or not pos or code[pos-1] not in (0xE8, 0xE9):
                            continue
                        # COFF may include a signed addend in the relocation.
                        addend = int.from_bytes(code[pos:pos+4], "little", signed=True)
                        target = (va + pos + 4 + image.u32(va+pos)) & 0xFFFFFFFF
                        calls.add((section, f"{va:08X}", symbol, f"{va+pos-1:08X}",
                                   callee, addend, f"{target:08X}"))
        for va, options in sorted(candidates.items()):
            names = {v[0] for v in options}
            for name, size, stable in sorted(options):
                matches.append((section, build, f"{va:08X}", name, size, stable, len(names)))
        print(section, build, len(candidates), "addresses,", sum(
            len({v[0] for v in opts}) == 1 for opts in candidates.values()), "single-label candidates")

        if section != "D3D":
            continue
        # Only project names from a matched dispatcher. Compute targets from the XBE.
        for name, size, _ in candidates.get(DISPATCH, ()):
            if not name.startswith("?LazySetState@"):
                continue
            for code, fields, parts in fragments[name]:
                if size != len(code) or any(image.read(DISPATCH+j, len(b)) != b for j, b in parts):
                    continue
                for off, callee, kind in fields:
                    if kind != 20 or not callee.startswith("?LazySet"):
                        continue
                    site = DISPATCH + off - 1
                    if image.read(site, 1) != b"\xe8" or code[off:off+4] != bytes(4):
                        raise ValueError(f"Unexpected call shape at {site:08X}")
                    target = (site + 5 + image.u32(site+1)) & 0xFFFFFFFF
                    for body, _, fixed in fragments[callee]:
                        total = sum(len(b) for _, b in fixed)
                        equal = sum(sum(x == y for x, y in zip(b, image.read(target+j, len(b))))
                                    for j, b in fixed)
                        consumers.append((f"{site:08X}", f"{target:08X}", callee.split("@")[0][1:],
                                          len(body), total, total-equal))
    csvfile(out, "library_candidates", "section build va symbol size fixed label_count", matches)
    csvfile(out, "library_transfers", "section va symbol site reference addend actual_target", sorted(calls))
    csvfile(out, "deferred_calls", "site target candidate size fixed different", sorted(set(consumers)))
    print(len({row[0] for row in consumers}), "deferred call sites compared")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("lib", type=Path, help="Directory containing d3d8.lib, d3dx8.lib and xgraphics.lib")
    p.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit")
    args = p.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        p.error("Expected the audited Xbox executable")
    for _, filename, _ in LIBRARIES:
        if not (args.lib / filename).is_file():
            p.error(f"Missing local library {filename}")
    args.out.mkdir(parents=True, exist_ok=True)
    compare(Xbe(args.xbe), args.lib, args.out)


if __name__ == "__main__":
    main()
