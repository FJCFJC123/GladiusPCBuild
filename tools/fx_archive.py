"""Read the Xbox FX pack and compare its token streams with the local BEC text sources."""
import hashlib
import re
from collections import Counter
from struct import unpack_from

from audit_texture_upload import chunks, mip_sizes
from becdiff import Bec, path_hash


def check(ok, message):
    if not ok:
        raise ValueError(message)


def pack_members(data):
    check(data[:4] == b"PAK1", "expected fx_files.pak")
    n = unpack_from("<I", data, 4)[0]
    check(0 < n <= (len(data) - 8) // 16, "pack directory")
    first = unpack_from("<I", data, 12)[0]
    result = {}
    for i in range(n):
        name, offset, size, _ = unpack_from("<4I", data, 8 + 16*i)
        check(8 + n*16 <= name < first <= offset <= len(data) - size, "member span")
        key = data[name:data.index(b"\0", name, first)].decode("ascii").lower()
        check(key not in result, f"duplicate member {key}")
        result[key] = data[offset:offset + size]
    return result


def u24(data, start):
    check(0 <= start <= len(data) - 3, "24-bit offset")
    return int.from_bytes(data[start:start+3], "little")


def take_id(data, pos):
    check(pos < len(data), "missing index byte")
    lo = data[pos]
    if lo < 128:
        return lo, pos + 1
    check(pos + 1 < len(data), "missing high byte")
    return (lo & 127) | (data[pos+1] << 7), pos + 2


def dictionaries(members):
    # Read an untouched on-disk string dictionary. The game rewrites token offsets in memory.
    strings = members["fx_strings.bin"]
    lines = members["fx_lines.bin"]
    end = u24(strings, 0)
    check(0 < end and end % 3 == 0 and end <= len(strings), "string table")
    words = []
    for entry in range(0, end, 3):
        pos = u24(strings, entry)
        check(end <= pos < len(strings), "string offset")
        start = pos
        while pos < len(strings) and strings[pos] < 128:
            pos += 1
        check(pos < len(strings), "unterminated string")
        words.append(strings[start:pos].decode("ascii") + chr(strings[pos] & 127))
    end = u24(lines, 0)
    check(0 < end and end % 4 == 0 and end <= len(lines), "line table")
    records = []
    for entry in range(0, end, 4):
        pos = u24(lines, entry)
        check(end <= pos < len(lines), "line offset")
        fields = []
        for _ in range(lines[entry+3]):
            index, pos = take_id(lines, pos)
            check(index < len(words), "string index")
            fields.append(words[index])
        records.append(tuple(fields))
    return words, records


def decode_member(data, lines):
    pos = 0
    while pos < len(data):
        index, pos = take_id(data, pos)
        check(index < len(lines), "line index")
        yield lines[index]


def text_rows(data):
    for line in data.decode("latin1").splitlines():
        line = line.partition("//")[0].strip()
        if line:
            yield tuple(re.split(r"[,\s]+", line))


DIRS = ("sprite", "ring", "particle", "mesh", "lightning")
EXT = {"emt": "emitter", "spr": "sprite", "rng": "ring", "prt": "particle", "lgt": "lightning"}


def source_key(name):
    return path_hash("data/effects/" + EXT[name.rsplit(".", 1)[1]] + "/" + name)


PACKET = tuple(f"FX_EFFECT_{s}:" for s in ("PACKET", "NAME", "LAUNCH", "DELAY", "COUNT", "RATE"))
ATLAS = ("FX_FRAMESWIDE:", "FX_FRAMESHIGH:", "FX_FRAMERATE:")


def catalog(archive):
    result = []
    for config in ("newfx", "battlefx"):
        data = archive.get(path_hash(f"data/config/{config}.tok"))
        for line in data.decode("latin1").splitlines():
            line = line.partition("//")[0].strip()
            if not line.startswith("SETFX:"):
                continue
            match = re.fullmatch(r'SETFX:\s*"([^"]+)"[\s,]+"([^"]+)"[\s,]+([01])', line)
            check(match, f"{config} SETFX entry")
            alias, path, flag = match.groups()
            path = path.lower().replace("\\", "/")
            check(path.startswith("$d/effects/emitter/"), path)
            result.append((config, alias, int(flag), path.rsplit("/", 1)[1]))
    return result


def differences(name, text, packed, root):
    def values(rows, tag):
        return "|".join(row[1] for row in rows if row[0] == tag)

    first = next((i for i, pair in enumerate(zip(text, packed)) if pair[0] != pair[1]),
                 min(len(text), len(packed)))
    return (name, int(root), len(text), len(packed), first + 1,
            text[first][0] if first < len(text) else "EOF",
            packed[first][0] if first < len(packed) else "EOF",
            values(text, "FX_RATE:"), values(packed, "FX_RATE:"))


def blocks(rows, source):
    check(rows and rows[0] == ("FX_M3K_VERSION:", "2"), f"version {source}")
    start = 1
    for i, row in enumerate(rows):
        if row[0] == "FX_DONE":
            check(rows[start][0] == "FX_NAME:", f"block start {source}")
            yield rows[start:i]
            start = i + 1
    check(start == len(rows), f"unfinished block {source}")


def inspect_block(block, source, keywords):
    fields = {}
    keys = curves = 0
    packets = []
    for i, row in enumerate(block):
        tag = row[0]
        check(tag in keywords, f"unknown keyword {tag} in {source}")
        if tag == "ENVELOPE:":
            count = int(row[2])
            check(int(row[1]) == curves and len(row) == 6 + count*3, f"curve layout {source}")
            keys += count
            curves += 1
        elif tag == PACKET[0]:
            packet = block[i:i+6]
            check(tuple(r[0] for r in packet) == PACKET, f"packet order {source}")
            kind = int(packet[1][2])
            check(0 <= kind < len(DIRS), f"packet type {source}")
            packets.append((row[1], kind, packet[1][1].lower(), *(r[1] for r in packet[2:])))
        elif tag not in PACKET:
            check(tag not in fields, f"duplicate {tag} in {source}")
            fields[tag] = row[1:]
    check(len(packets) == sum(r[0] == PACKET[1] for r in block), f"packet names {source}")
    frames = [fields[tag][0] for tag in ATLAS if tag in fields]
    check(len(frames) in (0, 3), f"incomplete atlas {source}")
    return fields, keys, curves, packets, frames


def texture_candidates(data, key):
    """Index named v3 records, including aliases. Hash only bounded inline payloads."""
    parts = list(chunks(data))
    if parts[0][3] != 3:
        return
    names = next(((s, e) for t, s, e, _, _ in parts if t == b"NMPT"), None)
    spans = [(s, e) for t, s, e, _, _ in parts if t == b"PTDT"]
    for tag, start, end, _, count in parts:
        if tag != b"PFHD" or not count:
            continue
        check(names is not None and start + 32*count <= end, f"PTTP directory {key:08x}")
        for i in range(count):
            pos = start + 32*i
            fmt, mip, _, _, w, h, size, offset, name = unpack_from("<6H3I", data, pos)
            if not fmt or not w or not h:
                continue
            label = data[names[0]+name:data.index(b"\0", names[0]+name, names[1])]
            digest = level0 = ""
            if offset not in (0, 0xFFFFFFFF):
                begin = pos + offset
                check(any(s <= begin <= e-size for s, e in spans), f"PTTP range {key:08x}")
                digest = hashlib.sha256(data[begin:begin+size]).hexdigest()
                if fmt >> 8 in (0x41, 0x42, 0x43):
                    length, _ = mip_sizes(w, h, 1, 8 if fmt >> 8 == 0x41 else 16)
                    check(length <= size, f"PTTP base level {key:08x}")
                    level0 = hashlib.sha256(data[begin:begin+length]).hexdigest()
            yield (label.decode("latin1").lower(), f"{key:08x}", i, f"{fmt:04x}", mip, w, h,
                   size, f"{offset:08x}", level0, digest)


def survey(archive, keywords):
    entries = catalog(archive)
    roots = {e[3] for e in entries}
    members = pack_members(archive.get(path_hash("data/buildpaks/fx_files.pak")))
    words, lines = dictionaries(members)
    packed = {name[:-4]: list(decode_member(data, lines)) for name, data in members.items()
              if name.endswith(".brf")}
    check(roots <= packed.keys(), "catalog emitter without packed definition")
    check(len({alias.lower() for _, alias, _, _ in entries}) == len(entries), "duplicate FX alias")
    stats = Counter(aliases=len(entries), roots=len(roots), flagged=sum(e[2] for e in entries),
                    strings=len(words), lines=len(lines), members=len(members))
    for config, _, _, _ in entries:
        stats[config] += 1

    # BEC entries have hashes only. Recover candidate paths from pack names and child references.
    names = {}
    for name in packed:
        h = source_key(name)
        check(h not in names, f"ambiguous source hash {name}")
        names[h] = name
    text = {}
    records = []
    for h in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
        data = archive.get(h)
        if data[:4] == b"PTTP":
            records.extend(texture_candidates(data, h))
        elif b"FX_M3K_VERSION" in data[:512]:
            text[h] = list(text_rows(data))
    check(names.keys() <= text.keys(), "missing text counterpart")
    for rows in text.values():
        for row in rows:
            if row[0] == PACKET[1]:
                kind = int(row[2])
                check(0 <= kind < len(DIRS), "child type")
                child = row[1].lower()
                h = path_hash(f"data/effects/{DIRS[kind]}/{child}")
                check(names.setdefault(h, child) == child, f"ambiguous child hash {child}")

    mismatches = []
    sources = []
    definitions = []
    packets = []
    textures = Counter()
    targets = {"text": set(), "packed": set()}
    for h, original in sorted(text.items()):
        name = names.get(h, f"#{h:08x}")
        root = name in roots
        variants = [("text", original)]
        if name in packed:
            compiled = packed[name]
            variants.append(("packed", compiled))
            if original != compiled:
                mismatches.append(differences(name, original, compiled, root))
                stats["changed_" + name.rsplit(".", 1)[1]] += 1
                stats["changed_roots"] += root
            else:
                stats["equal"] += 1
        for variant, rows in variants:
            stats[variant + "_files"] += 1
            totals = Counter()
            for index, block in enumerate(blocks(rows, name)):
                fields, keys, curves, children, frames = inspect_block(block, name, keywords)
                totals.update(blocks=1, keys=keys, envelopes=curves, packets=len(children))
                if name.endswith(".prt"):
                    check("FX_RATE:" in fields, f"particle rate {name}")
                    totals["explicit_atlas" if frames else "default_atlas"] += 1
                    w, height, fps = frames or (1, 1, 0)
                    totals["nondefault_atlas"] += (int(w), int(height), float(fps)) != (1, 1, 0)
                else:
                    check(not frames, f"unexpected atlas {name}")
                check(len(fields["FX_TEXATTRIB:"]) == 2, f"texture attributes {name}")
                texture = fields["FX_TEXNAME:"][0].lower()
                if texture not in ("null", "none"):
                    textures[variant, texture] += 1
                definitions.append((variant, name, index, fields["FX_NAME:"][0], curves, keys,
                                    len(children), texture, *fields["FX_TEXATTRIB:"],
                                    fields["FX_DRAWTYPE:"][0], fields.get("FX_RATE:", [""])[0],
                                    *(frames or ("", "", ""))))
                for j, (label, kind, child, launch, delay, count, rate) in enumerate(children):
                    key = path_hash(f"data/effects/{DIRS[kind]}/{child}")
                    totals[DIRS[kind]] += 1
                    totals["count_255"] += float(count) == 255
                    totals["child_misses"] += key not in archive.ents
                    if root:
                        targets[variant].add(child)
                    packets.append((variant, name, int(root), index, j, label, kind, child,
                                    launch, delay, count, rate, f"{key:08x}",
                                    int(key in archive.ents), int(child in packed)))
            sources.append((variant, f"{h:08x}", name, int(root), int(name in packed),
                            len(rows), totals["blocks"], totals["envelopes"], totals["packets"]))
            stats.update({variant + "_" + k: v for k, v in totals.items()})

    texture_rows = []
    for (variant, name), count in sorted(textures.items()):
        key = path_hash("data/effects/texture/" + name)
        magic = archive.get(key)[:4].decode("ascii") if key in archive.ents else ""
        texture_rows.append((variant, name, count, f"{key:08x}", magic))
        stats[variant + "_textures"] += 1
        stats[variant + "_pttp"] += magic == "PTTP"
    labels = {name for _, name in textures}
    candidates = sorted(row for row in records if row[0] in labels)
    repeated = Counter(row[0] for row in candidates)
    stats["no_pttp_name"] = len(labels - repeated.keys())
    stats["repeated_pttp_name"] = sum(n > 1 for n in repeated.values())
    stats["distinct_payloads_same_name"] = sum(
        len({r[-1] for r in candidates if r[0] == name and r[-1]}) > 1 for name in repeated)
    stats["distinct_base_levels_same_name"] = sum(
        len({r[-2] for r in candidates if r[0] == name and r[-2]}) > 1 for name in repeated)
    for variant, children in targets.items():
        stats[variant + "_root_children"] = len(children)
        stats[variant + "_root_children_unpacked"] = len(children - packed.keys())
    stats["unnamed_sources"] = sum(h not in names for h in text)
    stats["unpacked_rings"] = sum(names.get(h, "").endswith(".rng") and names[h] not in packed
                                  for h in text)
    return stats, {
        "catalog": ("config alias flag emitter", entries),
        "sources": ("source hash name catalog_root has_brf lines blocks envelopes packets", sources),
        "differences": ("name catalog_root text_lines packed_lines first_line text_tag packed_tag "
                        "text_rates packed_rates", mismatches),
        "definitions": ("source file index name envelopes keys packets texture flags blend drawtype "
                        "particle_rate columns rows fps", definitions),
        "packets": ("source emitter catalog_root block index label type child launch delay count rate "
                    "child_hash in_bec in_pack", packets),
        "texture_candidates": ("name bundle_hash index format mip width height bytes offset "
                               "level0_sha256 sha256",
                               candidates),
        "textures": ("source name references hash magic", texture_rows),
    }


def scan(path, keywords):
    archive = Bec(path)
    try:
        return survey(archive, keywords)
    finally:
        archive.f.close()
