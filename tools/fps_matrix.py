#!/usr/bin/env python3
"""Refresh-rate test matrix for the 60 Hz script tick (src/dog_fixes.cpp).

Boots the test instance (gladius.exe -gnpad=8, its own gladiusport_pad8.ini, port_pad8.log and save folder) once per
frame rate with [debug] FpsCap=N (real N fps, no vsync, natural frame jitter), plays New Game -> Valens -> the orchard
battle with timed presses, and reads the log: frames/s achieved, script steps/s and the scripted camera spin's length
(scene04v). The spin and the step rate must match the 60 fps run at every rate.

  python tools/fps_matrix.py                          # 60 120 144 165 180 240, script tick on
  python tools/fps_matrix.py --rates 165 --tick-off   # control: retail stepping (spin crawls / stalls)

Each run is killed after --timeout seconds at most (default 120). Dev builds only (FpsCap / Press are compiled out of
release builds).
"""
import argparse
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRESSES = "t5000:START,t9000:START,t13000:START"        # title -> Valens -> skip the intro cinema


def ini_text(template, fps, tick):
    """The test ini: the template with this run's FpsCap / ScriptTick / presses, no screenshots."""
    out, section = [], ""
    seen = set()
    for line in template.splitlines():
        m = re.match(r"\s*\[(\w+)\]", line)
        if m:
            if section == "debug":
                out += [f"{k}={v}" for k, v in want_debug(fps, tick).items() if k not in seen]
            section = m.group(1).lower()
        key = line.split("=", 1)[0].strip()
        if section == "debug" and key in want_debug(fps, tick):
            out.append(f"{key}={want_debug(fps, tick)[key]}")
            seen.add(key)
            continue
        if section == "debug" and key == "Screenshot":
            continue
        out.append(line)
    if section == "debug":
        out += [f"{k}={v}" for k, v in want_debug(fps, tick).items() if k not in seen]
    return "\n".join(out) + "\n"


def want_debug(fps, tick):
    return {"FpsCap": str(fps), "ScriptTick": "1" if tick else "0", "ScriptTickLog": "1", "Press": PRESSES}


def run(build, fps, tick, timeout, template):
    ini = build / "gladiusport_pad8.ini"
    log = build / "port_pad8.log"
    ini.write_text(ini_text(template, fps, tick))
    if log.exists():
        log.unlink()
    p = subprocess.Popen([str(build / "gladius.exe"), "-gnpad=8"], cwd=str(build))
    t0, spin = time.time(), None
    try:
        while time.time() - t0 < timeout and p.poll() is None:
            time.sleep(1)
            if log.exists() and re.search(r"camera free spin [\d.]+ s,", log.read_text(errors="replace")):
                time.sleep(2)                                 # one more tick summary
                break
    finally:
        if p.poll() is None:
            p.kill()                                          # only the process this run started
            p.wait(10)
    text = log.read_text(errors="replace") if log.exists() else ""
    if text:                                                  # kept per run: a missed spin can be looked at
        (build / f"port_pad8_{fps}{'' if tick else '_off'}.log").write_text(text)
    m = re.search(r"camera free spin ([\d.]+) s, (\d+) script steps, (\d+) frames", text)
    if m:
        spin = (float(m.group(1)), int(m.group(2)), int(m.group(3)))
    running = re.findall(r"camera free spin still running after ([\d.]+) s", text)
    stuck = float(running[-1]) if running and not m else None   # started, never finished before the kill
    ticks = [(int(a), int(b), float(c)) for a, b, c in
             re.findall(r"script tick (\d+) steps / (\d+) frames in ([\d.]+) s", text)]
    ticks = ticks[2:] or ticks                                # skip boot / loading
    fps_got = statistics.median(f / s for _, f, s in ticks) if ticks else 0
    steps = statistics.median(st / s for st, _, s in ticks) if ticks else 0
    installed = "scripts step at 60 Hz" in text
    frames = [(int(f), float(s)) for f, s in re.findall(r"spin frames (\d+) in ([\d.]+) s", text)]
    if not ticks and frames:                                  # tick off: no step summaries, fps from the spin log
        fps_got = frames[-1][0] / frames[-1][1]
    return {"fps": fps, "tick": tick, "installed": installed, "fps_got": fps_got, "steps": steps, "spin": spin,
            "stuck": stuck, "secs": time.time() - t0}


def spin_text(r):
    if r["spin"]:
        return f"{r['spin'][0]:.2f} s ({r['spin'][1]} steps, {r['spin'][2]} frames)"
    if r["stuck"] is not None:
        return f"STALLED: still spinning after {r['stuck']:.0f} s"
    return "not seen"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", default=str(ROOT / "build"), help="folder with gladius.exe and the dev gladiusport.dll")
    ap.add_argument("--rates", type=int, nargs="+", default=[60, 120, 144, 165, 180, 240])
    ap.add_argument("--tick-off", action="store_true", help="ScriptTick=0 (retail stepping) as a control")
    ap.add_argument("--timeout", type=int, default=120, help="seconds before a run is killed (max 300)")
    a = ap.parse_args()
    build = Path(a.build)
    template_path = build / "gladiusport_pad8.ini"
    if not (build / "gladius.exe").exists() or not template_path.exists():
        sys.exit(f"need {build / 'gladius.exe'} and a template {template_path}")
    template = template_path.read_text()
    timeout = min(a.timeout, 300)
    results = []
    try:
        for fps in a.rates:
            print(f"-- {fps} fps, script tick {'off' if a.tick_off else 'on'} ...", flush=True)
            r = run(build, fps, not a.tick_off, timeout, template)
            results.append(r)
            print(f"   got {r['fps_got']:.0f} fps, {r['steps']:.1f} script steps/s, spin {spin_text(r)}", flush=True)
    finally:
        template_path.write_text(template)                    # leave the template as it was
    print("\nrate  achieved  steps/s  spin")
    for r in results:
        print(f"{r['fps']:>4}  {r['fps_got']:>8.0f}  {r['steps']:>7.1f}  {spin_text(r)}"
              + ("" if r["installed"] or not r["tick"] else "  (tick NOT installed)"))


if __name__ == "__main__":
    main()
