# Texture binding, storage and coordinate transforms

Retail build 5558, static evidence. Addresses, offsets, masks and method numbers are hexadecimal. Counts and slot numbers are decimal. See [pixel state](PIXEL_STATE.md) for stage mode resolution and [the runtime test register](RUNTIME_TESTS.md) for open observations.

## Three views of a texture

An engine pointer, a D3D resource and the current NV2A words can disagree. Keep all three in a capture.

| Site | State or action |
| --- | --- |
| 001EF07A | The engine takes the pointer at object +10 and adds 74. It compares the result with context +83C + 4 × stage. Equality or either operand being zero skips the switch. |
| 001EF0BB | A changed nonzero pair updates the engine cache and calls SwitchTexture with header, Data and Format. |
| 001EF0C5 | Alternate path compares the cache with context +CE4. A change reaches 001EF0F8. The role of this alternate resource needs observation. |
| 002A8770 | SwitchTexture advances the cursor by 12 bytes on success. It writes ECX, EDX and the stack argument. On exhaustion it calls MakeSpace then retries. No Size, resource reference or descriptor update appears here. |
| 002AA4C0 | SetTexture manages the object at device +F78 + 4 × stage. The old resource receives device +2C at +8, loses 80000 from Common and reaches DestroyResource if the result masked by 78FFFF is zero. A new resource gains 80000. |

The four switch headers at 00342FB0 and the computed full-bind header both target method 1B00 + 40 × stage with Data (+4) and Format (+0C). For a nonzero Size (+10), the full path adds 1B10 (byte pitch shifted left 16) and 1B1C (width in the high half and height in the low half). All of these methods have the same stage stride.

A null bind writes zero to 1B0C, sets the stage descriptor to 80000000 and dirties 4800. A non-null bind compares Format & 20F4 with the previous descriptor at device +0C + 4 × stage **before** normalization. On mismatch, it clears bit 2000 if present and sets 40000000 for format codes 2A through 31. It stores the result and dirties 4000. Within that branch, an old null resource replays enabled control from device +770 + 4 × stage and dirties 0800. This supplies the sign, cube mask 04, dimension nibble and special format flag tested at 002B5EC6. A repeated code with bit 2000 can trigger this comparison even if its normalized descriptor stays unchanged.

The PC SetTexture in src/d3d_render.cpp keeps the object plus Data, Format and Size. SwitchTexture in src/d3d_program.cpp updates the stage words and sets Size to zero. Check the preceding bind and the effective resource at the draw before inferring a compatibility problem (TX01–TX02).

## Layout and subresources

The code at 002B32C0 and 002B3540 distinguishes layouts by Size. Format bits 8–15 index bytes at 002BA4F0. Mask 3C gives bits per texel. At mip zero, Get2DSurfaceDesc (002B3410) also maps flag 80 to usage 1 and otherwise flag 40 to usage 2.

* **Explicit Size.** Width and height are one plus the low and next 12-bit fields. Row pitch is 64 × (high byte + 1). Depth is one. The level-size path uses height times pitch for the slice and ignores the level argument here.
* **Zero Size.** Format holds the level count at bits 16–19 and three four-bit dimension exponents starting at bits 20, 24 and 28. Subtract the level from each exponent with a floor of zero, then raise two to those powers for the reported dimensions. Storage for 0C, 0E and 0F has a four-texel minimum on each of U and V. Slice bytes equal storage width times storage height times bit density divided by eight. Row pitch is twice storage width for 0C and four times storage width for 0E and 0F. Other formats use width times bit density divided by eight.
* **Small levels.** A 1 × 1 logical 0C mip takes eight bytes, while 0E and 0F take 16. The separate base pitch routine at 002A8F40 uses the original width directly. The base slice routine at 002A8FB0 applies the compressed minimum through 002B3030. Verify which entry the caller uses (TX03).
* **Addressing.** 002B3540 starts at Data OR 80000000. In the exponent path a nonzero face adds face index times the entire 2D mip chain rounded up to 128 bytes. Preceding levels then contribute slice bytes times their shrinking depth. The returned Format retains its low 20 bits and substitutes the selected exponents. Get3DSurfaceDesc at 002B34D0 reports depth times slice bytes.
* **Locks.** 002B37C0 and 002B3860 skip blocking for mask 20. Mask 40 ORs F0000000 into the address. A rectangle or box adds top times pitch and the integer byte offset of left times bit density. A box also adds front times slice bytes. These paths alone do not establish permitted subrectangles, swizzle order or actual lock flags (TX04).

## Sampler packet assembly

