"""Verify retail Gladius framebuffer calls, formats and display mode records."""
import argparse
import hashlib
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

from audit_xbe_graphics import ROOT, SHA, csvfile
from xbe import Xbe

CALLERS = {
    0x1EE1A0: [0x209CCE], 0x1EE400: [0x209D0F], 0x21B620: [0x1EE442],
    0x21B5D0: [0x21B655, 0x21B6F6], 0x21B560: [0x21B687, 0x21B722],
    0x2AE820: [0x1EE4B1], 0x2E8A0D: [0x1EEBFD, 0x1EEC28],
    0x2A9E00: [0x1EE200, 0x1EEBC7], 0x2A9E20: [0x1EE210, 0x1EEBD2, 0x209653, 0x209682],
    0x2B2F70: [0x2B2365, 0x2B2372], 0x2B30F0: [0x2B2588, 0x2B2772],
    0x2B1020: [0x2B2646, 0x2B273F, 0x2B27F9],
    0x2A9340: [0x1CCA8A, 0x1CD481, 0x1CD5A1, 0x1CD60E, 0x1CD897, 0x1CD97F,
               0x209662, 0x209691, 0x2096AF, 0x2ACBB2, 0x2ACDF8],
    0x2AE390: [0x2A9364, 0x2A93C8], 0x2AE790: [0x2A9389, 0x2A93B4],
    0x2B3250: [0x2A93D5], 0x2A8F40: [0x2A93DB], 0x2A6060: [0x2A9505],
    0x2B3130: [0x2A9587, 0x2AF804], 0x2A6230: [0x2A9599],
    0x2A9E40: [0x225485, 0x2262C9, 0x2A6578, 0x2ACBBE],
    0x209760: [0x1BCAD9, 0x226304, 0x1CD62A, 0x1CD99E],
    0x2A71E0: [0x20996E, 0x20997A, 0x209986],
    0x2AAF40: [0x1BCC1F, 0x1BD14E, 0x21A846, 0x21AA21, 0x2AA039],
    0x2A4EE0: [0x2AA03E], 0x2A5E70: [0x2AA053],
    0x1BC530: [0x1CD54F], 0x2095D0: [0x1BC55E, 0x1CD8A6],
    0x2AF7D0: [0x20958E, 0x20960D], 0x2A9AD0: [0x1CD49C],
    0x20A350: [0x1CD4A1], 0x2AD680: [0x20A6D3], 0x2AD1C0: [0x1CCABA, 0x1CD52F],
    0x1BD030: [0x1831FE, 0x1936C3, 0x1CCBD1, 0x1CD4B2, 0x1FA820],
    0x209E20: [0x1BD030], 0x2AD0D0: [0x209E3D],
    0x2ABFB0: [0x2AD10E, 0x2AD14E, 0x2AD0AA], 0x2AC060: [0x2AD12B, 0x2AD16B],
    0x2ACD90: [0x2AD137], 0x2ACF80: [0x2AD176], 0x2AD090: [0x2AD17D],
    0x2ACB10: [0x2ACDEB], 0x2AC450: [0x2ACE2B], 0x2AC870: [0x2ACE30],
    0x2ACC10: [0x2ACEE8], 0x2AC990: [0x2ACEF2], 0x2ACBA0: [0x2ACEFE],
    0x2ADCD0: [0x2ACCDD, 0x2ACCE8, 0x2ACD1C, 0x2ACD33, 0x2ACD63, 0x2ACD7A],
    0x2B4010: [0x2B44FD, 0x2B4131], 0x2B1BC4: [0x2B406A],
}

