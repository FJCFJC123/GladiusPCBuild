"""Verify the direct x86 calls in docs/XBE_RENDERER_MAP.md against a supplied XBE."""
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
