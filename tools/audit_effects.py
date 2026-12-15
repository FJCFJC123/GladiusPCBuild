"""Verify build 5558 FX dispatch and optionally compare local Xbox BEC text and packed effects."""
import argparse
import hashlib
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM

from audit_xbe_graphics import ROOT, SHA, csvfile
from fx_archive import check, scan
from xbe import Xbe


CALLS = {
    # Catalog, shared dictionaries and token streams
    0x87CE0: [0x6DFC1, 0x7FDD1, 0x163BC0], 0x848E0: [0x87DEF],
    0x1E5D00: [0x84910], 0x1E6270: [0x8491A, 0x84928], 0x1ACA20: [0x84931],
    0x1AD0D0: [0x84955], 0x1AD290: [0x8495D], 0x1AD0E0: [0x1AD355],
    0x1ACA40: [0x1AD344, 0x1AD407], 0x1AD900: [0x1ADC3A], 0x1E5B10: [0x1AD93E],
    0x1E5F50: [0x1AD9FA], 0x1AEA80: [0x1ADAE0], 0x1AD390: [0x1AD7A1],
    0x1E62A0: [0x88166, 0x88170], 0x1E5AD0: [0x88178],
    # Asset creation and parser dispatch
    0x87A00: [0x88052], 0x879B0: [0x87C1C], 0x19700: [0x879DC],
    0x192B0: [0x197A4], 0x18F60: [0x19392], 0x1BB6B0: [0x190B7, 0x19165],
    0x1B4CE0: [0x1BB830], 0x1B2A80: [0x1B4D1E],
    0x1BB410: [0x1BB8F1], 0x1BAB60: [0x1BB4B4], 0x1BA010: [0x1BAC42],
    0x1BB330: [0x1BB96C], 0x1BA8C0: [0x1BB3D4], 0x1B9D40: [0x1BA9A2],
    0x1BB4F0: [0x1BB9E6], 0x1BAE00: [0x1BB594], 0x1BA320: [0x1BAED0],
    0x200080: [0x200A35, 0x200A59], 0x200E80: [0x201F8F], 0x200900: [0x2027F6],
    0x1B8240: [0x1B953D], 0x1B28C0: [0x1B8283], 0x203DA0: [0x1BA477, 0x1BA528],
    0x1B62C0: [0x1BBAF4], 0x1B5DB0: [0x1B6364],
    0x1BB5D0: [0x1BBA62], 0x1BB090: [0x1BB674], 0x1BA5F0: [0x1BB172],
    0x84B90: [0x1B7408], 0x85430: [0x1B7438], 0x87860: [0x87C4A],
    # Entry points, handles and attachments
    0x86D80: [0x870D2, 0x872A2, 0x87448], 0x86DB0: [0x875A6], 0x86DE0: [0x87706],
    0x1B9810: [0x86D9E], 0x1B9B90: [0x86DC9], 0x1B99E0: [0x86DF9],
    0x15890: [0x1B98B1, 0x1B98CA], 0x1B4C80: [0x1B9842, 0x1B9A1C, 0x1B9BCE],
    0x1B8F60: [0x1B9889, 0x1B9A59, 0x1B9C0A], 0x1B8950: [0x1B9941, 0x1B9AE1, 0x1B9CA1],
    0x1B9240: [0x1B9773], 0x1B91D0: [0x1B978A], 0x203880: [0x1B97A1],
    0x1B92B0: [0x1B97B8], 0x1A82C0: [0x1B6DB3], 0x1B6180: [0x1B6E0F],
    0x1A5990: [0x1B6275], 0x1E6E90: [0x1B628B], 0x1B19A0: [0x6E515],
    # List order and drawing
    0x1B11F0: [0x1B185F], 0x1B1150: [0x1B1864], 0x1B1290: [0x1B1869],
    0x1B1470: [0x1B186E], 0x1B1330: [0x1B1873], 0x1B13D0: [0x1B1878],
    0x1BFA30: [0x85217, 0x85227],
    0x1AF8E0: [0x851A9, 0x851EF, 0x1CD3B3], 0x208940: [0x1AF90D],
    0x205CD0: [0x1AF914], 0x1B59A0: [0x1AF91B], 0x1EA120: [0x1AF922],
    0x202850: [0x1AF929], 0x1FEE90: [0x1AF930], 0x2054D0: [0x2058EE],
    0x1B0A40: [0x1E93A3], 0x1AF580: [0x1B0CB1], 0x1C25C0: [0x1B0CB9, 0x2012CE],
    0x2029A0: [0x2035D6], 0x1B2560: [0x202CE4], 0x202AC0: [0x202DF7],
    0x2094A0: [0x1B0B0E, 0x201080, 0x2010E0],
    0x201050: [0x202B69], 0x209420: [0x201076, 0x2010D6], 0x2007A0: [0x2012F9],
    0x1C2340: [0x1B0AD5, 0x1B0C5D, 0x202B54, 0x205ACF, 0x205B6A, 0x207183],
    0x1B2780: [0x1B0A95, 0x1B0C3B, 0x202D32, 0x205B56],
    0x178DF0: [0x1B268D], 0x1BD260: [0x1B26B8], 0x1BD670: [0x1B26D2],
    0x1BD6A0: [0x1B26D9], 0x1BD630: [0x1B26E6, 0x1B270B], 0x1BD900: [0x1B26F5],
    0x1BD220: [0x1B26FD, 0x1B2721], 0x1BD1E0: [0x1B271A], 0x1BD700: [0x1B272C],
    0x1BD6D0: [0x1B2733], 0x1BD770: [0x1B273E], 0x1BD730: [0x1B2702, 0x1B2753],
}

