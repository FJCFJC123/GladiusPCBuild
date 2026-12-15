"""Verify build 5558 UI commands, text and overlay paths and optionally inspect local font assets."""
import argparse
import hashlib
import re
from pathlib import Path
from struct import unpack_from

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

from audit_xbe_graphics import ROOT, SHA, csvfile
from fx_archive import check
from ui_fonts import scan
from xbe import Xbe


CALLS = {
    # Frame order, all six callback submissions and consumers
    0x668B0: [0x68834], 0x1E89E0: [0x1CD389], 0x1AF8E0: [0x1CD3B3],
    0x1BFA30: [0x68850, 0x85217, 0x85227, 0xC0876, 0x1CD3E5, 0x1EBEE4],
    0x1BC570: [0x1CD3ED, 0x1FA890], 0x1EB6C0: [0x1CD3F2], 0x1931A0: [0x1CD3F7],
    0x209760: [0x1CD417], 0x183C20: [0x1CD41C],
    0x1BDB20: [0x1C155A], 0x1BCA50: [0x1C1570, 0x1BDFC0, 0x1E0251],
    0x1BD470: [0x1C15A8, 0x1BE7B0, 0x1E0263, 0x1DF0E3], 0x1BD260: [0x1C15AF, 0x1E0291],
    0x1D6D30: [0x1D601C], 0x1D5CB0: [0x1D6068], 0x1D5F00: [0x1D606F],
    0x2A8900: [0x1D6D38], 0x1D6630: [0x1D6D3F], 0x2A67C0: [0x1D6D71, 0x1D6E49],
    0x2AA4C0: [0x1D6E1B], 0x2AD680: [0x1D6E2D], 0x1BFE00: [0x1D60B8, 0x1D60D6],
    # Coordinates, clipping, queued and immediate draws
    0x6F3E0: [0x70205], 0x1BD090: [0x7021E, 0x183CB2, 0x1BDFE0],
    0x1BF590: [0x70227, 0x1AB1B0], 0x1EB440: [0xBF0E5], 0x1839B0: [0xBF0ED],
    0x1BFE90: [0x6FC05], 0x1BF730: [0x1BFECF], 0x1BFF30: [0x6FD64],
    0x1BF7D0: [0x1BFF7E], 0x70D70: [0x71652],
    0x1C25F0: [0x183D7E, 0x183DA9, 0x183E0B, 0x19323B, 0x1BE646, 0x1DF14C],
    0x1C2700: [0x70D65, 0x71286, 0x718A4, 0x1BE696],
    0x1C2910: [0x1BE91F], 0x1C2A40: [0x71009, 0x1934B6, 0x1BE97D],
    0x1C2C70: [0x1BE9B0, 0x1BEBE8, 0x1BEC56],
    0x1C2340: [0x70E93, 0x1BE7C9, 0x1CDDC2, 0x1CE1E2, 0x1CFB0F, 0x1D11B2,
               0x1DF25D, 0x1DF38F],
    0x700B0: [0x70EDC, 0x70F1B, 0x70F5A, 0x70F99, 0x1BE80F, 0x1BE84A, 0x1BE885, 0x1BE8C0],
    0x1C24E0: [0x70FA1, 0x1BE8C8, 0x1CE1D7, 0x1CE335, 0x1CFC37, 0x1D13F4, 0x1DF285],
    # Startup, font sharing, metrics and pages
    0x1CF3B0: [0x1CEB15], 0x1CF2C0: [0x1CEB1D], 0x1BDCC0: [0x1CEB4E],
    0x1E5D00: [0x1CEB60], 0x1CF070: [0x1CEB66],
    0x1CED90: [0x2FBDE, 0x19324C, 0x1CE33C, 0x1CEB6D, 0x1FA83A],
    0x1D14A0: [0x1CEB7C], 0x1E5AD0: [0x1CEB81],
    0x179C30: [0x1CF0AC], 0x1ADBF0: [0x1CF0CA], 0x1D17B0: [0x1CF217],
    0x1CEFA0: [0x1CF24C], 0x1D0EC0: [0x1D17E4], 0x1D0660: [0x1D0F9A],
    0x1AE7E0: [0x1D0723, 0x1D0C19], 0x1AEA80: [0x1D0730],
    0x179180: [0x1D0C90], 0x17A440: [0x1D0D52], 0x1CF560: [0x1D1854],
    # Text capture, measurement, layout, glyphs and prompts
    0x1C0590: [0x6F67F, 0x703D5, 0x70442, 0x1D610C],
    0x1BE4C0: [0x1C066E, 0x1C07FE, 0x1C09BC, 0x1C0A5E, 0x1C0AD8, 0x1C0D18],
    0x1BE540: [0x1C0544], 0x1BE450: [0x1C0F72], 0x1BF2B0: [0x1C0F81],
    0x1CF540: [0x1BEACF, 0x1BEAEF],
    0x1D1090: [
        0x2FC59, 0x2FC7F, 0x719A4, 0x1932E0, 0x19331F, 0x193342, 0x1BEA2F, 0x1BEAE3,
        0x1CE38E, 0x1D148D, 0x1D5F74, 0x1D5F8C, 0x1EBACB, 0x1FA871, 0x1FA889,
    ],
    0x1BD370: [0x1D10FE], 0x1BD3F0: [0x1D10F7], 0x1D0370: [0x1D111F],
    0x1CFFD0: [0x1D0395],
    0x178DF0: [0x193429, 0x1BE6BB, 0x1CF621, 0x1CFB04, 0x1D11A1, 0x1DF15E],
    0x1CF630: [0x1D01C5, 0x1D1342], 0x1CF450: [0x1D0123, 0x1CFE2F],
    0x1C25C0: [0x1D1353], 0x1CFDF0: [0x1D1365, 0x1DF27E, 0x1DF3AF], 0x1CF800: [0x1CFF9C],
    0x1CF5C0: [0x1D0088, 0x1D12AD], 0x1D0530: [0x1D12FC], 0x1CFC80: [0x1D008E, 0x1D1309],
    0x1CF8E0: [0x1CFB54, 0x1CFBA2, 0x1CFBF0, 0x1CFC2F],
    0x1CFA00: [0x1D057C], 0x1CFC50: [0x1D13F9], 0x2745DF: [0x1CF5CE],
    # Console, loading and exceptional paths
    0x182070: [0x182BD7], 0x1E0240: [0x18209D], 0x1CFCB0: [0x1E027C],
    0x1CF600: [0x1E0289], 0x1DEF30: [0x1E02A3], 0x1DEF60: [0x1E02B2],
    0x1CF520: [0x1D127E, 0x1DF22B], 0x1CFCE0: [0x2FC35, 0x193278, 0x1CE371, 0x1FA854],
    0x2FB00: [0x306D6], 0x716E0: [0x2FB75, 0x2FB9C], 0x71160: [0x7174F],
    0x1BC530: [0x193204, 0x1FA833], 0x193200: [0x193581],
    0x193500: [0x1AE6F4, 0x1AE724, 0x1AE79E, 0x1CD4AA],
    0x1BD030: [0x1CD4B2, 0x1FA820], 0x1FA810: [0x1AE795, 0x1CD4C6],
}

