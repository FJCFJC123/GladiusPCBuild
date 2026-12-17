"""Audit the remaining Xbox atlas paths and queued UI wrapper reads in build 5558."""
import argparse
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path
from struct import iter_unpack, unpack_from

from capstone import Cs, CS_ARCH_X86, CS_MODE_32

from audit_appearance import hexkey, texture_key
from audit_atlases import arena_routes, compare, remaining_sites, routes, scan
from audit_protius import check, verify
from audit_xbe_graphics import ROOT, SHA, csvfile
from becdiff import Bec, path_hash
from fx_archive import pack_members
from xbe import Xbe


CALLS = {
    # Startup, parser and extension replacement.
    0x6DCE8: 0x179C30, 0x6DD04: 0x179C30, 0x6DD15: 0x179C30,
    0x6DA8A: 0x1E5D00, 0x6DAA8: 0x61540, 0x6DB39: 0x11DBA0, 0x6DB55: 0x1E5AD0,
    0x61630: 0x613B0, 0x6177E: 0x13E10, 0x61CC4: 0x1ACCC0, 0x61CE9: 0x13E10,
    0x626DD: 0x613B0, 0x613EE: 0x274545, 0x61426: 0x1EA30, 0x6145D: 0x18A3D0,
    0x614DF: 0x17A440, 0x18A43C: 0x189C40, 0x18A452: 0x1EA30, 0x18A467: 0x1EA30,
    # Match the parser list and four panel consumers.
    0x6168C: 0x612B0, 0x62915: 0x274545, 0xE6A0E: 0x62900, 0xEFC77: 0x62900, 0x10CDB2: 0x62900,
    0x108CC8: 0x117760, 0x13CF04: 0x117760, 0x14EDB6: 0x117760, 0x14EDE2: 0x117760,
    0x14EE0A: 0x117760, 0x14F1F6: 0x117760, 0x14F222: 0x117760, 0x14F24A: 0x117760,
    # Town and school paths.
    0xC9F53: 0xC9AE0, 0x9D103: 0xC8860, 0x9D124: 0x273AEB, 0x9D12E: 0x1AE8E0,
    0x9D144: 0x273AEB, 0x9D183: 0x17A440, 0xB1523: 0xC8860, 0xB1547: 0x273AEB,
    0xB1554: 0x1AE8E0, 0xB1572: 0x273AEB, 0xB15BD: 0x17A440,
    0x14D646: 0x273AEB, 0x14D650: 0x1AE8E0, 0x14D666: 0x273AEB, 0x14D67B: 0x273AEB,
    0x14D6C1: 0x17A440, 0x14D285: 0x17A710, 0x14DC17: 0x117760, 0x14DDA1: 0x117760,
    0x14D80B: 0x14D320, 0x14D842: 0x14D320, 0x14D857: 0x14D320, 0x1509F2: 0x14D320,
    # Town paths are also probed before supplying basenames to the talk box.
    0x13AF69: 0x1BBFD0, 0x13AF87: 0x1AE8E0, 0x13AFC4: 0x1BBFD0, 0x13AFF1: 0xC0290,
    0x13B91E: 0x1BBFD0, 0x13B93C: 0x1AE8E0, 0x13B97C: 0x1BBFD0, 0x13B990: 0xC0290,
    0x140120: 0x1BBFD0, 0x140141: 0x1AE8E0, 0x14017D: 0x1BBFD0, 0x140194: 0xC0290,
    0x1401C0: 0xC0290, 0x15C054: 0x1BBFD0, 0x15C071: 0x1AE8E0, 0x15C0CB: 0x1BBFD0,
    0x15C0FE: 0xC0290,
    # Script handlers, talk boxes and common images.
    0x1C6920: 0x1C6510, 0x2939B: 0x18B0B0, 0x294FB: 0x18B0B0,
    0x2943D: 0xC0290, 0x29632: 0xC0290, 0xC02BD: 0x17A710, 0xC0322: 0x18A3D0,
    0xC03AF: 0x1AE8E0, 0xC03F6: 0x17A440, 0xC043A: 0x62900,
    0x11DBF9: 0xC0D70, 0x11E2DC: 0xC13D0, 0x6E538: 0x11DD80,
    0xC0E94: 0x189840, 0xC0EA2: 0x189810, 0xC0EB2: 0x189BE0, 0xC0EC5: 0x189810,
    0xC0F6F: 0x17A440, 0xC10E1: 0x17A440, 0xC1259: 0x17A440,
    0xC09A8: 0x1177E0, 0xC0A1A: 0x1177E0, 0xC0A90: 0x1177E0,
    0xC0ADD: 0x1177E0, 0xC0B04: 0x1177E0, 0xC13EC: 0x17A710, 0xC1429: 0x17A710,
    0xC1460: 0x17A710, 0xC14AB: 0x17A710,
    # HUD and swing ranges.
    0x7FD9B: 0x65570, 0x7FE8B: 0x8EC90, 0x8ECA6: 0x83A60, 0x8ECB0: 0x92090,
    0x8F8C7: 0x924D0, 0x8F8CF: 0x83CD0, 0x8F8E5: 0x17A710,
    0x164A1C: 0x168370, 0x16561C: 0x168370, 0x1660CC: 0x168370, 0x16754C: 0x168370,
    0x166B0E: 0x168370, 0x166B35: 0x168370, 0x166B57: 0x168370, 0x166B5F: 0x168830,
    0x168893: 0x12650, 0x1268F: 0x12560, 0x125AD: 0x12460, 0x124C7: 0x17A440,
    # Replay, release and reuse.
    0x1C15A8: 0x1BD470, 0x1BE664: 0x178DF0, 0x1BE6BB: 0x178DF0, 0x1BE944: 0x178DF0,
    0x1BE696: 0x1C2700, 0x1BE8C8: 0x1C24E0, 0x1BE97D: 0x1C2A40,
    0x178E0C: 0x1EC1C0, 0x15A6C6: 0x17A710, 0x17A72F: 0x17A620,
}
OPS = {
    0x6DA85: "push 0x343b48", 0x6DA9E: "push 0x343b1c", 0x61576: "push 0x37cb78",
    0x615D4: "dec eax", 0x615DE: "jmp dword ptr [eax*4 + 0x6285c]",
    0x61687: "mov ecx, 0x3a88b0", 0x61733: "mov dword ptr [esi + 8], eax",
    0x62901: "mov esi, dword ptr [0x3a88b0]", 0x62910: "mov eax, dword ptr [esi + 8]",
    0x62921: "mov esi, dword ptr [esi]", 0x6292D: "mov eax, esi",
    0xE6A16: "mov dword ptr [edi + 0x20], eax", 0xEFC82: "mov dword ptr [ecx + 0x20], eax",
    0x10CDBA: "mov dword ptr [ecx + 0x20], eax", 0x108CB2: "mov edx, dword ptr [ecx + 0x20]",
    0x108CB6: "mov eax, dword ptr [edx + 0x2c]", 0x13CEE6: "mov edx, dword ptr [eax + 0x20]",
    0x13CEE9: "mov eax, dword ptr [edx + 0x2c]", 0x14EDC4: "mov ecx, dword ptr [eax + 0x20]",
    0x14EDC8: "mov edx, dword ptr [ecx + 0x2c]", 0x14EDCB: "push 0x42680000",
    0x14EDD0: "push 0x42540000", 0x14F204: "mov ecx, dword ptr [eax + 0x20]",
    0x14F208: "mov edx, dword ptr [ecx + 0x2c]", 0x14F20B: "push 0x42680000",
    0x14F210: "push 0x42540000",
    0x61772: "mov ecx, dword ptr [esi + 8]", 0x61779: "mov ecx, 0x3a894c",
    0x61CE4: "mov ecx, 0x3a894c", 0x613E8: "push 0x33fe60", 0x613F8: "je 0x61529",
    0x613FF: "push 0x342430", 0x6140F: "push 0x3a894c",
    0x614FB: "mov dword ptr [ebp + 0x2c], eax", 0xC9BB4: "mov dword ptr [esi + 0x1c], eax",
    0x9D108: "mov eax, dword ptr [eax + 0x1c]", 0x9D11E: "push 0x346cd0",
    0x9D18C: "mov dword ptr [esi + 0x10], eax", 0xB1528: "mov eax, dword ptr [eax + 0x1c]",
    0xB1541: "push 0x347a3c", 0xB156C: "push 0x347a14", 0xB15C9: "mov dword ptr [ecx + 0x20], eax",
    0x14D5F2: "mov edi, dword ptr [edi + 0xc]", 0x14D61C: "mov eax, dword ptr [eax + 8]",
    0x14D638: "mov edx, dword ptr [ecx + 0x10]", 0x14D640: "push 0x347a3c",
    0x14D660: "push 0x347a14", 0x14D670: "push edi", 0x14D675: "push 0x352150",
    0x14D6CA: "mov dword ptr [ebp + 0x18], eax", 0x14D2B1: "mov dword ptr [esi + 0x18], 0",
    0x14DBFC: "mov edx, dword ptr [esi + 0x18]", 0x14DD86: "mov ecx, dword ptr [esi + 0x18]",
    0x13AF63: "push 0x346cd0", 0x13AFA1: "je 0x13afd3", 0x13AFBE: "push 0x351034",
    0x13AFD3: "push 0x351020", 0x13B918: "push 0x346cd0", 0x13B959: "je 0x13b9a4",
    0x13B976: "push 0x351034", 0x13B9A4: "push 0x351020", 0x14011A: "push 0x346cd0",
    0x14015A: "je 0x14019f", 0x140177: "push 0x351034", 0x14019F: "push 0x351020",
    0x15C04E: "push 0x347a3c", 0x15C0A8: "je 0x15c0dd", 0x15C0C5: "push 0x352864",
    0x15C0DD: "push 0x352850",
    0x2D197: "mov dword ptr [eax + 8], 0x33e9b0", 0x2D19E: "mov dword ptr [eax + 0xc], 0x29370",
    0x2D1D7: "mov dword ptr [eax + 8], 0x33e998", 0x2D1DE: "mov dword ptr [eax + 0xc], 0x294d0",
    0x1C6533: "movsx eax, byte ptr [eax*4 + 0x380088]", 0x1C6930: "call dword ptr [eax*4 + 0x380090]",
    0x1F5905: "mov eax, dword ptr [esi + 0x1ec]", 0x1F5927: "mov ebp, dword ptr [esi + 0x1f0]",
    0x1F702E: "mov eax, dword ptr [esi + 0x1ec]", 0xC02F1: "push 0x342430",
    0xC0414: "mov dword ptr [edi + 0x3c], eax", 0xC0AE2: "mov eax, dword ptr [esi + 0x3c]",
    0xC0E40: "push 0x34a1b4", 0xC0E4C: "push 0x34a1b0", 0xC0E58: "push 0x34a1ac",
    0xC0E64: "push 0x34a1a8", 0xC0E75: "push 0x34a1a0", 0xC0EB7: "push 0x342428",
    0xC0F00: "push 0x34a194", 0xC1072: "push 0x34a188", 0xC11E4: "push 0x34a17c",
    0xC0F8E: "mov dword ptr [ebp*4 + 0x41002c], eax", 0xC1100: "mov dword ptr [ebp*4 + 0x41003c], eax",
    0xC1278: "mov dword ptr [ebp*4 + 0x41004c], eax", 0xC13AC: "cmp ebp, 4",
    0x11DBC9: "mov byte ptr [0x418814], 1", 0x11DC35: "mov ecx, dword ptr [0x4184b4]",
    0x11DC40: "mov eax, dword ptr [0x4184b8]", 0x11DC4A: "mov dword ptr [0x4184d4], eax",
    0x11DC4F: "mov dword ptr [0x4184d8], ecx", 0x8F8D4: "mov ecx, dword ptr [0x3d387c]",
    0x1683E1: "mov dword ptr [esi + 0x18], eax", 0x124DC: "mov dword ptr [esi + 0x1c], eax",
    0x1C1557: "je 0x1c15d0", 0x1C15C5: "call dword ptr [edx + 4]",
    0x1C15C8: "mov esi, dword ptr [esi + 4]", 0x1C15EE: "mov dword ptr [0x4bc2b0], 0",
    0x1C15F8: "mov dword ptr [0x4bc2b4], 0", 0x1BD4E6: "mov dword ptr [0x41e640], 0",
    0x178DF8: "cmp eax, esi", 0x178DFA: "je 0x178ee8", 0x178E00: "mov ecx, dword ptr [esi + 0x10]",
    0x178EB9: "mov dword ptr [0x41e640], esi", 0x1BE6C3: "mov ecx, dword ptr [eax + 0x10]",
    0x1C271E: "mov eax, dword ptr [edx + 0x10]", 0x1C2A5E: "mov eax, dword ptr [edx + 0x10]",
    0x17A71C: "mov dword ptr [0x41e648], 0", 0x17A734: "mov dword ptr [esi + 0x10], 0",
    0x15A6E6: "mov dword ptr [0x41e768], esi", 0x15A6F1: "mov dword ptr [0x41890c], edi",
}


