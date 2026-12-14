"""Check original buffer call sites and optionally validate local Xbox XRND records."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
from struct import unpack_from

from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec
from xbe import Xbe
from xrnd import parse_xrnd, read_chunks

CALLERS = {
    0x2193A0: [0x2199D9],
    0x219680: [0x219AC7, 0x219B7B],
    0x219700: [0x219AF7, 0x219B8E],
    0x2154A0: [0x21948C],
    0x1720A1: [0x2154BE],
    0x2AE5A0: [0x2154EC],
    0x20AA50: [0x2154F7, 0x219C14],
    0x2B0E60: [0x219494],
    0x2AC410: [0x2B0E99],
    0x2AC060: [0x2AC42F, 0x2AC43E],
    0x2198B0: [0x219BE6],
    0x2AE5D0: [0x219C03],
    0x172127: [0x219C25],
    0x2A7670: [0x2198CC, 0x1EF5F2, 0x2111C7, 0x21A8E7, 0x1EE4DC],
    0x2AD9D0: [0x211215, 0x21A91B, 0x1EF36A],
    0x2AD680: [0x20A6D3, 0x1D6E2D],
    0x2B7230: [0x2AD93D, 0x2AD9E8],
    0x2B73D0: [0x2AD694, 0x2AD804],
    0x2B71B0: [0x2B7253, 0x2B73E2],
    0x2ABFB0: [0x2ADC1C, 0x2AD7DA, 0x2AD91C],
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def audit_calls(x):
    rows = []
    for target, sites in CALLERS.items():
        for site in sites:
            op, delta = unpack_from("<Bi", x.read(site, 5))
            check(op == 0xE8 and site + 5 + delta == target, f"call {site:08X}")
            rows.append((f"{site:08X}", f"{target:08X}"))
    check(x.read(0x38A29C, 32) == bytes(range(16)) * 2, "initial attribute maps")
    return sorted(rows)


def inspect_model(hdr, blocks, stats, layouts):
    sm, indices, entries, headers, raw_i, raw_v = (
        blocks.get(s, b"") for s in (0x34, 0x38, 0x3C, 0x40, 0x68, 0x6C))
    check(len(sm) == hdr[6] * 56, "submesh table")
    check(len(entries) >= hdr[7] * 20 and len(indices) >= hdr[8] * 20, "entry tables")
    streams, maxima = {}, {}
    for i in range(hdr[7]):
        pos, count, _, link, stride = unpack_from("<5I", entries, i * 20)
        check(pos + 12 <= len(headers), f"header {i}")
        common, start, _ = unpack_from("<3I", headers, pos)
        check(start + count * stride <= len(raw_v), f"vertex span {i}")
        streams[i * 20] = (count, link, stride)
        stats["sentinel headers"] += common == 0xFFFFFFFF
        stats["linked entries"] += link != 0xFFFFFFFF
    for i in range(hdr[8]):
        _, start, _, count, prim = unpack_from("<5I", indices, i * 20)
        check(start + count * 2 <= len(raw_i), f"index span {i}")
        maxima[i * 20] = max(unpack_from(f"<{count}H", raw_i, start), default=-1)
        stats["indices"] += count
        stats["odd counts"] += count % 2
        stats["counts >= 1022"] += count >= 1022
        stats[f"primitive {prim}"] += 1
    for i in range(hdr[6]):
        vb, ib = unpack_from("<II", sm, i * 56 + 4)
        check(ib in maxima and vb in streams, f"submesh {i} references")
        seen, chain = set(), []
        while vb != 0xFFFFFFFF:
            check(vb in streams and vb not in seen, f"submesh {i} stream link")
            seen.add(vb)
            count, vb, stride = streams[vb]
            check(maxima[ib] < count, f"submesh {i} index exceeds stream")
            chain.append(stride)
            stats["stream comparisons"] += 1
        layouts[tuple(chain)] += 1
    stats.update({"XRND blocks": 1, "vertex entries": hdr[7],
                  "index entries": hdr[8], "submeshes": hdr[6]})


def scan(path):
    archive = Bec(path)
    stats, layouts = Counter(), Counter()
    try:
        for key in sorted(archive.ents, key=lambda k: archive.ents[k][0]):
            data = archive.get(key)
            if not data.startswith(b"VERS") or b"XRND" not in data:
                continue
            for tag, version, _, payload in read_chunks(data):
                if tag == b"XRND":
                    _, hdr, blocks = parse_xrnd(payload, version)
                    try:
                        inspect_model(hdr, blocks, stats, layouts)
                    except ValueError as exc:
                        raise ValueError(f"entry {key:08X}: {exc}") from exc
    finally:
        archive.f.close()
    check(stats["XRND blocks"], "no VERS/XRND models")
    return stats, layouts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    calls = audit_calls(Xbe(args.xbe))
    args.out.mkdir(parents=True, exist_ok=True)
    csvfile(args.out, "buffer_calls", "site target", calls)
    print(f"{len(calls)} direct calls and two initial attribute maps matched")
    if args.bec:
        stats, layouts = scan(args.bec)
        csvfile(args.out, "xrnd_counts", "metric count", sorted(stats.items()))
        csvfile(args.out, "xrnd_streams", "strides_bytes submeshes",
                [("+".join(map(str, k)), n) for k, n in sorted(layouts.items())])
        print(dict(stats), dict(layouts))


if __name__ == "__main__":
    main()