# Immediates read from instructions, including packet count bits.
OPERANDS = {
    0x1EE45D: 6, 0x1EE473: 0x2A, 0x1EE483: 0x2012,
    0x1EEBD7: 2560, 0x1EEBEE: 0x2E, 0x1EEBF3: 960, 0x1EEBF8: 640,
    0x1EEC0B: 2560, 0x1EEC19: 0x3F, 0x1EEC1E: 960, 0x1EEC23: 640,
    0x2B23CC: 0x4000, 0x2B28AE: 0xC0120, 0x2A940C: 2,
    0x2A948B: 0x4020C, 0x2A94BD: 0x40210, 0x2A94DF: 0x40214,
    0x2A94FD: 0x2A9420, 0x2A9523: 0x4030C, 0x2A9545: 0x4032C,
    0x2A6488: 0x40208, 0x2A6552: 0x41D7C, 0x2A6043: 0x80394,
    0x2AB0AF: 0x80200, 0x2AB0C9: 0x402B4, 0x2AB0E0: 0x402C0, 0x2AB0F3: 0x402E0,
    0x2AFAE4: 0x81D98, 0x2AFB09: 0xC1D8C, 0x2AD0FA: 5, 0x2AD188: 0xFF1000,
    0x2AD024: 0x4012C, 0x2AD05C: 0x40130, 0x2AD071: 0x40210,
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True

    def imm(site):
        i = next(cs.disasm(x.read(site, 15), site))
        check(i.operands[-1].type == X86_OP_IMM, f"operand {site:X}")
        return i.operands[-1].imm

    edges = []
    for target, sites in CALLERS.items():
        for site in sites:
            check(x.read(site, 1) == b"\xe8" and imm(site) == target, f"call {site:X}")
            edges.append((f"{site:08X}", f"{target:08X}"))
    for site, target in [(0x19358E, 0x1BD030), (0x209E10, 0x2AD0D0)]:
        check(x.read(site, 1) == b"\xe9" and imm(site) == target, f"tail jump {site:X}")
    for site, expected in OPERANDS.items():
        check(imm(site) == expected, f"immediate {site:X}")
    modes = []
    for idx in range(18):
        w, h, a, b = struct.unpack("<IIBBxx", x.read(0x385820 + idx * 12, 12))
        modes.append((idx, w, h, a, b))
    expected = {(w, h, a, b) for w in (640, 720) for h in (480, 576)
                for a in (0, 1) for b in (0, 1)}
    expected.update([(1280, 720, 1, 1), (1920, 1080, 0, 1)])
    check({row[1:] for row in modes} == expected and modes[0][1:] == (640, 480, 0, 0), "modes")
    pitches = [x.u32(0x2BA8E0 + i * 4) for i in range(26)]
    check(pitches == sorted(set(pitches)) and all(p % 64 == 0 for p in pitches), "pitch list")
    check(next(p for p in pitches if p >= 640 * 4) == 2560, "640-wide 32-bit pitch")
    depth = []
    for i in range(8):
        j = i % 4
        scale = x.u32(0x2B3298 + i * 4)
        clear = x.u32(0x2AFB98 + i * 4)
        check(scale == (0x2B326F, 0x2B3289, 0x2B3262, 0x2B327C)[j], "depth scale path")
        check(clear == (0x2AF8FF, 0x2AF969, 0x2AF8CD, 0x2AF931)[j], "clear path")
        bits = imm(scale + 4)
        addr = (0x359DE0, 0x366408, 0x366418, 0x366410)[j]
        if j % 2:
            bits_clear = struct.pack("<f", struct.unpack("<d", x.read(addr, 8))[0])
        else:
            bits_clear = x.read(addr, 4)
        check(struct.pack("<I", bits) == bits_clear, "clear and viewport scale")
        selector = x.read(0x2B323C + i, 1)[0]
        check(selector == j // 2 and x.u32(0x2B3234 + selector * 4) ==
              (0x2B31D1, 0x2B31E5)[selector], "depth format")
        depth.append((f"{i + 0x2A:02X}", f"{scale:08X}", f"{clear:08X}",
                      f"{bits:08X}", f"{(0x20, 0x10)[selector]:02X}"))
    return sorted(edges), modes, depth


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    edges, modes, depth = audit(Xbe(args.xbe))
    args.out.mkdir(parents=True, exist_ok=True)
    csvfile(args.out, "display_calls", "site target", edges)
    csvfile(args.out, "display_modes", "index width height option0 option1", modes)
    csvfile(args.out, "display_depth", "format scale_va clear_va scale_float_bits depth_bits", depth)
    print(f"{len(edges)} calls, two tail jumps, {len(OPERANDS)} operands, "
          f"{len(modes)} modes, {len(depth)} depth entries and 26 pitches checked")


if __name__ == "__main__":
    main()