def word(data, offset):
    return unpack_from("<I", data, offset)[0]


def string(image, address):
    return image.read(address, 96).split(b"\0", 1)[0].decode("ascii")


def instructions(image, start, end):
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)
    return {a: (m, s) for a, _, m, s in decoder.disasm_lite(image.read(start, end-start), start)}


def queues(image):
    result = []
    for kind, start, end, arg, store, offset, vtable, replay, load, bind, record in (
        ("image", 0x1BF730, 0x1BF7D0, 0x1BF756, 0x1BF774, 0x1C, 0x356BDC, 0x1BE650,
         0x1BE65D, 0x1BE664, 0x1C271E),
        ("uv", 0x1BF7D0, 0x1BF8A0, 0x1BF7FA, 0x1BF85A, 0x2C, 0x356BE4, 0x1BE6A0,
         0x1BE6B0, 0x1BE6BB, 0x1BE6C3),
        ("quad", 0x1BF960, 0x1BFA30, 0x1BF98A, 0x1BF9EA, 0x2C, 0x356BF4, 0x1BE930,
         0x1BE93D, 0x1BE944, 0x1C2A5E),
    ):
        ins = instructions(image, start, end)
        check(ins[arg] == ("mov", f"ecx, dword ptr [esp + {offset-8:#x}]"), kind)
        check(ins[store] == ("mov", f"dword ptr [eax + {offset:#x}], ecx"), kind)
        check(("mov", f"dword ptr [eax], {vtable:#x}") in ins.values(), kind)
        check(not any(m == "call" for m, _ in ins.values()) and ("ret", "") in ins.values(), kind)
        check(word(image.read(vtable, 8), 4) == replay, kind)
        check(instructions(image, replay, bind)[load] == ("mov", f"ecx, dword ptr [esi + {offset:#x}]"), kind)
        result.append((kind, *map(hexkey, (start, store, offset, vtable, replay, load, bind, record))))
    return result


