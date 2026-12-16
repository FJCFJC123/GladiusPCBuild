"""Regenerate the static renderer audit and a cross-section coverage inventory."""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from audit_xbe_graphics import LIBS, ROOT, SHA, csvfile
from graphics_flow import REVIEW_BLOCKS, Walk, classify_transfers, hx, owner, require
from replacements import REPLACE, PATCHES
from xbe import Xbe

# The register names evidence to collect, not test successes.
GROUPS = {
    "CV01": "2A4CE0 2A4D10 2A4D40 2A5590 2A55D0 2A5610 2A5660 2A56D0 2A5710 2A5750 2A57B0 "
            "2A5820 2A58A0 2A5920 2A5980 2A59D0 2A5A30 2A5AB0 2A6630 2A66C0 2A6750 2A67F0 "
            "2A6860 2A68D0 2A68F0 2A6910 2A6930 2A6960 2A6990 2A6A10 2A6A60",
    "TX05": "2A5B00 2A5C10 2A5C80 2A5CC0",
    "FB04": "2A6590 2A9E40 2AAF40",
    "MV09": "2A67C0",
    "VS01": "2A6D20 2A71E0 2A72E0 2A7800 2A7960 2A7BD0",
    "VB02": "2A7670",
    "VB06": "2B0E60",
    "CV02": "2A8330 2A8450 2A8640 2AA070 2AA330 2AB2C0",
    "TX02": "2A8770 2AA4C0",
    "RL01": "2A87E0 2AE800 2AE820",
    "FB08": "2A88C0 2A8900",
    "FB03": "2A9340 2A9E00 2A9E20",
    "FB06": "2A9AD0",
    "PB05": "2ABDA0",
    "PB03": "2ABE10 2ABE30 2AC310 2AC320",
    "FB07": "2AD0D0 2AD1C0",
    "CV03": "2AD680 2AD9D0",
    "RL02": "2ADF80 2AE5A0",
    "TX03": "2AE040",
    "RL03": "2AE050 2AE3D0 2AE410",
    "RL04": "2AE0A0",
    "RL05": "2AE5D0",
    "PS01": "2AEE50 2AF490",
    "FB05": "2AF7D0",
    "PB06": "2B01F0 2B0280 2B02F0",
    "CV04": "2B1050",
}
ASSETS = set("effects geometry_buffers lighting materials movies render_queue shadows skinning "
             "texture_upload ui visibility".split())


def read(folder, name, sep=","):
    with (folder/name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=sep))


