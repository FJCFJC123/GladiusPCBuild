# PTTP texture loading and upload

Static results for build 5558 default.xbe and the local Xbox gladius.bec. Addresses, masks and offsets are hexadecimal. Counts and dimensions are decimal. The archive contains precompressed texture chains. The two engine copy loops move those bytes directly. Neither loop decompresses the blocks to pixels or calls an XG swizzler.

## Bundle to record

See [actor appearance](APPEARANCE.md) for a comparison of texture cache keys with inline payload hashes, including 108 names shared by differing data.

[Atlas ownership](TEXTURE_ATLASES.md) compares all 533 aliases with standalone textures and separates the 13 edge cases into ten right-edge overruns and three unsigned Y origins of FFFFh.

00179420 resets 0041E644 and walks chunks. For version 3, PFHD count is at chunk +C and entries begin at +10 with stride 20. The first pass adds the NMPT payload base to entry +14 when bundle +14 bit 400 is clear. Version 2 uses variable lengths and inline names. Only version 3 was found in the standalone PTTP survey.

The second pass hashes names via 001878D0 and uses the low five bits to select a bucket at 0041E658. A matching hash can reuse a record and increment +8. On a miss, the engine takes a 160-byte record from 0041E774, calls 001EC600 at 001797A8 with flags 100, sets bit 80 at record +1C and inserts through 00179220. Keep the lookup result in captures. Duplicate names can bypass construction.

| PFHD entry | Record or action at 001EC600 |
|---|---|
| +1 format byte | 41/42/43 select record +1E values 1/2/3 and D3D formats 0C/0E/0F (DXT1/3/5). 42 and 43 also set flag 40. Other values invalidate all five header words. |
| +2 mip byte | Zero becomes one at +1F. |
| +4/+6 | Atlas X and Y, see below. |
| +8/+A | Logical width/height at +18/+1A. Standalone storage dimensions at +9C/+9E round up independently to powers of two. |
| +C | Stored byte count. The upload loop computes its own length. |
| +10 | Entry-relative offset for inline payloads. Zero takes the alias branch on a miss. FFFFFFFF entries have [shared providers](SHARED_TEXTURES.md) and rely on the earlier cache lookup. |
| +14 | Relocated name passed to 001EC470, which checks length and copies to +20. |

001D9EB0 detects an atlas by checking for more than one entry and a zero second data offset (v3 PFHD +40). It sets bundle +14 bit 80. In this mode a newly constructed record with nonzero offset becomes the owner at 0041E644 via 001797D3. A zero-offset record inherits allocation dimensions and copies the owner's five header words to +74. Its Y becomes owner allocation height − input Y − logical height. Flag 200 at +1C suppresses storage release at 001EC120. The inferred owner in the CSV assumes misses in file order. A cache hit can change the observed sequence.

## Creation and copy

The existing Ghidra names at 00215510 and 00215280 mention YUY2. Both also serve compressed textures. 00215330 initializes the table at 00565E40. Formats 0C/0E/0F get C0000001/C0000002/C0000002. For the observed dimensions the engine adds width × height × (entry & 3FFFFFFF) / 2 per level, halves each dimension and clamps each to at least four for the next level. This preserves a full block at the smallest mips.

00215510 calls XGSetTextureHeader at 00215563 and registers storage as described in [resource lifetime](RESOURCE_LIFETIME.md). 002E8A0D delegates to 002E8980, which sets Common 40001, Data and zero time. 002E87E1 computes Format, Size and byte extent. Its compressed test 002E8771 accepts 0C/0E/0F. Usage mask 10000h clears Format bit 3 (mask 08h) at 002E89B3. 002E87AF uses BSF for the dimension exponent on nonzero powers of two. There is no defined zero-input result. 002E87B9 sets the minimum storage exponent to two for compressed levels. Both XG metadata at 00308EB0 and D3D metadata at 002BA4F0 report 4/8/8 bits per pixel under mask 3C. Compressed headers use Size zero. Linear headers encode dimensions and pitch in 64-byte units.

- **Bundle path** at 001EC600 copies when storage is absent or record +1C bit 100 is set. It locks level zero at 001EC7BA then uses Data OR 80000000 as destination. 001EC7CA and 001EC7D1 copy words and remaining bytes from entry plus offset. Success and alias paths set +8C bit 8.
- **Buffer path** at 001EC880 and pending path at 001EC960 call 001EC250. For PTTP this uses the wildcard at 00355060 through 001DB890. The v3 finder rebases name values below 10000 decimal. The upload uses the returned lock pointer, copies at 001EC3F8/001EC3FF and accumulates timing at 004E111C. Format 40 additionally scans high-byte alpha via 001EBF90. No such entry appeared in this survey. Raw-entry dimensions remain unresolved.
- **D3DX conversion** has distinct call sites. Surface and volume loads from memory call XGSwizzleRect/Box at 002CB709/002CB908. Loads from another surface or volume call XGUnswizzleRect/Box at 002CBFB7/002CC0F9. No direct relative transfer from .text to those four helpers was found. Indirect use and other asset paths remain open.

## Archive results and PC comparison

Archive SHA-256 `808142dcc2c65cf5e30b57f804a05e6f5c58044b8fc675a00952979eb613a500`. The scan walks hash-indexed BEC entries beginning with PTTP, including files without known paths. It found 3,775 v3 bundles with 145 empty PFHD tables, 3,619 ordinary nonempty tables and 11 atlas candidates.

| Record class | Count | Check |
|---|---:|---|
| Inline 41 | 2,789 | DXT1, 8 bytes per block |
| Inline 43 | 3,185 | DXT5, 16 bytes per block |
| FFFFFFFF | 2,573 | 2,313 format 41 and 260 format 43 |
| Atlas aliases | 533 | 520 fit and 13 extend by one pixel on at least one axis |
| Entirely zero | 2 | Kept separate from aliases |
| Total | 9,082 | Counts describe records, including repeated names |

All 5,974 inline payloads fit PTDT and agree with computed chain size rounded to 32 bytes. 790 require dimension rounding. Every FFFFFFFF record has a byte-exact name match in CommonTextures.ptx. 2,545 also match format word, mip word, dimensions and stored size. The remaining 28 and the 13 edge cases need targeted captures. [Shared textures](SHARED_TEXTURES.md) covers the startup request at 001BDE09 and the version gate at 00179647. Preserve the dependency and verify residency at runtime. Never read an inline payload at FFFFFFFF.

tools/ptx.py writes inline DXT1/5 chains. For upgraded assets, preserve logical dimensions separately from allocation dimensions, retain atlas coordinates and check repeated names before replacing a single entry. src/d3d_render.cpp upload maps 0C/0E/0F to BC1/2/3 and stops after both dimensions reach four or less. Applying that loop to the inline headers predicts 4,384 shorter chains and 8,768 omitted levels. This is a static comparison. Actual sampling and visible effects require [TU01–TU06](RUNTIME_TESTS.md).

Run `python -B tools/audit_texture_upload.py ../Protius/default.xbe --bec ../Protius/gladius.bec`. Omit --bec for instruction checks only. The XBE hash is pinned. The archive is selectable. Local build/graphics-audit/pttp_entries.csv contains offsets, candidate owner indices, dimensions, predicted level counts, byte sizes and issues. No image data is exported.