# Type, representative LEA, bytes, representative vptr store, table, slot 0, replay
COMMANDS = [
    ("viewport",         0x1BF51B, 0x1C, 0x1BF542, 0x356C0C, 0x1BF420, 0x1BDFB0),
    ("scissor",          0x1BF59B, 0x1C, 0x1BF5C2, 0x356C14, 0x1BF440, 0x1BDFD0),
    ("line",             0x1BF61B, 0x20, 0x1BF657, 0x356BFC, 0x1BF3E0, 0x1BE990),
    ("solid rectangle",  0x1BF6AB, 0x20, 0x1BF6E7, 0x356C38, 0x1BF340, 0x1BE610),
    ("image",            0x1BF73B, 0x28, 0x1BF786, 0x356BDC, 0x1BF360, 0x1BE650),
    ("image region",     0x1BF7DB, 0x34, 0x1BF84F, 0x356BE4, 0x1BF380, 0x1BE6A0),
    ("solid quad",       0x1BF8AB, 0x30, 0x1BF91B, 0x356BEC, 0x1BF3A0, 0x1BE8E0),
    ("textured quad",    0x1BF96B, 0x34, 0x1BF9DF, 0x356BF4, 0x1BF3C0, 0x1BE930),
    ("callback",         0x1BFA3B, 0x14, 0x1BFA54, 0x356C2C, 0x1BF4F0, 0x1BE000),
    ("projected circle", 0x1BFC91, 0x50, 0x1BFCA9, 0x356C40, 0x1BF4D0, 0x1BEC70),
    ("circle",           0x1C034B, 0x1C, 0x1C037C, 0x356C04, 0x1BF400, 0x1BEB50),
    ("console text",     0x1C1035, 0x28, 0x1BE460, 0x356C1C, 0x1BF460, 0x1BE9C0),
    ("styled text",      0x1C0627, 0x30, 0x1BE4CC, 0x356C24, 0x1BF480, 0x1BEA40),
]
OPS = {
    0x1D09AD: "mov byte ptr [esi + edx + 0xd], al", 0x1D09B9: "mov word ptr [esi + ecx + 0xe], ax",
    0x1CF5CA: "push 3", 0x1CF5E5: "cmp esi, 9", 0x1D0562: "or edx, 0xffffff",
    0x1CFAE3: "mulss xmm0, dword ptr [0x358360]", 0x1CFAF6: "mulss xmm0, dword ptr [0x35835c]",
    0x1CFF50: "addss xmm2, dword ptr [0x358364]", 0x1D1277: "push 0xffd8a856",
    0x1C2519: "add eax, 0x40001818", 0x1C254F: "mov dword ptr [eax], 0x417fc",
    0x1C2555: "mov dword ptr [eax + 4], 0", 0x1DF3BC: "jmp 0x1c24e0",
    0x1934EA: "call dword ptr [0x49c2f0]", 0x19358E: "jmp 0x1bd030",
    0x1FA810: "mov eax, dword ptr [ecx + 0x148]", 0x1FA895: "jmp 0x1fa820",
    0x68845: "push 0x68830", 0x68839: "jmp 0x1bdb20", 0x85212: "push 0x85160",
    0x85222: "push 0x851d0", 0xC0871: "push 0x1eb880", 0x1EBEDF: "push 0x1eb880",
    0x1CD3E0: "push 0x1ccbb0", 0x1BC570: "jmp 0x1c1550", 0x1CCBB0: "mov ecx, 0x4cac18",
    0x1CCBB5: "jmp 0x1d5fa0", 0x1D5FA8: "test al, 1", 0x1D5FB0: "test al, 8",
    0x1D604F: "call eax", 0x1D6D44: "cmp dword ptr [esi + 0x58], 2",
    0x1D6E20: "push 0x18", 0x1D6E22: "add esi, 0xec", 0x1D6E29: "push 4", 0x1D6E2B: "push 6",
    0x1BF2B7: "mov dword ptr [eax + 8], edx", 0x1BF2BA: "mov dword ptr [eax + 4], 0",
    0x1BF2D1: "mov dword ptr [edx + 4], eax", 0x1BE004: "call dword ptr [ecx + 0x10]",
    0x1C1550: "mov eax, dword ptr [0x38000c]", 0x1C1557: "je 0x1c15d0",
    0x1C1598: "movss dword ptr [0x4b329c], xmm2", 0x1C15A0: "movss dword ptr [0x4b3298], xmm0",
    0x1C15B4: "mov esi, dword ptr [0x4bc2b0]", 0x1C15C5: "call dword ptr [edx + 4]",
    0x1C15C8: "mov esi, dword ptr [esi + 4]", 0x1C15CD: "jne 0x1c15c1",
    0x1C15D0: "mov dword ptr [0x380008], 0x4b32a0", 0x1C15DA: "mov dword ptr [0x4b42a4], 0x4bc2a8",
    0x1C15E4: "mov dword ptr [0x4b42a0], 0x4b42a8", 0x1C15EE: "mov dword ptr [0x4bc2b0], 0",
    0x1C15F8: "mov dword ptr [0x4bc2b4], 0", 0x1C05D9: "cmp edx, 0x1000",
    0x1C05E2: "jge 0x1c06a6", 0x1C05EE: "mov dword ptr [0x380008], eax",
    0x1C0615: "mov edx, 0x300", 0x1C062D: "jae 0x1c06a6",
    0x1BE54C: "mov dword ptr [eax], 0x356c24", 0x1C1053: "mov dword ptr [eax], 0x356c1c",
    0x1BE6B0: "mov ecx, dword ptr [esi + 0x2c]", 0x1BE6D1: "movzx ecx, word ptr [ecx + 0x9c]",
    0x1BE6F4: "movzx ecx, word ptr [ecx + 0x9e]", 0x1BE71D: "movzx edi, word ptr [ecx + 0x18]",
    0x1BE742: "movzx edx, word ptr [eax + 0x1a]", 0x1BE76F: "movss dword ptr [esi + 0x1c], xmm4",
    0x1BE7A9: "movss dword ptr [esi + 0x28], xmm1", 0x1BE7C3: "push 0x14",
    0x1BE7C5: "push 4", 0x1BE7C7: "push 6", 0x1C20A6: "mov eax, 0x7fa", 0x1C20AB: "div esi",
    0x1C20B1: "cmp ecx, 0x4bf0f4", 0x1C2389: "and eax, 0xfffffffc",
    0x1CF58A: "mov ecx, dword ptr [eax + 0x308]", 0x1CF59A: "mov byte ptr [eax + esi + 0xd], 0",
    0x1CF633: "test ah, 1", 0x1CF657: "movzx esi, word ptr [eax + 0xe]",
    0x1CF65B: "movzx eax, byte ptr [eax + 0xd]", 0x1CF667: "jl 0x1cf67f",
    0x1CF670: "movzx edi, byte ptr [edx]", 0x1CF675: "je 0x1cf68a", 0x1CF677: "dec eax",
    0x1CF678: "add edx, 4", 0x1CF67D: "jge 0x1cf670", 0x1CF68A: "movsx eax, word ptr [edx + 2]",
    0x1CFA06: "cmp ecx, 0x10", 0x1CFA15: "mov dword ptr [eax + 0x4caa00], edx",
    0x1D10CE: "test ah, 4", 0x1D1194: "movzx eax, byte ptr [eax + ebp + 0xc]",
    0x1D11A6: "push 0x1c", 0x1D11A8: "lea eax, [edi*4]", 0x1D11B0: "push 8",
    0x1D12E0: "test eax, 0xffffff", 0x1D131D: "mulss xmm0, dword ptr [0x33b6ac]",
}
PROMPTS = ("Confirm", "Cancel", "Menu", "Info", "SkillPoint", "Up", "Down", "Left", "Right")
ICONS = (0, 1, 2, 3, 4, 2, 0, 3, 1)


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    for dest, sites in CALLS.items():
        for site in sites:
            ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
            check(ins and ins.bytes[0] == 0xE8 and ins.operands[0].type == X86_OP_IMM
                  and ins.operands[0].imm == dest, f"call {site:08X}")
    # A byte scan is a cross-check for missed direct calls. Decode each expected site above.
    name, base, _, offset, length, _ = x.sections[0]
    check(name == ".text", "first section")
    code = x.data[offset:offset+length]
    targets = {addr: [] for addr in (0x1BFA30, 0x1BC570, 0x1D1090, 0x1CFDF0)}
    for match in re.finditer(b"\xe8", code[:-4]):
        i = match.start()
        dest = base+i+5 + unpack_from("<i", code, i+1)[0]
        if dest in targets:
            targets[dest].append(base+i)
    for dest, sites in targets.items():
        check(sites == sorted(CALLS[dest]), f"direct call candidates for {dest:08X}")
    for site, expected in OPS.items():
        ins = next(cs.disasm(x.read(site, 15), site, count=1), None)
        check(ins and f"{ins.mnemonic} {ins.op_str}" == expected, f"operation {site:08X}")
    for name, reserve, size, store, table, first, replay in COMMANDS:
        lea = next(cs.disasm(x.read(reserve, 15), reserve, count=1), None)
        mov = next(cs.disasm(x.read(store, 15), store, count=1), None)
        check(lea and lea.mnemonic == "lea" and lea.operands[1].type == X86_OP_MEM
              and lea.operands[1].mem.disp == size, name + " size")
        check(mov and mov.mnemonic == "mov" and mov.operands[0].type == X86_OP_MEM
              and mov.operands[0].mem.disp == 0 and mov.operands[1].type == X86_OP_IMM
              and mov.operands[1].imm == table, name + " constructor")
        check((x.u32(table), x.u32(table + 4)) == (first, replay), name + " vtable")
    check(x.u32(0x3805F4) == 2, "permanent font slot")
    for site, value in [(0x33EAF4, 320), (0x3415B8, 240), (0x343E88, 600), (0x33E294, 448),
                        (0x358364, 1/512), (0x358360, 34/320), (0x35835C, 34/240)]:
        check(abs(unpack_from("<f", x.read(site, 4))[0] - value) < 1e-7, f"scale {site:08X}")
    for i, (name, icon) in enumerate(zip(PROMPTS, ICONS)):
        ptr = x.u32(0x380618 + 4*i)
        check(x.read(ptr, len(name) + 1) == name.encode() + b"\0", name)
        check(x.u32(0x358298 + 4*i) == icon, name + " icon")
    print(sum(map(len, CALLS.values())), "calls,", len(OPS), "operations,",
          len(COMMANDS), "record sizes, constructors and vtables,", len(PROMPTS), "prompts checked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    x = Xbe(args.xbe)
    audit(x)
    if args.bec:
        stats, reports = scan(x, args.bec)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, (header, rows) in reports.items():
            csvfile(args.out, "ui_" + name, header, rows)
        print(dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