def run_checks(args, out):
    jobs = [("audit_xbe_graphics", ["--out", out]), ("check_renderer_calls", []),
            ("graphics_review", [])]
    for name in sorted(ASSETS | {"texture_state", "framebuffers", "resource_lifetime",
                                 "pixel_state", "push_buffers"}):
        opts = ["--out", out]
        if args.bec and name in ASSETS and (name != "movies" or args.movies):
            opts += ["--bec", args.bec]
        if name == "movies" and args.movies:
            opts += ["--movies", args.movies]
        jobs.append(("audit_"+name, opts))
    if args.lib:
        jobs.append(("compare_graphics_libs", [args.lib, "--out", out]))
    for tool, opts in jobs:
        print("Checking", tool, flush=True)
        result = subprocess.run([sys.executable, "-B", ROOT / "tools" / (tool+".py"), args.xbe, *opts],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (out / (tool+".log")).write_bytes(result.stdout)
        if result.returncode:
            raise SystemExit(f"{tool} failed. See {out / (tool+'.log')}")
    return [name for name, _ in jobs]


def runtime_index(out):
    text = (ROOT/"docs/RUNTIME_TESTS.md").read_text(encoding="utf8")
    ids = re.findall(r"^\| ([A-Z]+\d+) \|", text, re.M)
    require(len(ids) == len(set(ids)) and set(GROUPS) <= set(ids), "runtime test register")
    tests = {}
    for test, addresses in GROUPS.items():
        for value in addresses.split():
            a = int(value, 16)
            require(a not in tests, f"duplicate assignment {value}")
            tests[a] = test
    csvfile(out, "capture_plan", "test status direct_api_assignments",
            [(test, "planned", sum(v == test for v in tests.values())) for test in ids])
    return tests


def port_report(x, folder, out, sources, functions):
    tests = runtime_index(out)
    replace = {a: (n, size) for a, n, size, _ in REPLACE}
    rows = []
    for r in read(folder, "api.csv"):
        a = int(r["va"], 16)
        require(r["status"] == "matched exits" and
                replace.get(a) == ("d3d_"+r["name"], int(r["expected_pop"])), hx(a))
        hits = sources[a]
        stub = r["source"] == "d3d_stubs.cpp"
        rows.append((hx(a), r["name"], r["source"], stub, functions.get(a, ""),
                     sum(v == "complex_dispatch" for v in hits.values()),
                     sum(v == "other_linear" for v in hits.values()), tests[a],
                     " ".join(hx(site) for site in sorted(hits))))
    require(set(tests) == {int(r[0], 16) for r in rows}, "port assignment set")
    require(replace[0x2F0DE3] == ("xg_XGAssembleShader", 44), "assembler intercept")
    require(any(a == 0x272C60 and x.read(a, len(before)//2).hex() == before and
                after == "31c0c2080090" for a, before, after, _ in PATCHES), "save image patch")
    csvfile(out, "port_matrix", "entry api source generated_stub ghidra complex_sites "
            "other_sites capture_test sites", rows)
    return {"entries": len(rows), "stubs": sum(r[3] for r in rows),
            "stubs_outside_dispatch": sum(r[3] and r[6] > 0 for r in rows),
            "sites_to_stubs_outside_dispatch": sum(r[6] for r in rows if r[3]),
            "missing_starts": sum(not r[4] for r in rows) if functions else None}


def evidence_inputs(folder, functions_path):
    functions, labels, prior = {}, {}, {}
    if functions_path:
        entries = read(functions_path.parent, functions_path.name, "\t")
        functions = {int(r["address"], 16): r["name"] for r in entries}
        require(len(entries) == len(functions) and all(functions.values()), "function list")
    if folder:
        require(functions, "--evidence needs --functions")
        entries = read(folder, "verified_labels.tsv", "\t")
        labels = {int(r["address"], 16): r["name"] for r in entries}
        require(len(labels) == len(entries) and all(functions.get(a) == n for a, n in labels.items()),
                "entry mismatch between Ghidra snapshot and label ledger")
        prior = {int(r["site"], 16): r for r in read(folder, "indirect.csv")}
        require(len(prior) == 479, "expected original three-section survey")
    return functions, labels, prior


def sdk_report(x, folder, out, sources, functions, labels, prior, lib):
    w = Walk(x, read(folder, "d3d_indirect.csv"))
    names = defaultdict(set)
    if lib:
        for r in read(folder, "library_candidates.csv"):
            names[int(r["va"], 16)].add(r["symbol"])
    for pc in REVIEW_BLOCKS:
        if owner(w.ranges, pc):
            w.entries[pc].add("review_block")
    for pc in functions:
        if owner(w.ranges, pc):
            w.entries[pc].add("ghidra")
    for pc, sites in sources.items():
        w.entries[pc].update(sites.values())
    for r in read(folder, "xtlid.csv"):
        pc = int(r["target"], 16)
        if owner(w.ranges, pc):
            w.entries[pc].add("xtlid")
        else:
            require(pc in (0x2C51C0, 0x2C5668, 0x2C5670, 0x285DF5), hx(pc))
    w.follow(w.entries)
    w.attribute()
    roots = {a for a, sites in sources.items() if set(sites.values()) != {"unwind_action"}}
    paths = w.routes(roots)
    # A separate model without the entry replaced for shader assembly, the
    # save icon path or the XPR layout call. It is still an Xbox graph.
    isolated = {0x2F0DE3, 0x2CBEDB, 0x2E87E1}
    reduced = w.routes(roots-isolated)
    indirect = w.reports(x, out, paths, prior)
    spans = w.gaps(out)
    if prior:
        require(not (prior.keys()-w.indirect.keys()), "lost historical indirect sites")
    sites = Counter()
    indirect_sites = defaultdict(set)
    for pc in w.ins:
        for a in w.parents.get(pc, ()):
            sites[a] += 1
            if pc in w.indirect:
                indirect_sites[a].add(pc)
    rows = []
    for pc in sorted(w.entries.keys() | names.keys()):
        root, _, hops = paths.get(pc, (None, None, None))
        rows.append((owner(w.ranges, pc), hx(pc), " ".join(sorted(w.entries.get(pc, ()))),
                     functions.get(pc, ""), pc in labels if labels else "",
                     len(names.get(pc, ())) if lib else "", " ".join(sorted(names.get(pc, ()))),
                     sites[pc], len(indirect_sites[pc]), hx(root) if root else "", hops,
                     pc in reduced, pc in w.ins))
    csvfile(out, "sdk_entries", "section entry reasons ghidra ledger library_names candidates "
            "instructions indirect sample_root distance reduced_roots decoded", rows)
    summary = {}
    for sec in LIBS:
        inside = lambda a: owner(w.ranges, a) == sec
        entries = {a for a in w.entries if inside(a)}
        summary[sec] = {
            "entries": len(entries), "from_text": len(entries & paths.keys()),
            "reduced_roots": len(entries & reduced.keys()), "decoded_bytes": sum(w.covered[sec]),
            "file_bytes": len(w.covered[sec]), "unclassified_spans_ge16": spans[sec],
            "indirect": indirect[sec], "indirect_from_text": sum(inside(a) and a in paths for a in w.indirect),
            "ghidra": sum(map(inside, functions)) if functions else None,
            "default_names": sum(inside(a) and n.startswith("FUN_") for a, n in functions.items())
            if functions else None,
            "labels": sum(map(inside, labels)) if labels else None,
            "library_without_entry": sum(map(inside, names.keys()-entries)) if lib else None,
        }
    return w, summary


def packet_report(folder, out, w):
    """Group header candidates by method. Do not infer GPU execution from an immediate."""
    data = defaultdict(Counter)
    for r in read(folder, "states.csv"):
        if r["kind"] == "header":
            data[r["method"]]["state_slots"] += 1
    for r in read(folder, "packet_candidates.csv"):
        site = int(r["site"], 16)
        if r["section"] == ".text":
            col = "text_candidates"
        elif site in w.ins and w.ins[site][1] == "mov":
            col = "sdk_boundary"
        else:
            col = "sdk_unverified"
        data[r["method"]][col] += 1
    for r in read(folder, "pixel_words.csv"):
        data[r["method_hex"]]["pixel_words"] += 1
    cols = "state_slots text_candidates sdk_boundary sdk_unverified pixel_words".split()
    csvfile(out, "methods", "method "+" ".join(cols),
            [(m, *(counts[c] for c in cols)) for m, counts in sorted(data.items())])
    return len(data)


def report(args, x, out, jobs):
    folder = out/"base"
    functions, labels, prior = evidence_inputs(args.evidence, args.functions)
    sources = classify_transfers(x, read(folder, "transfers.csv"), read(folder, "dispatchers.csv"), out)
    w, sections = sdk_report(x, folder, out, sources, functions, labels, prior, args.lib)
    totals = {"xbe_sha256": SHA, "checks": jobs, "bec": bool(args.bec), "movies": bool(args.movies),
              "rxdk": bool(args.lib), "sections": sections,
              "port": port_report(x, folder, out, sources, functions),
              "method_keys": packet_report(folder, out, w),
              "text_routes": dict(Counter(r["section"]+" "+r["group"] for r in read(out, "text_routes.csv"))),
              "decode_stops": len(w.stops), "overlaps": len(read(out, "overlaps.csv"))}
    text = json.dumps(totals, indent=2, sort_keys=True)
    (out/"summary.json").write_text(text+"\n", encoding="utf8")
    print(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("xbe", type=Path)
    p.add_argument("--bec", type=Path)
    p.add_argument("--movies", type=Path)
    p.add_argument("--lib", type=Path, help="Local RXDK library folder")
    p.add_argument("--functions", type=Path, help="TSV with address (hex) and name")
    p.add_argument("--evidence", type=Path, help="Folder with verified_labels.tsv and initial indirect.csv")
    p.add_argument("--out", type=Path, default=ROOT/"build/graphics-audit/coverage")
    args = p.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        p.error("Expected original build 5558 default.xbe")
    x = Xbe(args.xbe)
    base = args.out/"base"
    base.mkdir(parents=True, exist_ok=True)
    jobs = run_checks(args, base)
    report(args, x, args.out, jobs)


if __name__ == "__main__":
    main()