# First five slots, including destructor, evaluation, update (+0C) and draw (+10).
VTABLES = {
    0x3569E0: (0x1B7CE0, 0x204AF0, 0x204180, 0x206410, 0x2058D0),
    0x3569F8: (0x1B8190, 0x1E99C0, 0x1E8D80, 0x1EADF0, 0x1E9350),
    0x359AB4: (0x2035F0, 0x2015E0, 0x200160, 0x203700, 0x202C00),
    0x359908: (0x1FFAE0, 0x1FE750, 0x1FDC20, 0x1FFCF0, 0x1FDC40),
    0x356A18: (0x1B8890, 0x207950, 0x2068E0, 0x209070, 0x208510, 0x207130),
    0x356AF8: (0x1B8E10, 0x1B5370, 0x1B2DE0, 0x1B6C60, 0x1B6DD0),
    0x356A30: (0x1B89F0, 0x1B3060, 0x1B3080, 0x1B96A0, 0x1B3090),
    0x356C2C: (0x1BF4F0, 0x1BE000),
}
OPS = {
    0x1ADA1C: "mov dword ptr [esi + 0x155c], eax", 0x1ADA34: "mov dword ptr [esi + 0x1560], eax",
    0x1B1820: "mov al, byte ptr [0x4b2b5c]", 0x1B1846: "mov byte ptr [0x4b2b5c], 1",
    0x1B187D: "jmp 0x1b0f90", 0x1AF8E9: "mov byte ptr [0x4b2b5c], 0",
    0x1AF904: "mov eax, dword ptr [0x4b2b74]", 0x1BE004: "call dword ptr [ecx + 0x10]",
    0x85212: "push 0x85160", 0x85222: "push 0x851d0",
    0x8519F: "mov dword ptr [0x4b2cb0], 0x80000000", 0x851E5: "mov dword ptr [0x4b2cb0], 0x40000000",
    0x870F6: "or ecx, 0x40000000", 0x8710A: "or edx, 0x80000000", 0x87122: "or ecx, 5",
    0x1B6D06: "call dword ptr [edx + 4]", 0x1B6D66: "call dword ptr [edx + 0xc]",
    0x1B6E03: "cmp word ptr [ecx + 0xa], 3", 0x1B89B0: "mov byte ptr [esi + 0x41], al",
    0x1B96AB: "test byte ptr [edi + 0x10], 5", 0x1B96AF: "movss xmm1, dword ptr [0x49c214]",
    0x1B96B9: "movss xmm1, dword ptr [0x49c218]", 0x1B96F0: "mulss xmm0, dword ptr [0x49c218]",
    0x1B9704: "movss dword ptr [esi + 0x58], xmm0", 0x1B971E: "cmp al, 0xff",
    0x1B0A65: "cmp esi, dword ptr [0x4e10c0]", 0x1B0ACF: "push 0xc", 0x1B0AD1: "push 0",
    0x1B0AD3: "push 8", 0x1B2780: "jmp 0x1b2650", 0x1B26CC: "test byte ptr [ebx + 0x31], 2",
    0x1B26DE: "test byte ptr [ebx + 0x31], 4", 0x1B26EB: "push 0x3f000000", 0x1B26F0: "push 0x204",
    0x1B2716: "test al, 0x41", 0x1B2726: "test byte ptr [ebx + 0x31], 0x10",
    0x1B2738: "test byte ptr [ebx + 0x31], 8", 0x1B2968: "mov eax, 1", 0x1B2975: "xorps xmm0, xmm0",
    0x1B29A0: "mov word ptr [ecx + 0xd8], ax", 0x1B29A7: "mov word ptr [ecx + 0xda], ax",
    0x1B29AE: "movss dword ptr [ecx + 0xdc], xmm0", 0x20359E: "mov word ptr [esi + 0x94], dx",
    0x2035AC: "mov word ptr [esi + 0x96], ax", 0x2035B9: "mov dword ptr [esi + 0x98], ecx",
    0x2035BF: "mov edx, dword ptr [edi + 0x98]", 0x2035CB: "mov dword ptr [esi + 0x88], edx",
    0x2019DD: "movss xmm1, dword ptr [0x49c218]", 0x2019E5: "divss xmm1, xmm0",
    0x2019E9: "mulss xmm1, dword ptr [ecx + 0x98]", 0x2019F9: "movss xmm0, dword ptr [ecx + 0x98]",
    0x201A2C: "movss dword ptr [esi + 0x88], xmm0", 0x201A44: "movss dword ptr [esi + 0x6c], xmm0",
    0x20200C: "cvttss2si eax, dword ptr [esi + 0x6c]", 0x202028: "movss dword ptr [esi + 0x6c], xmm1",
    0x202D45: "movss xmm0, dword ptr [0x49c210]", 0x202D50: "subss xmm0, dword ptr [esi + 0x84]",
    0x202D58: "mulss xmm0, dword ptr [esi + 0x98]", 0x202D60: "cvttss2si eax, xmm0",
    0x202D65: "idiv edi", 0x202D70: "idiv ecx", 0x202D8C: "idiv ecx",
    0x202B48: "push 0xc", 0x202B4A: "lea eax, [ebp*4]", 0x202B52: "push 8", 0x202B5E: "je 0x202b79",
    **{site: "call dword ptr [eax + 0x10]" for site in
       (0x2089AF, 0x205D4C, 0x1B59F5, 0x1EA1BD, 0x2028D0, 0x1FEF02)},
}
TOKENS = """
FX_EMITER: FX_SPRITE: FX_RING: FX_EFFECT: FX_PARTICLE: FX_PARAMGRAPH: ENVELOPE: FX_DONE
FX_TEXNAME: TEXTURENAME: FX_NODENAME: NODENAME: FX_COLOR: FX_TEXATTRIB: TEX_ATTRIB:
FX_DRAWTYPE: FX_EMT_LIGHT: FX_EMT_LAUNCH: FX_EMT_TRIGGER: FX_LIFESPAN: FX_DELAY: FX_COUNT:
FX_PERIOD: FX_NAME: FX_LOOP: FX_RATE: FX_LIFE_RANGE: FX_LAUNCH_RANGE: FX_FADE_RANGE:
FX_M3K_VERSION: FX_EFFECT_PACKET: FX_EFFECT_NAME: FX_EFFECT_LAUNCH: FX_EFFECT_DELAY:
FX_EFFECT_COUNT: FX_EFFECT_RATE: FX_FRAMERATE: FX_FRAMESWIDE: FX_FRAMESHIGH: FX_BLANKFX:
FX_LIGHTNING:
""".split()


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    for dest, sites in CALLS.items():
        for site in sites:
            ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
            check(ins and ins.bytes[0] == 0xE8 and ins.operands[0].type == X86_OP_IMM
                  and ins.operands[0].imm == dest, f"call {site:08X}")
    for site, expected in OPS.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
        check(ins and f"{ins.mnemonic} {ins.op_str}" == expected, f"operation {site:08X}")
    for table, slots in VTABLES.items():
        for i, dest in enumerate(slots):
            check(x.u32(table + i*4) == dest, f"vtable {table:08X} slot {i}")
    for i, token in enumerate(TOKENS):
        record = 0x37FDD8 + 8*i
        check(x.u32(record + 4) == 12 + i and
              x.read(x.u32(record), len(token) + 1) == token.encode() + b"\0", token)
    for addr, value in [(0x3560B0, b".brf\0"), (0x33BA7C, b"none\0"),
                        (0x3415BC, b"null\0"), (0x356274, b"NoFX\0")]:
        check(x.read(addr, len(value)) == value, f"literal {addr:08X}")
    print(sum(map(len, CALLS.values())), "calls,", len(OPS), "operations,",
          sum(map(len, VTABLES.values())), "virtual slots,", len(TOKENS), "FX tokens and literals checked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    audit(Xbe(args.xbe))
    if args.bec:
        stats, reports = scan(args.bec, set(TOKENS))
        args.out.mkdir(parents=True, exist_ok=True)
        for name, (header, rows) in reports.items():
            csvfile(args.out, "fx_" + name, header, rows)
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
