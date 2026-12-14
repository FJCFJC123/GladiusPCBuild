"""Read-only texture call, table and matrix routing checks for retail Gladius."""
import argparse
import hashlib
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_MEM, X86_OP_REG, X86_OP_IMM

from audit_xbe_graphics import ROOT, SHA, csvfile
from xbe import Xbe


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def trace_matrix(x, code, key, helper=None):
    """Follow the original branches with symbolic source lanes, no game execution."""
    pc, stack, output = helper or 0x2B658A, [], {}
    src, dst, bias, prefix = "esi", "eax", 0x2C, 12
    if helper:
        src, dst = ("eax", "ecx") if key == 0x341 else ("ecx", "eax")
        bias = prefix = 0
    regs = {"ebx": "0", "edx": key}
    equal = above = False
    for _ in range(100):
        if pc == 0x2B67FE or (helper and code[pc].mnemonic == "ret"):
            check(not stack and set(output) == set(range(16)), f"incomplete {key:X}")
            return [output[i] for i in range(16)]
        i = code[pc]
        pc += i.size
        op, args = i.mnemonic, i.operands

        def value(a):
            if a.type == X86_OP_IMM:
                return a.imm
            if a.type == X86_OP_REG:
                return regs[i.reg_name(a.reg)]
            check(a.type == X86_OP_MEM and i.reg_name(a.mem.base) == src, i.op_str)
            offset = a.mem.disp + bias
            check(0 <= offset < 64 and offset % 4 == 0, i.op_str)
            return f"m{offset // 16}{offset % 16 // 4}"

        if op in ("cmp", "sub", "dec"):
            left = value(args[0])
            right = 1 if op == "dec" else value(args[1])
            equal, above = left == right, left > right
            if op != "cmp":
                regs["edx"] = left - right
        elif op in ("ja", "je", "jmp"):
            if op == "jmp" or (above if op == "ja" else equal):
                if args[0].type == X86_OP_MEM:
                    table = args[0].mem
                    check(table.scale == 4 and table.disp == 0x2B6830, "pointer table")
                    pc = x.u32(table.disp + 4 * regs["edx"])
                else:
                    pc = value(args[0])
        elif op == "movzx":
            base = args[1].mem.disp
            check(base == 0x2B6624 and 0x220 <= key <= 0x241, "index table")
            regs["edx"] = x.read(base + key, 1)[0]
            check(regs["edx"] < 4, "unresolved selector")
        elif op == "fld":
            stack.append(value(args[0]))
        elif op in ("mov", "fstp"):
            if args[0].type == X86_OP_REG:
                regs[i.reg_name(args[0].reg)] = value(args[1])
            else:
                mem = args[0].mem
                check(i.reg_name(mem.base) == dst and mem.disp % 4 == 0, i.op_str)
                if mem.disp >= prefix:
                    lane = (mem.disp - prefix) // 4
                    item = stack.pop() if op == "fstp" else value(args[1])
                    check(lane not in output, "duplicate lane")
                    output[lane] = "1" if item == 0x3F800000 else item
        elif op == "xor" and helper and args[0].reg == args[1].reg:
            regs[i.reg_name(args[0].reg)] = "0"
        elif op not in ("lea", "push", "pop"):
            raise ValueError(f"unhandled {i.address:X} {op}")
    raise ValueError("matrix route did not converge")


def audit(x):
    cs = Cs(CS_ARCH_X86, CS_MODE_32)
    cs.detail = True
    calls = []
    for target, sites in [
        (0x2AA4C0, [0x1BD067, 0x1BD079, 0x20A36D, 0x20A37D, 0x20A44F,
                    0x1BD52E, 0x1EE584, 0x1D6E1B, 0x22690D]),
        (0x2A8770, [0x1EC206, 0x1EC23B, 0x1BD4AF, 0x2198F3, 0x1EF0BB, 0x1EF0F8]),
        (0x2A5B00, [0x1EE6F3, 0x1BCD1C, 0x2A5DB4]),
        (0x2B3030, [0x2A8FCA]), (0x2B32C0, [0x2B349F, 0x2B3512]),
        (0x2B3540, [0x2B37FA, 0x2B389B]), (0x2B1B10, [0x2B6201]),
    ]:
        for site in sites:
            i = next(cs.disasm(x.read(site, 5), site))
            check(i.mnemonic == "call" and i.operands[0].type == X86_OP_IMM
                  and i.operands[0].imm == target, f"call {site:X}")
            calls.append((f"{site:08X}", f"{target:08X}"))
    for stage in range(4):
        check(x.u32(0x342FB0 + 4 * stage) == 0x81B00 + 64 * stage, "switch header")
        check(x.u32(0x2BA948 + 4 * (stage + 2)) == 0x400, "transform mask")
    for fmt, bits in [(6, 32), (0xC, 4), (0xE, 8), (0xF, 8)]:
        check(x.read(0x2BA4F0 + fmt, 1)[0] & 0x3C == bits, "format density")
    for va, f in [(0x33BE40, 256), (0x33B40C, 0.5)]:
        check(struct.unpack("<f", x.read(va, 4))[0] == f, "bias")
    for idx, v in enumerate([1, 3, 5, 2, 4, 6], 3):
        check(x.u32(0x2BB00C + idx * 4) == v << 16, "filter")
    start = 0x2B658A
    code = {i.address: i for i in cs.disasm(x.read(start, 0x2B67FE - start), start)}
    matrices = []
    helpers = {0x220: 0x2B5680, 0x230: 0x2B56D0, 0x231: 0x2B5730, 0x241: 0x2B5780,
               0x320: 0x2B57E0, 0x330: 0x2B5830, 0x331: 0x2B5890, 0x341: 0x2B58F0}
    for key, helper in helpers.items():
        lanes = trace_matrix(x, code, key)
        body = {i.address: i for i in cs.disasm(x.read(helper, 96), helper)}
        check(lanes == trace_matrix(x, body, key, helper), f"matrix mismatch {key:X}")
        matrices.append([f"{key:X}", f"{helper:08X}"] + [" ".join(lanes[j:j+4]) for j in range(0, 16, 4)])
    return calls, matrices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "graphics-audit")
    args = parser.parse_args()
    if hashlib.sha256(args.xbe.read_bytes()).hexdigest() != SHA:
        parser.error("Expected original build 5558 default.xbe")
    calls, matrices = audit(Xbe(args.xbe))
    args.out.mkdir(exist_ok=True, parents=True)
    csvfile(args.out, "texture_calls", "site target", calls)
    csvfile(args.out, "texture_matrices", "key helper group0 group1 group2 group3", matrices)
    print(f"{len(calls)} calls, {len(matrices)} matrix paths matched to helpers, four stage headers and masks checked")


if __name__ == "__main__":
    main()
