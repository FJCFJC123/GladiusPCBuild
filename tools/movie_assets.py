"""Inspect the local Xbox movie set without decoding or exporting video, audio or caption text."""
import hashlib
import re
from collections import Counter
from struct import unpack_from

from becdiff import Bec, path_hash
from fx_archive import check


def sha(data):
    return hashlib.sha256(data).hexdigest()


def video_payload(packet):
    # Retail SFD has one MPEG-1 E0 packet per video sector. Strip padding and PES fields
    # before looking for elementary stream start codes, including codes split across packets.
    end = len(packet)
    i = 0
    while i < end and packet[i] == 0xFF:
        i += 1
    if i < end and packet[i] >> 6 == 1:
        i += 2
    check(i < end, "truncated E0 packet")
    tag = packet[i]
    if tag == 15:
        i += 1
    else:
        check(tag >> 4 in (2, 3), "unexpected E0 timestamp format")
        for marker in ([3, 1] if tag >> 4 == 3 else [2]):
            check(i+5 <= end and packet[i] >> 4 == marker and
                  (packet[i] & packet[i+2] & packet[i+4] & 1), "timestamp")
            i += 5
    check(i < end, "empty E0 payload")
    return packet[i:]


def video(data):
    check(len(data) >= 5*2048 and len(data) % 2048 == 0, "SFD length")
    check(data[-2048:-2044] == b"\0\0\1\xb9", "SFD end")
    stream = bytearray()
    counts = Counter()
    for offset in range(0, len(data)-2048, 2048):
        block = data[offset:offset+2048]
        check(block[:4] == b"\0\0\1\xba" and block[4] >> 4 == 2, f"pack at {offset}")
        payloads = 0
        pos = 12
        while pos < 2048:
            check(pos+6 <= 2048 and block[pos:pos+3] == b"\0\0\1", "packet header")
            kind = block[pos+3]
            limit = pos+6 + unpack_from(">H", block, pos+4)[0]
            check(limit <= 2048 and kind in (0xBB, 0xBE, 0xBF, 0xE0), "SFD packet type or span")
            if kind == 0xE0:
                payloads += 1
                stream.extend(video_payload(block[pos+6:limit]))
            counts[kind] += 1
            pos = limit
        check(payloads == int(offset >= 3*2048), f"E0 sector at {offset}")
    check(counts[0xE0] == len(data)//2048 - 4 and counts[0xBF] == 2, "SFD sector layout")
    check(data[2080:2092] == b"SofdecStream", "Sofdec marker")
    meta = data[4114:4690]
    tag = re.search(rb"SFV:TOP\0[^\x00]*\0[^\x00]*\0.V(\d+)\0\s*(\d+)\0", meta)
    check(meta.startswith(b"CRITAGS\0") and tag, "SFD tag")
    rate, declared = map(int, tag.groups())
    sequences = set()
    pictures = Counter()
    for match in re.finditer(rb"\x00\x00\x01[\x00\xb3]", stream):
        pos = match.end()
        if stream[pos-1] == 0xB3:
            check(pos+4 <= len(stream), "sequence header")
            value = unpack_from(">I", stream, pos)[0]
            sequences.add((value >> 20, (value >> 8) & 4095, value & 15))
        else:
            check(pos+2 <= len(stream), "picture header")
            pictures[(stream[pos+1] >> 3) & 7] += 1
    check(len(sequences) == 1 and set(pictures) <= {1, 2, 3}, "sequence or picture type")
    width, height, code = sequences.pop()
    check(code == 4 and rate == 29970 and declared == sum(pictures.values()) > 0,
          f"rate or picture count {rate}, {declared}, {pictures}")
    return width, height, code, rate, declared, pictures[1], pictures[2], pictures[3], counts[0xE0]


def audio(data):
    check(len(data) >= 96 and data[:4] == b"AIXF", "AIX header")
    pos = 8 + unpack_from(">I", data, 4)[0]
    start, span, samples, hz = unpack_from(">4I", data, 32)
    check(96 <= start == pos and start+span == len(data) and data[64] == 3, "AIX segment")
    check(samples > 0 and hz == 48000, "AIX clock")
    seq = [0, 0, 0]
    opened, ended = set(), set()
    for i in range(3):
        check(unpack_from(">IB", data, 72+i*8) == (hz, 2), "AIX track")
    while pos+8 <= len(data):
        kind, length = unpack_from(">4sI", data, pos)
        end = pos+8+length
        check(end <= len(data), "AIX packet span")
        if kind == b"AIXE":
            check(end == len(data) and len(ended) == 3 and min(seq) > 0, "AIX termination")
            return samples, hz, *seq
        check(kind == b"AIXP" and length >= 8, "AIX packet")
        track, total, size, number = unpack_from(">BBHi", data, pos+8)
        check(track < 3 and total == 3 and size == length-8 and track not in ended, "AIX payload")
        if number == -1:
            check(track not in opened and size >= 16, "ADX header")
            check(unpack_from(">BII", data, pos+23) == (2, hz, samples), "ADX channel or clock")
            opened.add(track)
        else:
            check(track in opened, "missing ADX header")
            if number == -2:
                ended.add(track)
            else:
                check(number == seq[track], "AIX sequence")
                seq[track] += 1
        pos = end
    raise ValueError("missing AIX end")


def captions(data):
    """Disk byte lengths only. Runtime BString lengths and elapsed time need a trace."""
    lines = [s.strip() for s in data.split(b"\n") if s.strip()]
    header = lines and re.fullmatch(rb"SUBTITLECOUNT:\s+(\d+)", lines[0])
    check(header and int(header[1]) == len(lines)-1 <= 64, "subtitle count")
    cues = []
    for line in lines[1:]:
        hit = re.fullmatch(rb'SUBTITLE:\s+(\d+(?:\.\d+)?)\s+"(.*)"', line)
        check(hit, "subtitle row")
        start = float(hit[1])
        check(not cues or start >= cues[-1][0], "subtitle order")
        n = len(hit[2])
        cues.append((start, n, start+max(2, 0.12*n)))
    return cues


def scan(folder, bec, variants):
    archive = Bec(bec) if bec else None
    try:
        return survey(folder, archive, variants)
    finally:
        if archive:
            archive.f.close()


def survey(folder, archive, variants):
    videos, tracks, timings, scripts = [], [], [], []
    stats = Counter()
    media = {}
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file() and path.suffix.lower() in (".sfd", ".aix"):
            key = path.name.lower()
            check(key not in media, "duplicate " + key)
            media[key] = path
    stems = [path.stem for path in media.values() if path.suffix.lower() == ".sfd"]
    check(stems and variants <= {stem.upper() for stem in stems}, "missing movies or variants")
    expected = set()
    for stem in stems:
        source = media[stem.lower()+".sfd"]
        data = source.read_bytes()
        fields = video(data)
        width, height, _, _, frames, ni, np, nb, sectors = fields
        check((width, height) == (640, 480), "unexpected video dimensions " + stem)
        seconds = frames*1001/30000
        videos.append((source.name, len(data), *fields, f"{seconds:.6f}", sha(data)))
        stats.update(videos=1, pictures=frames, I=ni, P=np, B=nb, sectors=sectors)
        del data
        for variant in (["M", "F"] if stem.upper() in variants else ["M"]):
            key = f"{stem}_{variant}.aix".lower()
            expected.add(key)
            check(key in media, "missing " + key)
            data = media[key].read_bytes()
            samples, hz, *packets = audio(data)
            delta = seconds - samples/hz
            tracks.append((media[key].name, source.name, len(data), samples, hz, *packets,
                           f"{samples/hz:.6f}", f"{delta:.6f}", sha(data)))
            stats.update(audio_files=1, audio_packets=sum(packets))
            if abs(delta) > 0.1:
                stats["duration_difference_over_100ms"] += 1
            if not archive:
                continue
            suffix = "" if variant == "M" else "_F"
            path = f"config/Movie-{stem}_ENG{suffix}.sbt"
            code = path_hash("data/" + path)
            if code not in archive.ents:
                scripts.append((source.name, variant, path, "missing", "", "", "", ""))
                stats["subtitle_misses"] += 1
                continue
            raw = archive.get(code)
            records = captions(raw)
            overlaps = 0
            for i, (start, length, end) in enumerate(records):
                overlap = i+1 < len(records) and end > records[i+1][0] + 1e-6
                overlaps += overlap
                timings.append((path, i, start, length, f"{end:.6f}", int(overlap)))
            longest = max((row[1] for row in records), default=0)
            scripts.append((source.name, variant, path, "present", len(records), longest, overlaps, sha(raw)))
            stats.update(subtitle_files=1, cues=len(records), adjacent_overlaps=overlaps)
    check(expected == {k for k in media if k.endswith(".aix")}, "unexpected AIX files")
    reports = {
        "video": ("file bytes width height rate_code cri_rate pictures I P B video_sectors seconds sha256",
                  videos),
        "audio": ("file video bytes samples hz packets0 packets1 packets2 seconds video_minus_audio_s sha256",
                  tracks),
    }
    if archive:
        reports["subtitles"] = ("video variant path status count longest_bytes adjacent_overlaps sha256",
                                scripts)
        reports["cues"] = ("path index start_s text_bytes estimated_end_s overlaps_next", timings)
    return stats, reports
