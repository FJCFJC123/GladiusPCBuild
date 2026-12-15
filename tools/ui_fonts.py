"""Read the retail UI catalog, embedded sections and selected Xbox BEC packages."""
import hashlib
import math
from collections import Counter
from struct import unpack_from

from audit_texture_upload import chunks, mip_sizes
from becdiff import Bec, path_hash
from fx_archive import check, pack_members


def tokens(data):
    # Split on LF only. Some glyph comments contain other byte control codes.
    for line in data.split(b"\n"):
        fields = line.partition(b"//")[0].split()
        if fields:
            yield [v.decode("ascii") for v in fields]


def catalog(data):
    words = list(tokens(data))
    check(len(words) == 17 * 3, "font slot count")
    slots = []
    for i in range(17):
        triple = words[3*i:3*i+3]
        check(all(len(v) == 2 for v in triple)
              and [v[0] for v in triple] == ["NAME:", "HORIZ_SCALE:", "VERT_SCALE:"], "fontdef")
        name, sx, sy = (v[1] for v in triple)
        check(all(math.isfinite(float(v)) and float(v) > 0 for v in (sx, sy)), name)
        slots.append((i if i < 5 else i+1, name.lower(), sx, sy))
    return slots


def metrics(data):
    lines = list(tokens(data))
    check(len(lines) >= 258 and lines[0] == ["VERSION:", "0.01"], "font version or length")
    header = lines[1]
    check(len(header) == 7 and header[0] == "FONTCHARSET:" and header[2] == "1"
          and header[6] == "256", "expected single-page byte font")
    _, name, _, scale, height, baseline, _ = header
    check(all(math.isfinite(float(v)) for v in (scale, height, baseline)) and float(scale) > 0,
          name + " metric scale")
    glyphs = []
    for i, fields in enumerate(lines[2:258]):
        check(len(fields) == 11 and fields[0] == "CHARACTER:", f"{name} character {i}")
        x, y, w, h, dx, dy = map(int, fields[1:7])
        advance = float(fields[7])
        page, count, start = map(int, fields[8:])
        check(all(0 <= v < 256 for v in (x, y, w, h, count)) and page == 0
              and all(-32768 <= v <= 32767 for v in (dx, dy)) and math.isfinite(advance)
              and 0 <= start < 65536, f"{name} glyph fields {i}")
        glyphs.append((x, y, w, h, dx, dy, advance, page, count, start))
    table = []
    if len(lines) > 258:
        check(lines[258] == ["KERNINGTABLE:", str(len(lines)-259)], name + " kerning table")
        for row in lines[259:]:
            check(len(row) == 3 and row[0] == "KERNINGENTRY:", name + " kerning entry")
            current, delta = map(int, row[1:])
            check(0 <= current <= 255 and -32768 <= delta <= 32767, name + " pair")
            table.append((current, delta))
    check(sum(g[-2] for g in glyphs) == len(table), name + " count sum")
    return name, scale, height, baseline, glyphs, table