# Instruction boundaries start at verified Ghidra function entries. Limit each
# window to the part of the routine containing the reviewed literal requests.
WINDOWS = {
    0x30550: 0x30770, 0x3AA70: 0x3B070, 0x5C980: 0x5CB20, 0x65570: 0x658B0,
    0x73F60: 0x74060, 0x83A60: 0x83CD0, 0x8EC90: 0x8F8C0, 0x92090: 0x924D0,
    0x9D000: 0x9D1C0, 0x100E30: 0x101A00, 0x103530: 0x1049A0, 0x11DBA0: 0x11DD80,
    0x134FB0: 0x1352A0, 0x1648A0: 0x164A80, 0x1654A0: 0x165680, 0x165F50: 0x166130,
    0x166A40: 0x166CE0, 0x1673D0: 0x167600, 0x1680D0: 0x168220, 0x1685A0: 0x1686E0,
}


def result_store(code, positions, index):
    """Follow the non-null allocation path, skipping the xor eax,eax failure case."""
    for _ in range(12):
        address, (op, arg) = code[index]
        if op == "mov" and re.fullmatch(r"dword ptr \[.*\], eax", arg):
            return hexkey(address), arg.removeprefix("dword ptr [").removesuffix("], eax")
        if op == "jmp":
            index = positions[int(arg, 16)]
            continue
        check(op in ("inc", "test", "cmp", "push", "pop", "mov", "add")
              and not arg.startswith("eax"), f"unexpected result flow {address:X}")
        index += 1
    raise ValueError("unresolved wrapper destination")


