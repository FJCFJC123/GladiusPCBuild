"""Function registry for the renderer overhaul (plan Phase 4).

Builds docs/registry/functions.csv and the summary tables used by docs/REGISTRY.md from:
  * build/graphics-audit/verified_labels.tsv  (the Ghidra label ledger: address, name, comment)
  * the retail default.xbe                     (Capstone pass: convention, arguments, callers, callees, globals)
  * docs/*.md function-index tables            (which document introduced each label)
  * build/graphics-audit/coverage/port_matrix.csv (which library entries the current PC port already replaces)
  * docs/registry/audit_verdicts.csv           (independent audit verdict and confidence per address)
  * docs/registry/overrides.csv                (hand-written classification overrides and notes)

Classification follows the plan: Preserve / Bridge / Replace / Retire / Investigate. Rules are in CLASS_RULES
(prefix and keyword based) and overrides.csv wins over rules. Everything derived from bytes carries a
confidence; nothing here is a runtime observation.

    python -B tools/registry.py ../Protius/default.xbe
    python -B tools/registry.py ../Protius/default.xbe --audit "C:/.../renderer_re_audit.csv"
"""
import argparse
import csv
import glob
import os
import re
import struct
import sys
from collections import Counter, OrderedDict, defaultdict

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone import CS_AC_READ, CS_AC_WRITE
from capstone.x86 import (X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_ECX, X86_REG_EDX, X86_REG_ESP, X86_REG_EBP,
                          X86_REG_CX, X86_REG_CL, X86_REG_CH, X86_REG_DX, X86_REG_DL, X86_REG_DH)

REG_FAMILY = {X86_REG_ECX: X86_REG_ECX, X86_REG_CX: X86_REG_ECX, X86_REG_CL: X86_REG_ECX, X86_REG_CH: X86_REG_ECX,
              X86_REG_EDX: X86_REG_EDX, X86_REG_DX: X86_REG_EDX, X86_REG_DL: X86_REG_EDX, X86_REG_DH: X86_REG_EDX}

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xbe import Xbe  # noqa: E402
from kernel_names import KERNEL_IMPORTS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIT_DIR = os.path.join(ROOT, 'build', 'graphics-audit')
REG_DIR = os.path.join(ROOT, 'docs', 'registry')
KTHUNK = 0x33B160
MAX_BODY = 0x8000
MAX_INSNS = 6000

# ----------------------------------------------------------------------------------------------- classification
# (subsystem, classification, phase, rule text). First matching rule wins; overrides.csv beats all of these.
from registry_rules import CLASS_RULES, CLASS_ORDER, PLAN_ROLES  # noqa: E402


def classify(name):
    for pat, subsystem, cls, phase, why in CLASS_RULES:
        if re.search(pat, name):
            return subsystem, cls, phase, why
    return 'Unassigned', 'Investigate', 0, 'No rule matched the name.'


# ----------------------------------------------------------------------------------------------- inputs
def load_labels(path):
    out = OrderedDict()
    with open(path, encoding='utf-8', errors='replace') as f:
        for r in csv.DictReader(f, delimiter='\t'):
            out[int(r['address'], 16)] = dict(name=r['name'], comment=r.get('comment', ''), checked=r.get('checkedBy', ''),
                                              source='ledger')
    return out


