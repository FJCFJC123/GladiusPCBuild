"""Verify the direct x86 calls in the renderer and shader maps against a supplied XBE."""
import argparse
import hashlib
import struct

from xbe import Xbe


# Call instruction VA -> expected target VA
CALLS = {
    0x000D4C80: 0x001A5990,
    0x001A5A5F: 0x001FBF10,
    0x001FC28E: 0x001E8B00,
    0x001FC320: 0x001EF3E0,
    0x001FC3AC: 0x001EF3E0,
    0x001EF711: 0x001EF330,
    0x001EF749: 0x001EEF10,
    0x001EF36A: 0x002AD9D0,
    0x001CD349: 0x001E8610,
    0x001CD4BC: 0x001E8560,
    0x001E8675: 0x0021A500,
    0x0021A98F: 0x001EF3E0,
    0x0021A9E4: 0x001EF3E0,
    0x002111FD: 0x001EF330,
    0x0021A907: 0x001EF330,
    0x00211215: 0x002AD9D0,
    0x0021A91B: 0x002AD9D0,
    # Shader records, resident programs, variant selection and splicing.
    0x001EEF54: 0x001EEC90,
    0x001EEEEC: 0x0020E360,
    0x001EEF00: 0x0020F140,
    0x0020AE6A: 0x002A7800,
    0x0020AE7E: 0x002A7800,
    0x0020AE92: 0x002A7800,
    0x0020D985: 0x002A7800,
    0x0020D990: 0x002A6D20,
    0x0020D9E0: 0x002A7800,
    0x0020E3DA: 0x0020D960,
    0x0020E3ED: 0x0020D960,
    0x0020E40A: 0x0020D960,
    0x0020E609: 0x002F0E17,
    0x0020E617: 0x002A7800,
    0x0020E62C: 0x002A6D20,
    0x0020E640: 0x0020D960,
    # D3D shader creation, packet generation and optional XG optimizer.
    0x002A705E: 0x002A6F20,
    0x002A70CE: 0x002A6D80,
    0x002A7118: 0x002A6CB0,
    0x002A7133: 0x002A6F20,
    0x002A77BC: 0x002A6C00,
    0x002A7857: 0x002A6CB0,
    0x002A7C1D: 0x002A6AB0,
    0x002F0ED6: 0x002EA4B5,
    0x002F0EFF: 0x002EBA46,
    0x002F0F0B: 0x002F0086,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xbe")
    image = Xbe(parser.parse_args().xbe)
    print("SHA-256", hashlib.sha256(image.data).hexdigest())
    failures = 0
    for site, expected in CALLS.items():
        code = image.read(site, 5)
        if not code or len(code) != 5 or code[0] != 0xE8:
            actual = "no direct call"
        else:
            target = (site + 5 + struct.unpack_from("<i", code, 1)[0]) & 0xFFFFFFFF
            if target == expected:
                continue
            actual = f"{target:08X}"
        print(f"{site:08X} expected {expected:08X}, got {actual}")
        failures += 1
    print(f"{len(CALLS) - failures}/{len(CALLS)} renderer calls matched")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