def literal_routes(image, remaining, add):
    # Search for $t itself. Binary padding immediately before it can be printable.
    sections = {n: (v, image.data[o:o+l]) for n, v, _, o, l, _ in image.sections}
    base, raw = sections[".rdata"]
    text, machine = sections[".text"]
    wanted = {row[5]: row for row in remaining}
    old = {int(site, 16) for row in remaining for site in row[-1].split("|") if site}
    literals, candidates = {}, set()
    for match in re.finditer(rb"\$t\\[\x20-\x7e]+\0", raw, re.I):
        path = "data/texture/" + match[0][3:-1].decode("ascii").lower().replace("\\", "/")
        if path in wanted:
            literals[base + match.start()] = path
    for m in re.finditer(b"\x68(?=....)", machine, re.S):
        if word(machine, m.start()+1) in literals:
            candidates.add(text + m.start())

    result, sites = [], set()
    for owner, end in WINDOWS.items():
        code = list(instructions(image, owner, end).items())
        positions = {address: i for i, (address, _) in enumerate(code)}
        for i, (site, (op, arg)) in enumerate(code):
            if site not in candidates:
                continue
            check(op == "push" and int(arg, 16) in literals, "literal instruction")
            path = literals[int(arg, 16)]
            sites.add(site)
            j = i + 1
            if site == 0x9D13E:
                check(code[j][1] == ("push", "edx"), "sprintf buffer")
                j += 1
            while code[j][1][0] in ("mov", "lea"):
                j += 1
            call, (mnemonic, target) = code[j]
            check(mnemonic == "call" and j-i <= 4, f"literal consumer {site:X}")
            flags = store = dest = ""
            if target in ("0x17a440", "0x11d710"):
                route = "wrapper"
                flags = "2"
                if target == "0x17a440":
                    prev, flags = code[i-1][1]
                    check(prev == "push" and flags in ("2", "0x400"), "wrapper flags")
                store, dest = result_store(code, positions, j+1)
            elif target in ("0x13d80", "0x13e10"):
                route = "swing_string"
                check(any(v == ("call", "0x168370") for _, v in code[j+1:]), "range builder")
            else:
                check((call, target) == (0x9D144, "0x273aeb"), "owner fallback")
                route = "fallback"
            add(path, route, hexkey(site))
            result.append((path, hexkey(owner), hexkey(site), int(site in old), route,
                           hexkey(call), hexkey(int(target, 16)), flags, store, dest))
    check(old <= sites == candidates and len(old) == 103 and len(sites) == 112, "push coverage")
    check(len({row[0] for row in result}) == 87, "literal paths")
    check(Counter(row[4] for row in result) == {"wrapper": 94, "swing_string": 17, "fallback": 1},
          "literal routes")
    check({row[-1] for row in result if row[0].endswith("/hud2_meterdef.tga")}
          == {"0x3d3878", "0x3d3850"}, "meter wrappers")
    # Match primary common slots, excluding two copies that do not own separate requests.
    common = {int(row[-1], 16) for row in result if row[1] == "0011DBA0"}
    expected = set(range(0x4184B4, 0x418518, 4)) - {0x4184D4, 0x4184D8}
    close = instructions(image, 0x11DD80, 0x11E2F0)
    check(common == expected and list(close.values()).count(("call", "0x17a710")) == 23,
          "common primary slots")
    check(all(("mov", f"ecx, dword ptr [{slot:#x}]") in close.values() for slot in common),
          "common release sources")
    check(not any(hex(a) in arg for a in (0x4184D4, 0x4184D8, 0x418814) for _, arg in close.values()),
          "common alias and guard references")
    return result