def add_ghidra_and_api_labels(labels, ghidra_tsv, api_csv):
    """Named functions that pre-date the ledger (original project Ghidra names: D3DDevice_*, CDevice::*, XG*) and the
    88 library entries of the port's API table. Unnamed FUN_* entries are not registry rows."""
    api = {}
    if os.path.exists(api_csv):
        with open(api_csv, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                api[int(r['va'], 16)] = r
    if os.path.exists(ghidra_tsv):
        with open(ghidra_tsv, encoding='utf-8', errors='replace') as f:
            for r in csv.DictReader(f, delimiter='\t'):
                a = int(r['address'], 16)
                name = (r.get('label') or '').strip()
                if a in labels:
                    continue
                if (not name or name.startswith('FUN_')) and a in api:
                    name = api[a]['name']
                if not name or name.startswith('FUN_') or name.startswith('thunk_FUN'):
                    continue
                labels[a] = dict(name=name, comment='', checked='', source='api' if a in api else 'ghidra')
    for a, r in api.items():
        if a not in labels:
            labels[a] = dict(name=r['name'], comment='', checked='', source='api')
    return api


def add_proposed_entries(labels, path):
    """Code the audits reached by hand that has no Ghidra function yet (docs/registry/undefined_entries.csv)."""
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                a = int(r['address'], 16)
                if a not in labels:
                    labels[a] = dict(name=r['proposed_name'], comment=r.get('evidence', ''), checked='', source='proposed')


def load_ghidra_functions(path):
    s = set()
    if os.path.exists(path):
        with open(path, encoding='utf-8', errors='replace') as f:
            for r in csv.DictReader(f, delimiter='\t'):
                try:
                    s.add(int(r['address'], 16))
                except ValueError:
                    pass
    return s


DOC_ROW = re.compile(r'^\|\s*([0-9A-Fa-f]{8})\s*\|\s*`?([A-Za-z_][\w:]*)`?\s*\|')


ADDR_TOKEN = re.compile(r'(?<![0-9A-Fa-f])([0-9A-Fa-f]{8})(?![0-9A-Fa-f])')


def load_doc_index(docs_dir):
    """address -> [doc names]: documents whose function-index table lists the address first, then documents that
    merely mention it (suffixed with '*')."""
    table, mention = defaultdict(list), defaultdict(set)
    for p in sorted(glob.glob(os.path.join(docs_dir, '*.md'))):
        d = os.path.basename(p)
        if d == 'REGISTRY.md':
            continue
        with open(p, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = DOC_ROW.match(line)
                if m:
                    a = int(m.group(1), 16)
                    if d not in table[a]:
                        table[a].append(d)
                for t in ADDR_TOKEN.findall(line):
                    try:
                        mention[int(t, 16)].add(d)
                    except ValueError:
                        pass
    out = {}
    for a in set(table) | set(mention):
        out[a] = table.get(a, []) + sorted(d + '*' for d in mention.get(a, set()) if d not in table.get(a, []))
    return out


def load_port_matrix(path):
    out = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                out[int(r['entry'], 16)] = ('stub' if r.get('generated_stub') == 'True' else 'implemented', r.get('source', ''))
    return out


def load_audit(path):
    out = {}
    if path and os.path.exists(path):
        with open(path, encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                a = int(r['addr'], 16)
                # keep the row with the function-level claim (first), but remember the worst verdict
                cur = out.get(a)
                v = r['verdict'].strip().upper()
                if cur is None:
                    out[a] = dict(verdict=v, confidence=r.get('confidence', '').strip().upper(),
                                  checked=int(r.get('facts_checked') or 0), held=int(r.get('facts_confirmed') or 0))
                else:
                    cur['checked'] += int(r.get('facts_checked') or 0)
                    cur['held'] += int(r.get('facts_confirmed') or 0)
                    if CLASS_ORDER and v != 'CONFIRMED' and cur['verdict'] == 'CONFIRMED':
                        cur['verdict'] = v
    return out


def load_overrides(path):
    out = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r.get('address', '').strip():
                    out[int(r['address'], 16)] = r
    return out


# ----------------------------------------------------------------------------------------------- code analysis
class Analyzer:
    def __init__(self, xbe):
        self.x = xbe
        # XBE section flag 0x4 = executable. Library code (D3D, D3DX, XGRPH, XPP, DSOUND ...) lives outside .text.
        self.code = []  # (va, bytes)
        for name, va, vs, ra, rs, fl in xbe.sections:
            if fl & 0x4:
                self.code.append((name, va, xbe.data[ra:ra + rs]))
        self.md = Cs(CS_ARCH_X86, CS_MODE_32)
        self.md.detail = True
        code_names = {c[0] for c in self.code}
        self.data_ranges = [(s[1], s[1] + s[2], s[0]) for s in xbe.sections if s[0] not in code_names]
        self.kernel = {KTHUNK + 4 * i: n for i, n in enumerate(KERNEL_IMPORTS)}

    def code_of(self, va):
        for name, base, data in self.code:
            if base <= va < base + len(data):
                return base, data
        return None

    def in_text(self, va):
        return self.code_of(va) is not None

    def data_section(self, va):
        for lo, hi, n in self.data_ranges:
            if lo <= va < hi:
                return n
        return None

    def disasm_at(self, va):
        c = self.code_of(va)
        if not c:
            return None
        base, data = c
        off = va - base
        for insn in self.md.disasm(data[off:off + 16], va, 1):
            return insn
        return None

    def analyze(self, entry, boundaries):
        """Recursive descent from entry. Returns dict of facts."""
        seen, work, insns = set(), [entry], []
        calls, tails, indirect, globals_, kernel = [], [], [], Counter(), []
        ret_imm, has_ret, frame_ptr = None, False, False
        ecx_read = edx_read = False
        ecx_written = edx_written = False
        max_esp_arg, max_ebp_arg = -1, -1
        depth_at = {entry: 0}
        lo, hi = entry, entry
        while work and len(insns) < MAX_INSNS:
            va = work.pop(0)
            if va in seen or not self.in_text(va):
                continue
            if va != entry and va in boundaries:
                tails.append(va)  # fell into / jumped to another function start
                continue
            if va < entry - 0x40 or va > entry + MAX_BODY:
                continue
            insn = self.disasm_at(va)
            if insn is None:
                break
            seen.add(va)
            insns.append(insn)
            lo, hi = min(lo, va), max(hi, va + insn.size)
            depth = depth_at.get(va, 0)
            m = insn.mnemonic
            ops = insn.operands
            # register reads before writes, explicit operands only (rep/shift implicit ECX use is ignored);
            # discovery order approximates dominance from the entry
            rr, rw = set(), set()
            for op in ops:
                if op.type == X86_OP_REG:
                    base = REG_FAMILY.get(op.reg)
                    if base:
                        if op.access & CS_AC_READ:
                            rr.add(base)
                        if op.access & CS_AC_WRITE:
                            rw.add(base)
                elif op.type == X86_OP_MEM:
                    for rg in (op.mem.base, op.mem.index):
                        base = REG_FAMILY.get(rg)
                        if base:
                            rr.add(base)
            if m in ('xor', 'sub') and len(ops) == 2 and ops[0].type == X86_OP_REG and ops[1].type == X86_OP_REG and ops[0].reg == ops[1].reg:
                rr.discard(REG_FAMILY.get(ops[0].reg))  # xor ecx,ecx is a write, not a read
            if m == 'push' and ops and ops[0].type == X86_OP_REG and REG_FAMILY.get(ops[0].reg):
                # `push ecx` is the compiler's "sub esp,4" idiom unless a call consumes it within two instructions
                nxt1 = self.disasm_at(va + insn.size)
                nxt2 = self.disasm_at(va + insn.size + nxt1.size) if nxt1 else None
                if not any(n and n.mnemonic == 'call' for n in (nxt1, nxt2)):
                    rr.discard(REG_FAMILY.get(ops[0].reg))
            if not ecx_written and X86_REG_ECX in rr:
                ecx_read = True
            if not edx_written and X86_REG_EDX in rr:
                edx_read = True
            if X86_REG_ECX in rw:
                ecx_written = True
            if X86_REG_EDX in rw:
                edx_written = True
            # stack argument references
            for op in ops:
                if op.type == X86_OP_MEM:
                    if op.mem.base == X86_REG_ESP and op.mem.index == 0 and op.mem.disp >= depth + 4:
                        max_esp_arg = max(max_esp_arg, op.mem.disp - depth - 4)
                    if frame_ptr and op.mem.base == X86_REG_EBP and op.mem.index == 0 and op.mem.disp >= 8:
                        max_ebp_arg = max(max_ebp_arg, op.mem.disp - 8)
                    if op.mem.base == 0 and op.mem.index == 0 and op.mem.disp:
                        sec = self.data_section(op.mem.disp)
                        if sec:
                            globals_[op.mem.disp] += 1
                    if op.mem.base == 0 and op.mem.disp in self.kernel and m in ('call', 'jmp'):
                        kernel.append(self.kernel[op.mem.disp])
                elif op.type == X86_OP_IMM and m in ('push', 'mov') and self.data_section(op.imm) and op.imm > 0x10000:
                    globals_[op.imm] += 1
            # frame pointer prologue
            if m == 'mov' and insn.op_str == 'ebp, esp':
                frame_ptr = True
            # stack depth tracking (linear, approximate)
            nd = depth
            if m == 'push':
                nd += 4
            elif m == 'pop':
                nd -= 4
            elif m == 'sub' and ops and ops[0].reg == X86_REG_ESP and ops[1].type == X86_OP_IMM:
                nd += ops[1].imm
            elif m == 'add' and ops and ops[0].reg == X86_REG_ESP and ops[1].type == X86_OP_IMM:
                nd -= ops[1].imm
            elif m == 'pushad':
                nd += 32
            elif m == 'popad':
                nd -= 32
            # control flow
            if m in ('ret', 'retn'):
                has_ret = True
                if ops and ops[0].type == X86_OP_IMM:
                    ret_imm = ops[0].imm if ret_imm is None else ret_imm
                continue
            if m in ('int3', 'hlt'):
                continue
            if m == 'call':
                if ops[0].type == X86_OP_IMM:
                    calls.append(ops[0].imm)
                else:
                    indirect.append((va, 'call', insn.op_str))
                nxt = va + insn.size
                depth_at.setdefault(nxt, nd)
                work.append(nxt)
                continue
            if m == 'jmp':
                if ops[0].type == X86_OP_IMM:
                    t = ops[0].imm
                    if t in boundaries and t != entry or not (entry - 0x40 <= t <= entry + MAX_BODY):
                        tails.append(t)
                    else:
                        depth_at.setdefault(t, nd)
                        work.append(t)
                else:
                    indirect.append((va, 'jmp', insn.op_str))
                    # switch tables: follow dword table entries that land in text near the function
                    for op in ops:
                        if op.type == X86_OP_MEM and op.mem.base == 0 and op.mem.index and op.mem.scale == 4 and op.mem.disp:
                            for i in range(64):
                                b = self.x.read(op.mem.disp + 4 * i, 4)
                                if not b or len(b) < 4:
                                    break
                                t = struct.unpack('<I', b)[0]
                                if entry - 0x40 <= t <= entry + MAX_BODY and self.in_text(t):
                                    depth_at.setdefault(t, nd)
                                    work.append(t)
                                else:
                                    break
                continue
            if m.startswith('j') or m in ('loop', 'loope', 'loopne', 'jecxz'):
                if ops and ops[0].type == X86_OP_IMM:
                    t = ops[0].imm
                    depth_at.setdefault(t, nd)
                    work.append(t)
                nxt = va + insn.size
                depth_at.setdefault(nxt, nd)
                work.append(nxt)
                continue
            nxt = va + insn.size
            depth_at.setdefault(nxt, nd)
            work.append(nxt)
        max_arg = max(max_esp_arg, max_ebp_arg)
        return dict(size=hi - lo, insns=len(insns), calls=calls, tails=tails, indirect=indirect, globals=globals_,
                    kernel=kernel, ret_imm=ret_imm, has_ret=has_ret, max_arg=max_arg, ecx=ecx_read, edx=edx_read,
                    frame_ptr=frame_ptr, truncated=len(insns) >= MAX_INSNS)


    def scan_references(self, targets):
        """Direct E8/E9 transfers and 4-byte pointer literals to any target, across the whole image."""
        calls, jumps, ptrs = defaultdict(list), defaultdict(list), defaultdict(list)
        for name, base, t in self.code:
            n = len(t)
            for i in range(n - 4):
                b = t[i]
                if b == 0xE8 or b == 0xE9:
                    rel = struct.unpack_from('<i', t, i + 1)[0]
                    tgt = (base + i + 5 + rel) & 0xFFFFFFFF
                    if tgt in targets:
                        (calls if b == 0xE8 else jumps)[tgt].append(base + i)
        for s in self.x.sections:
            name, va, vs, ra, rs, fl = s
            data = self.x.data[ra:ra + rs]
            for i in range(0, len(data) - 3):
                v = struct.unpack_from('<I', data, i)[0]
                if v in targets:
                    ptrs[v].append((name, va + i))
        return calls, jumps, ptrs


def finish_convention(facts):
    """Second pass: inherit RET-immediate from a tail-called function, then name the convention."""
    for addr, f in facts.items():
        if f['ret_imm'] is None and not f['has_ret']:
            for t in f['tails']:
                g = facts.get(t)
                if g and g['has_ret']:
                    f['ret_imm'] = g['ret_imm']
                    f['has_ret'] = True
                    f['inherited_ret'] = t
                    break
    for addr, f in facts.items():
        ret_imm, ecx_read, edx_read, has_ret, max_arg = f['ret_imm'], f['ecx'], f['edx'], f['has_ret'], f['max_arg']
        stack_args = ret_imm if ret_imm is not None else (max_arg + 4 if max_arg >= 0 else 0)
        if ret_imm is not None and ret_imm > 0:
            if ecx_read and edx_read:
                conv, cconf = 'fastcall', 'HIGH'
            elif ecx_read:
                conv, cconf = 'thiscall', 'HIGH'
            else:
                conv, cconf = 'stdcall', 'HIGH'
        elif ecx_read and edx_read:
            conv, cconf = ('fastcall' if stack_args == 0 else 'fastcall? (ecx,edx + caller-cleaned stack)'), 'MEDIUM' if stack_args == 0 else 'LOW'
        elif ecx_read:
            conv, cconf = ('thiscall' if stack_args == 0 else 'thiscall? (ecx + caller-cleaned stack)'), 'MEDIUM' if stack_args == 0 else 'LOW'
        elif stack_args:
            conv, cconf = 'cdecl', 'MEDIUM'
        else:
            conv, cconf = 'void (no arguments; cdecl/stdcall indistinguishable)', 'MEDIUM'
        if not has_ret:
            cconf = 'LOW'
        if f.get('inherited_ret'):
            cconf = 'MEDIUM'
        f['stack_args'], f['conv'], f['conv_conf'] = stack_args, conv, cconf
        f['regs'] = ','.join(r for r, on in (('ecx', ecx_read), ('edx', edx_read)) if on)


# ----------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xbe')
    ap.add_argument('--labels', default=os.path.join(AUDIT_DIR, 'verified_labels.tsv'))
    ap.add_argument('--audit', default=os.path.join(REG_DIR, 'audit_verdicts.csv'))
    ap.add_argument('--out', default=REG_DIR)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    x = Xbe(a.xbe)
    labels = load_labels(a.labels)
    api = add_ghidra_and_api_labels(labels, os.path.join(AUDIT_DIR, 'ghidra.tsv'), os.path.join(AUDIT_DIR, 'api.csv'))
    add_proposed_entries(labels, os.path.join(REG_DIR, 'undefined_entries.csv'))
    labels = OrderedDict(sorted(labels.items()))
    plan_of = {}
    for plan_name, (action, names) in PLAN_ROLES.items():
        for n in names:
            plan_of.setdefault(n, []).append(plan_name)
    ghidra_funcs = load_ghidra_functions(os.path.join(AUDIT_DIR, 'functions.tsv'))
    boundaries = set(labels) | ghidra_funcs
    docs = load_doc_index(os.path.join(ROOT, 'docs'))
    port = load_port_matrix(os.path.join(AUDIT_DIR, 'coverage', 'port_matrix.csv'))
    audit = load_audit(a.audit)
    overrides = load_overrides(os.path.join(REG_DIR, 'overrides.csv'))
    an = Analyzer(x)
    print('labels', len(labels), '| ghidra functions', len(ghidra_funcs), '| docs indexed', len(docs), '| audit rows', len(audit),
          '| overrides', len(overrides))

    facts = {}
    for addr in labels:
        if an.in_text(addr):
            facts[addr] = an.analyze(addr, boundaries)
    finish_convention(facts)
    calls_to, jumps_to, ptrs_to = an.scan_references(set(labels))
    print('analyzed', len(facts))

    def nm(addr):
        if addr in labels:
            return '%08X %s' % (addr, labels[addr]['name'])
        if addr in an.kernel:
            return '%08X %s' % (addr, an.kernel[addr])
        return '%08X' % addr

    rows = []
    for addr, lab in labels.items():
        f = facts.get(addr)
        name = lab['name']
        subsystem, cls, phase, why = classify(name)
        if lab.get('source') == 'proposed':
            subsystem, cls, phase, why = 'Undefined code', 'Investigate', 2, 'Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify.'
        ov = overrides.get(addr)
        rule = 'rule'
        if ov:
            if ov.get('classification'):
                cls = ov['classification']
            if ov.get('subsystem'):
                subsystem = ov['subsystem']
            if ov.get('phase'):
                phase = int(ov['phase'])
            if ov.get('reason'):
                why = ov['reason']
            rule = 'override'
        au = audit.get(addr, {})
        verdict = au.get('verdict', 'UNAUDITED')
        # overall confidence: audit verdict x convention confidence
        if verdict == 'CONFIRMED':
            conf = 'HIGH'
        elif verdict in ('PARTIAL',):
            conf = 'MEDIUM'
        elif verdict == 'UNAUDITED':
            conf = 'MEDIUM' if lab['checked'].startswith('decompiler') else 'LOW'
        else:
            conf = 'LOW'
        if cls == 'Investigate':
            conf = 'LOW'
        callers = calls_to.get(addr, [])
        tailers = jumps_to.get(addr, [])
        ptrs = ptrs_to.get(addr, [])
        callee_names = []
        if f:
            for c in OrderedDict.fromkeys(f['calls']):
                callee_names.append(nm(c))
        gl = []
        if f:
            for g, n in f['globals'].most_common(12):
                gl.append('%08X' % g + ('x%d' % n if n > 1 else ''))
        lib_calls = sum(1 for c in (f['calls'] if f else []) if c in labels and re.match(r'^(D3D|XG|Direct3D)', labels[c]['name']))
        rows.append(OrderedDict([
            ('address', '%08X' % addr),
            ('name', name),
            ('source', lab.get('source', 'ledger')),
            ('plan_role', ' '.join(plan_of.get(name, []))),
            ('subsystem', subsystem),
            ('classification', cls),
            ('phase', phase),
            ('confidence', conf),
            ('rule', rule),
            ('audit_verdict', verdict),
            ('audit_facts', '%d/%d' % (au['held'], au['checked']) if au else ''),
            ('docs', ' '.join(docs.get(addr, []))),
            ('port_status', ' '.join(port[addr]) if addr in port else ''),
            ('section', (x.section_of(addr) or ('?',))[0]),
            ('convention', f['conv'] if f else ''),
            ('convention_confidence', f['conv_conf'] if f else ''),
            ('stack_arg_bytes', f['stack_args'] if f else ''),
            ('register_args', f['regs'] if f else ''),
            ('ret_imm', ('%d' % f['ret_imm']) if f and f['ret_imm'] is not None else ''),
            ('size_bytes', f['size'] if f else ''),
            ('instructions', f['insns'] if f else ''),
            ('direct_callers', len(callers)),
            ('tail_jumps_in', len(tailers)),
            ('pointer_refs', len(ptrs)),
            ('caller_sites', ' '.join('%08X' % c for c in sorted(callers)[:40]) + (' ...' if len(callers) > 40 else '')),
            ('pointer_sites', ' '.join('%s:%08X' % (s, v) for s, v in ptrs[:12]) + (' ...' if len(ptrs) > 12 else '')),
            ('callees', '; '.join(callee_names)),
            ('tail_calls', '; '.join(nm(t) for t in OrderedDict.fromkeys(f['tails'])) if f else ''),
            ('indirect_sites', '; '.join('%08X %s %s' % (v, k, o) for v, k, o in f['indirect'][:8]) if f else ''),
            ('kernel_imports', ' '.join(OrderedDict.fromkeys(f['kernel'])) if f else ''),
            ('graphics_lib_calls', lib_calls),
            ('globals', ' '.join(gl)),
            ('analysis_flags', ' '.join(fl for fl, on in [('no-ret', f and not f['has_ret']), ('truncated', f and f['truncated']),
                                                        ('frame-ptr', f and f['frame_ptr'])] if on) if f else 'not-in-text'),
            ('classification_reason', why),
            ('description', lab['comment']),
        ]))

    out_csv = os.path.join(a.out, 'functions.csv')
    with open(out_csv, 'w', newline='', encoding='utf-8') as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('wrote', out_csv, len(rows), 'rows')

    # summaries for REGISTRY.md
    by = defaultdict(Counter)
    for r in rows:
        by[r['subsystem']][r['classification']] += 1
    tot = Counter(r['classification'] for r in rows)
    with open(os.path.join(a.out, 'summary.md'), 'w', encoding='utf-8') as fo:
        fo.write('| Subsystem | ' + ' | '.join(CLASS_ORDER) + ' | Total |\n|---|' + '---:|' * (len(CLASS_ORDER) + 1) + '\n')
        for s, c in sorted(by.items(), key=lambda kv: -sum(kv[1].values())):
            fo.write('| %s | %s | %d |\n' % (s, ' | '.join(str(c.get(k, 0)) for k in CLASS_ORDER), sum(c.values())))
        fo.write('| **Total** | %s | **%d** |\n' % (' | '.join('**%d**' % tot.get(k, 0) for k in CLASS_ORDER), len(rows)))
        fo.write('\nConvention: %s\n' % dict(Counter(r['convention'] for r in rows).most_common()))
        fo.write('\nConvention confidence: %s\n' % dict(Counter(r['convention_confidence'] for r in rows)))
        fo.write('\nAudit verdicts: %s\n' % dict(Counter(r['audit_verdict'] for r in rows)))
        fo.write('\nNo direct caller, tail jump or pointer reference found: %d\n' % sum(
            1 for r in rows if r['direct_callers'] == 0 and r['tail_jumps_in'] == 0 and r['pointer_refs'] == 0))
        fo.write('\nOverall confidence: %s\n' % dict(Counter(r['confidence'] for r in rows)))
        fo.write('\n## Plan roles\n\n| Plan name | Plan action | Registry functions (classification) |\n|---|---|---|\n')
        byname = {r['name']: r for r in rows}
        for plan_name, (action, names) in PLAN_ROLES.items():
            cells = []
            for n in names:
                r = byname.get(n)
                cells.append('%s %s (%s)' % (r['address'], n, r['classification']) if r else '%s (not in registry)' % n)
            fo.write('| %s | %s | %s |\n' % (plan_name, action, '; '.join(cells)))
        fo.write('\n## Investigate\n\n| Address | Name | Why |\n|---|---|---|\n')
        for r in rows:
            if r['classification'] == 'Investigate':
                fo.write('| %s | %s | %s |\n' % (r['address'], r['name'], r['classification_reason']))
        fo.write('\n## No static reference\n\n')
        fo.write(', '.join('%s %s' % (r['address'], r['name']) for r in rows
                           if r['direct_callers'] == 0 and r['tail_jumps_in'] == 0 and r['pointer_refs'] == 0) + '\n')
    print('classification', dict(tot))

    # self-check: convention heuristic against the port's API table (Codex derived those from RET sizes + library symbols)
    agree = disagree = 0
    for addr, r in api.items():
        f = facts.get(addr)
        if not f:
            continue
        mine = f['conv'].split('?')[0].split(' ')[0]
        compatible = mine == r['convention'] or (mine == 'void' and str(r['expected_pop']) == '0')
        if compatible and str(f['stack_args']) == str(r['expected_pop']):
            agree += 1
        else:
            disagree += 1
            print('  convention differs at %08X %s: registry %s/%s vs api.csv %s/%s' % (
                addr, r['name'], f['conv'], f['stack_args'], r['convention'], r['expected_pop']))
    print('api.csv convention check: agree', agree, 'disagree', disagree)


if __name__ == '__main__':
    main()