Each low dirty bit consumed at 002B60E0 selects one stage with 80-byte hex state stride. At 002B6269 it emits five words per selected stage. The two-word payload at 1B08 contains address and control. The one-word payload at 1B14 contains filtering. Both advance by 40 per stage.

| Field | Inputs and checks |
| --- | --- |
| Address | Slots 0–2 at shifts 0, 8 and 16, ORed with WRAP at 002C5558 indexed by the low half of slot 28 |
| Control | Slot 7 shifted by 26, slots 9 and 11, mask 3FFC0 and bound bit 40000000. The cache at device +770 always includes the enabled bit. |
| Filter | Slots 3–5 supply magnification, minification and mip mode. The lookup at 002BB00C uses 3 × adjusted min + mip. Indices 3–8 yield 1, 3, 5, 2, 4, 6 shifted by 16. |
| Special filters | When either filter exceeds 2 and both are below 4, slot 8 zero selects point for both. Otherwise both become linear and control gains (slot 8 minus one) shifted by 4. Higher modes use min 2, mag 4 and extra flags. |
| Bias and sign | 002B6201 truncates the float result of (slot 6 + device bias at +964) × 256 + 0.5 toward zero. Clamp to −4096 through 4095 and mask with 1FFF. Slot 12 at least 25 forces C0000000 in place of slot 10. |

TX05 covers the difference between cached and emitted control, signed bias and filter adjustment.

## Coordinate generation and matrices

002A5B00 stores slot 28 at 002C5240 + 80 × stage. A zero high half selects supplied coordinates. Generated coordinates write FF000000 to 1964 + 4 × stage and select the stage itself. The mode sent three times at 03C0 + 10 × stage is 8511 for 10000, 8512 for 30000, 2400 for 20000 and 2401 above 30000. Device +94C tracks stages using 8511 or 8512. The setter dirties 047F and can also dirty 0200. The PC direct setter is a stub in src/d3d_stubs.cpp. Other paths may still supply equivalent coordinates (TX06).

SetTransform at 002A8450 copies 16 words to device +C50 + 40 × index. Indices 2–5 start at +CD0 and select dirty mask 0400. The consumer at 002B64B0 exits if the byte at [device +790] +4 intersects 12 or if (device field +1918 AND FFFFFFEF) equals one. Otherwise it visits all four stages. Slot 21 zero writes disable at 0420 + 4 × stage. An enabled stage writes one there followed by 16 matrix words at 06C0 + 40 × stage.

Generated input selects width 3. Otherwise the selected coordinate byte from [device +790] +10 gives the width, with zero falling back to 2. The dispatch key packs input width at shift 8, the low byte of slot 21 at shift 4 and projected bit 8 of slot 21 at bit zero. The following eight cases agree with separate helper bodies on all 128 output lanes.

| Key | Inline path | Standalone helper | Four output groups |
| --- | --- | --- | --- |
| 220 | 002B65B7 | 002B5680 | A B zero identity |
| 230 | 002B65F2 | 002B56D0 | A B C identity |
| 231 | 002B6630 | 002B5730 | A B zero C |
| 241 | 002B6680 | 002B5780 | A B C D |
| 320 | 002B66D8 | 002B57E0 | A B zero identity |
| 330 | 002B67AF after shared loads | 002B5830 | A B C identity |
| 331 | 002B6789 after shared stores | 002B5890 | A B zero C |
| 341 | 002B6758 fallthrough | 002B58F0 | A B C D |

A through D denote source columns 0 through 3 in memory order. Width 2 emits rows 0, 1, literal zero, 2 for each column. Width 3 emits all four rows. The zero group is four zeros and identity here means (0,0,0,1). For example, 231 moves the third column to the fourth group.

The byte table for 220 through 241 begins at 002B6844. Only four entries select the four verified pointers at 002B6830. Other bytes in that span are 4 and the following pointer-sized word is zero. Do not extrapolate the table beyond the verified cases. Above 320 the code compares against 330 and 331. Falling through does not prove an arbitrary input is valid. TX07 tracks actual keys, early exits and matrix payloads.

## Reproduce

Run `python -B tools/audit_texture_state.py ..\Protius\default.xbe` from the repository root. The SHA-256 gated audit writes texture_calls.csv and texture_matrices.csv under build/graphics-audit. It checks 24 selected direct calls, four switch headers and transform masks, selected densities, bias constants and filter entries. It follows the inline matrix instructions with symbolic lanes and compares each route against a separately decoded helper. The key construction, resource arithmetic and sampler behavior above come from manual instruction review. No standalone helper use or game execution frequency is implied.