def class_path(value):
    return "data/texture/classes/large/" + value.lower().rsplit(".", 1)[0] + ".tga"


def class_routes(image, archive, add):
    for addr, expected in ((0x343B48, "$d/buildpaks/gamestartup.pak"), (0x343B1C, "$d/config/classdefs.tok"),
                           (0x342430, "$t/classes/large/"), (0x342428, ".tga"), (0x33FE60, "none"),
                           (0x3548DC, "."), (0x352150, "$t/classes/large/%s.tga")):
        check(string(image, addr).lower().replace("\\", "/") == expected, "class input")
    for code, label, arm in ((12, "CREATECLASS:", 0x6162F), (21, "CLASSICON:", 0x626C3),
                             (22, "HEADICON:", 0x61CB2)):
        key, number = unpack_from("<II", image.read(0x37CB78+8*(code-12), 8))
        check(string(image, key) == label and number == code, label)
        check(word(image.read(0x6285C+4*(code-1), 4), 0) == arm, "token dispatch")
    data = archive.get(path_hash("data/config/classdefs.tok"))
    pack = archive.get(path_hash("data/buildpaks/gamestartup.pak"))
    check(pack_members(pack)["classdefs.tok"] == data, "packed classdefs mismatch")
    inputs = re.findall(r'^[ \t]*(NUMCLASSDEFS|CREATECLASS|HEADICON|CLASSICON):[ \t]*"?([\w.-]+)',
                        data.decode("latin1"), re.M)
    check(inputs[0] == ("NUMCLASSDEFS", "128"), "class count")
    classes = []
    for tag, value in inputs[1:]:
        if tag == "CREATECLASS":
            classes.append({})
        check(tag not in classes[-1], "duplicate class field")
        classes[-1][tag] = value
    rows = []
    for entry in classes:
        name = entry["CREATECLASS"]
        head = entry.get("HEADICON", name)
        path = "" if head.lower() == "none" else class_path(head)
        slot = add(path, "class", name) if path else ""
        rows.append((name, entry.get("CLASSICON", ""), entry.get("HEADICON", ""), path, slot))
    check(len(rows) == len({r[0] for r in rows}) == 128, "class definitions")
    check(sum(bool(r[2]) for r in rows) == 35 and len({r[4] for r in rows if r[4]}) == 98,
          "portrait overrides")
    check([r[0] for r in rows if not r[3]] == ["Boss", "Orin"], "disabled portraits")
    return rows