def images(data):
    """Standalone or bundled PTTP payloads. Reject aliases for these selected inputs."""
    parts = list(chunks(data))
    check(parts[0][0] == b"PTTP", "PTTP header")

    def unique(tag):
        found = [(s, e, n) for t, s, e, _, n in parts if t == tag]
        check(len(found) == 1, f"expected one {tag!r}")
        return found[0]

    ns, ne, _ = unique(b"NMPT")
    ps, pe, _ = unique(b"PTDT")
    base, end, count = unique(b"PFHD")
    check(0 < count <= (end-base)//32, "image directory")
    for index in range(count):
        pos = base + 32*index
        fmt, mip, _, _, w, h, size, rel, label = unpack_from("<6H3I", data, pos)
        check(ns+label < ne and data.find(b"\0", ns+label, ne) >= 0, "image name")
        name = data[ns+label:data.index(b"\0", ns+label, ne)].decode("ascii").lower()
        check(w and h and fmt in (0x4100, 0x4200, 0x4300) and mip <= 16, name)
        expected, _ = mip_sizes(w, h, mip or 1, 8 if fmt == 0x4100 else 16)
        check(rel != 0 and expected <= size and ps <= pos+rel <= pe-size, name + " image span")
        digest = hashlib.sha256(data[pos+rel:pos+rel+size]).hexdigest()
        yield name, f"{fmt:04X}", mip, w, h, size, digest


def probe(byte, glyph, table):
    """Classify offsets from disk, before digit normalization. Never index beyond the table."""
    count, start = glyph[-2:]
    stop = start+count
    if not byte or not table:
        return "inactive", "", ""
    if stop > len(table):
        return "range_overrun", "", ""
    if stop == len(table):
        return "extra_at_end", "", ""
    current, delta = table[stop]
    if any(target == current for target, _ in table[start:stop]):
        return "earlier_match", current, delta
    return "extra_candidate", current, delta


def scan(xbe, path):
    archive = Bec(path)
    try:
        return inspect_assets(xbe, archive)
    finally:
        archive.f.close()


def inspect_assets(xbe, archive):
    def get(path):
        key = path_hash("data/" + path)
        check(key in archive.ents, "missing " + path)
        return archive.get(key)

    sections = {name: xbe.read(base, n) for name, base, _, _, n, _ in xbe.sections
                if name in ("PermFontTXT", "PermFontTGA", "LoadingScreenTGA", "LoadingScreenIco")}
    check(len(sections) == 4, "embedded UI sections")
    package = get("buildpaks/sysinit.pak")
    check(len(package) >= 8 and package[:4] == b"PAK1", "sysinit package")
    pak = pack_members(package)
    slots = catalog(get("config/fontdef.tok"))
    fonts = sorted({slot[1] for slot in slots})
    permanent = "tahomabold.txt"
    check(slots[2][1] == permanent and sections["PermFontTXT"] == get("font/" + permanent),
          "permanent font metrics")
    paths = ["config/fontdef.tok", "font/font.ptx", "texture/buttons/skillpoint.tga",
             "texture/shadow.tga"] + [f"texture/xbox_talk_{i}.tga" for i in range(4)]
    paths += ["font/" + name for name in fonts if name != permanent]
    check(set(pak) == {p.split("/")[-1] for p in paths}, "sysinit member list")
    members = []
    for p in sorted(paths):
        data = pak[p.split("/")[-1]]
        check(data == get(p), "sysinit mismatch " + p)
        members.append((p, len(data), hashlib.sha256(data).hexdigest()))

    textures = []
    pages = {}

    def collect(source, data, is_font=False):
        for row in images(data):
            name = row[0]
            textures.append((source, *row))
            if is_font:
                check(name not in pages and row[1:6] == ("4300", 0, 256, 256, 65536),
                      "font page " + name)
                pages[name] = source, row[3], row[4]

    collect("PermFontTGA", sections["PermFontTGA"], True)
    collect("font.ptx", pak["font.ptx"], True)
    for section in ("LoadingScreenTGA", "LoadingScreenIco"):
        collect(section, sections[section])
    for member in sorted(pak):
        if member.endswith(".tga"):
            collect(member, pak[member])
    for name in ("saveloadmenu", "mapgrid", "variouspermanent"):
        p = "texture/bundles/" + name + ".ptx"
        collect(p, get(p))

    stats = Counter(sysinit_matches=len(members), slots=len(slots), pages=len(pages), fonts=len(fonts))
    used = set()
    summaries, characters, pairs = [], [], []
    for font in fonts:
        data = sections["PermFontTXT"] if font == permanent else pak[font]
        name, scale, height, baseline, glyphs, table = metrics(data)
        label = name.lower() + "0.tga"
        check(label in pages and label not in used, "page binding " + font)
        source, width, page_height = pages[label]
        check(source == ("PermFontTGA" if font == permanent else "font.ptx"), font)
        used.add(label)
        ink = sum(g[2] != 0 for g in glyphs)
        summaries.append((font, scale, height, baseline, label, source, ink, len(table)))
        stats["nonzero_width"] += ink
        for byte, g in enumerate(glyphs):
            x, y, w, h = g[:4]
            check(x+w <= width and y+h <= page_height, f"{font} glyph {byte} outside page")
            status, current, delta = probe(byte, g, table)
            stats[status] += 1
            characters.append((font, byte, *g, status, current, delta))
        pairs.extend((font, index, *row) for index, row in enumerate(table))
    check(used == set(pages), "unbound font pages")
    stats.update(glyphs=len(characters), kerning_entries=len(pairs), textures=len(textures))
    reports = {
        "sysinit": ("path size sha256", members),
        "slots": ("slot font horizontal vertical", slots),
        "fonts": ("font scale height baseline page source nonzero_width kerning_entries", summaries),
        "glyphs": ("font byte x y w h dx dy advance page count offset probe extra_byte extra_delta",
                   characters),
        "kerning": ("font index current delta", pairs),
        "textures": ("source name format mip_raw width height bytes payload_sha256", textures),
    }
    return stats, reports