def dynamic_routes(image, archive, arenas, add):
    rows = []
    for address, token in ((0x351034, "leagueowner_%s.tga"), (0x351020, "leagueowner_default"),
                           (0x352864, "shopkeeper_%s"), (0x352850, "shopkeeper_default")):
        check(string(image, address) == token, "town talk box argument")
    for role, fmt, default in (("leagueowner", 0x346CD0, 0x346CA4), ("shopkeeper", 0x347A3C, 0x347A14)):
        pattern = string(image, fmt).replace("\\", "/").lower()
        check(pattern == "$t/classes/large/" + role + "_%s.tga"
              and string(image, default).replace("\\", "/").lower() == pattern % "default", role)
        for town in [r[1] for r in arenas] + ["default"]:
            path = "data/texture/" + (pattern % town.lower())[3:]
            key = path_hash(path)
            slot = add(path, "town" if town != "default" else "fallback", role) if key in archive.ents else ""
            rows.append((role, town, path, hexkey(key), int(key in archive.ents), slot))
    check(Counter(r[0] for r in rows if r[4] and r[1] != "default") ==
          {"leagueowner": 20, "shopkeeper": 23}, "named town portraits")
    check([r[4] for r in rows if r[1] == "default"] == [1, 0], "fallback presence")
    check(string(image, 0x34A1A0) == "$t\\gui\\" and string(image, 0x33BAA8) == "\\", "frame prefix")
    for i, region in enumerate(("exp", "imp", "nor", "ste")):
        check(string(image, 0x34A1B4-i*4) == region, "frame order")
        for j, addr in enumerate((0x34A194, 0x34A188, 0x34A17C)):
            stem = string(image, addr)
            path = f"data/texture/gui/{region}/{stem}{region[0]}.tga"
            add(path, "frame", hexkey(0x41002C+16*j+4*i))
    return rows


def script_chunk(data, entry, tag, extra=0):
    """Read a directory entry and its corresponding payload, excluding the count if present."""
    offset = word(data, entry+4)
    check(data[entry:entry+4] == data[offset:offset+4] == tag, f"script directory {tag!r}")
    length = word(data, offset+4)
    start = offset + 8 + extra
    check(length <= len(data)-start, "script chunk span")
    payload = data[start:start+length]
    if extra:
        check(payload.count(b"\0") == word(data, offset+8), "string count")
    return payload


def cstring(data, offset):
    check(0 <= offset < len(data), "script string offset")
    return data[offset:data.index(b"\0", offset)].decode("latin1")


def decode_code(data, sizes):
    result = []
    pc = 0
    while pc < len(data):
        op = data[pc]
        size = sizes[op]
        check(size in (1, 5, 9, 13, 17) and pc+size <= len(data), f"bad opcode {op} at {pc:X}")
        result.append((pc, op, unpack_from(f"<{size//4}I", data, pc+1)))
        pc += size
    return result


def script_routes(image, archive, index, add):
    sizes = {}
    labels = {9: "CALL", 17: "DISCARD", 44: "PUSHSTRING", 46: "PUSHSYMBOL",
              53: "CALLFUNC", 59: "ADD", 72: "ASSIGN"}
    for op in range(256):
        header, ptr, fn = unpack_from("<III", image.read(0x380088+op*12, 12))
        sizes[op] = header & 255
        if op in labels:
            check(string(image, ptr) == "Op_" + labels[op], "VM opcode table")
        if op in (44, 53):
            check(fn == {44: 0x1F7020, 53: 0x1F5900}[op], "VM handler")
    targets = {string(image, 0x33E9B0).lower(): "00029370", string(image, 0x33E998).lower(): "000294D0"}
    check(set(targets) == {"createtalkbox", "createsubtitletalkbox"}, "talk box callback names")
    rows = []
    total = selected = count = 0
    for key in archive.ents:
        data = archive.get(key)
        if data[:4] != b"SGOD":
            continue
        total += 1
        if b"talkbox" not in data.lower():
            continue
        selected += 1
        strings = script_chunk(data, 8, b"RTSN", 4)
        names = script_chunk(data, 16, b"RTSS", 4)
        symbols = [cstring(names, pos) for pos, in iter_unpack("<I8x", script_chunk(data, 24, b"BMYS"))]
        code = decode_code(script_chunk(data, 40, b"EDOC"), sizes)
        count += len(code)
        uses = defaultdict(list)
        for j, (_, op, args) in enumerate(code):
            if op == 46:
                uses[args[0]].append(j)
        for j, (pc, op, args) in enumerate(code):
            if op != 53:
                continue
            name = symbols[args[0]].lower()
            if name not in targets:
                continue
            check(j >= 4 and args[1] == 4, "talk box argument count")
            prev, source, operands = code[j-1]
            provenance = labels[source]
            symbol = assignment = path = slot = present = ""
            literal = None
            if source == 44:
                literal = operands[0]
            elif source == 46:
                # Conservative syntactic candidate. No branch, alias or execution order inference.
                symbol = hexkey(operands[0])
                references = uses[operands[0]]
                writes = [m for m in references if [v[1] for v in code[m+1:m+3]] == [44, 72]]
                if len(writes) == 1 and all(m in writes or
                        (m+1 < len(code) and code[m+1][1] == 53 and
                         symbols[code[m+1][2][0]].lower() == name) for m in references):
                    assign, _, expr = code[writes[0]+1]
                    assignment = hexkey(assign)
                    literal = expr[0]
                    provenance = "single_assignment"
            if literal is not None:
                value = cstring(strings, literal)
                check("/" not in value and "\\" not in value and value, "portrait basename")
                path = class_path(value)
                present = int(path_hash(path) in archive.ents)
                if path in index:
                    slot = add(path, provenance, f"{key:08X}/{pc:08X}")
            rows.append((hexkey(key), hexkey(pc), name, targets[name], hexkey(args[2]), hexkey(prev),
                         provenance, symbol, assignment, path, present, slot))
    check((total, selected, count) == (1945, 273, 97867), "script coverage")
    check(Counter(r[6] for r in rows) == {"PUSHSTRING": 1332, "single_assignment": 61,
                                         "PUSHSYMBOL": 108, "CALL": 36, "ADD": 23, "CALLFUNC": 1},
          "talk box producers")
    check(len({r[11] for r in rows if r[11]}) == 75, "script slots")
    misses = Counter(r[9].split("/")[-1] for r in rows if r[9] and not r[11])
    check(misses == {"f_amazon.tga": 5, "fromash.tga": 2, "boke.tga": 1, "m_secutor.tga": 1}
          and all(r[10] == 0 for r in rows if r[9] and not r[11]), "unmatched literal paths")
    # Pin example offsets to BEC paths rather than assuming a script from its contents.
    for script, pc, portrait in (
        ("pedbeachwalker", 0x6E1, "citizenImpFB"), ("pedofferingplate", 0x58D, "Guardibliis"),
        ("pedofferingplate", 0xE01, "Queenibliis"), ("scene53s_x", 0x477, "mutuus_silhouette"),
        ("qsthellgate_battleend", 0x114, "undeadCaster"), ("pedsteppesshop", 0x6D6, "shopkeeper_world"),
        ("pednordaghshop", 0x6EE, "shopkeeper_world"), ("pedimperiashop", 0x6C6, "shopkeeper_world"),
        ("pedexpanseshop", 0x682, "shopkeeper_world"),
    ):
        key = hexkey(path_hash(f"data/script/bin/{script}.scb"))
        check(any(r[0] == key and r[1] == hexkey(pc) and r[9] == class_path(portrait) for r in rows),
              f"script example {script} {pc:X}")
    print("SGOD files, selected, decoded instructions", total, selected, count)
    return rows


def audit(image, archive):
    files, atlases, packs = scan(archive)
    _, aliases, uses = compare(archive, files, atlases, packs)
    ui = routes(image, files, uses)
    arenas = arena_routes(image, archive, files, uses)
    remaining = remaining_sites(image, aliases, ui, arenas)
    index = {r[5]: r for r in remaining}
    check(len(index) == len(remaining) == 245 and len(aliases) == 533, "input partition")
    evidence = defaultdict(lambda: defaultdict(set))

    def add(path, kind, source):
        bundle, slot, page, _, value = index[path][:5]
        record, = files[path_hash(path)]
        key = texture_key(path.encode("ascii"))[0]
        check(record.key == key and hexkey(key) == value and (int(bundle, 16), slot, page) in uses[key],
              f"standalone and atlas disagree for {path}")
        evidence[path][kind].add(source)
        return slot

    literals = literal_routes(image, remaining, add)
    classes = class_routes(image, archive, add)
    towns = dynamic_routes(image, archive, arenas, add)
    scripts = script_routes(image, archive, index, add)
    summary = []
    for path, row in index.items():
        hits = evidence[path]
        priority = ("class", "town", "fallback", "wrapper", "swing_string", "frame", "PUSHSTRING",
                    "single_assignment")
        primary = next((kind for kind in priority if kind in hits), "")
        check(primary, f"no route for {path}")
        summary.append((*row[:6], primary, "|".join(sorted(hits)),
                        sum(len(s) for s in hits.values()), "|".join(sorted(hits[primary]))))
    counts = Counter(r[6] for r in summary)
    check(counts == {"class": 98, "town": 43, "fallback": 1, "wrapper": 84, "swing_string": 1,
                     "frame": 12, "PUSHSTRING": 3, "single_assignment": 3}, "distinct routes")
    print("Primary evidence per remaining slot", counts)
    return {
        "coverage": ("ptx slot page name hash path primary evidence_types evidence_count primary_sources", summary),
        "literals": ("path function push prior_match route call target flags store destination", literals),
        "classes": ("class classicon headicon path slot", classes),
        "towns": ("role town path key in_bec slot", towns),
        "scripts": ("script_key code_offset method callback receiver argument_offset producer symbol "
                    "assigned_literal_offset path in_bec slot", scripts),
        "queue": ("type enqueue store field vtable replay load bind record_read", queues(image)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe", type=Path)
    parser.add_argument("--bec", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "build/graphics-audit/atlas_callers")
    args = parser.parse_args()
    check(hashlib.sha256(args.xbe.read_bytes()).hexdigest() == SHA, "expected Xbox build 5558")
    image = Xbe(args.xbe)
    verify("Xbox", image.read, CALLS, OPS)
    archive = Bec(args.bec)
    try:
        tables = audit(image, archive)
    finally:
        archive.f.close()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (header, rows) in tables.items():
        check(all(len(r) == len(header.split()) for r in rows), name)
        csvfile(args.out, name, header, rows)
        print(name, len(rows))


if __name__ == "__main__":
    main()
