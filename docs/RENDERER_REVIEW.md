# Secondary review of the renderer labels

The review starts at `06241f1` and uses the same build 5558 image as the [graphics audit](GRAPHICS_AUDIT.md). The most useful corrections affect where the UI places a marker, which object owns the visibility fields, how the swap program is installed, and which movie conversion code can actually run. Two proposed changes would have discarded useful evidence. Keep the two gated UV quads and the library name `D3D_RestoreVertexShaders`.

## What was checked

The independent CSV reported 681 confirmed rows, 13 partial, one inaccurate and one misnamed. Its 2,656 of 2,672 fact count is the other reviewer's tally. This pass independently checked addresses, code boundaries and callers across the whole list, then reviewed semantics for every flagged row and selected confirmed rows. It did not repeat every individual fact judgment.

- The 696 unique rows consist of **692 function entries and four packet headers**. All 692 entry names matched the pre-edit Ghidra export. Subtracting the four headers leaves 677 confirmed functions and 15 flagged functions in the original verdicts.
- All 692 disassemblies and incoming reference lists were inspected mechanically. 691 decompilations returned. For 002B64B0 the decompiler timed out, so the review used the 184 instructions and the [texture state audit](TEXTURE_STATE.md). Capstone decoded all 58,215 listed instruction starts, with no overlapping decodes within the exported bodies. A successful decode alone cannot establish a correct function boundary or meaning.
- The snapshot had 3,436 incoming call or jump sites and 27 data references. A separate E8/E9 search across ten code sections found **331 additional transfer candidates to 126 entries**. Of these, 276 had linear or reviewed instruction boundaries and 55 required a second pass. Following branches in 27 small blocks placed all 55, including 37 transfers to 002B9B20 in the combiner helpers. These are static sites, not 331 distinct functions or observed calls. The search excludes indirect calls and short jumps.
- Four repeated names are supported by direct jumps at 001B2780 to 001B2650, 001BFFF0 to 001BF8A0, 001C0010 to 001BF960 and 00244FE0 to 0022B640. Preserve the linked entries. Suggestions about prototypes, object layouts and indirect callers still require stronger evidence.

### Packet rows

All four addresses are stores inside 002AF290, D3DDevice_SetPixelShader. A8, AC, B4 and DC were table offsets in [pixel state](PIXEL_STATE.md). They were counted as names when the earlier list was assembled. No new function starts are warranted.

| Instruction | Offset | Method | Payload words |
| --- | --- | --- | --- |
| 002AF3CF | A8 | 17F8 | 1 |
| 002AF3DF | AC | 1E20 | 2 |
| 002AF401 | B4 | 1E40 | 9 |
| 002AF41E | DC | 1E74 | 2 |

## Decisions on the 15 flags

Addresses and field offsets are hexadecimal. Each row identifies the evidence behind the revised comment or the decision to retain a name.

| Entry | Finding | Evidence |
| --- | --- | --- |
| 000700B0 | Retain the gated quads and expand the caller list. | Ghidra listed four calls in 00070D70. Direct decoding also found four each in 00179EA0, 001BE6A0, 001CD5F0 and 001CD960. The last two depend on 003805C0. The 20 call addresses are checked in the replay tool. |
| 00199E40 | The lighting hit is compared with +14. Its writer remains unknown. | 00199E5E compares the field. The packed result goes to +08 at 00199F00. |
| 001B2A80 | Packet linkage belongs to the caller. | The initializer returns to the caller after 001B4D1E. Stores at 001B4D2D and 001B4D30 link +04 and +00. |
| 001B8F60 | Emitter initialization clears the packet list. Spawn routines create packets. | 001B8FAE writes +58 and 001B8FB5 and 001B8FB8 clear +64 and +60. |
| 001C1610 | The white square marks the projected origin. The line extends to the tip. | 001C16B4 loads the origin into ESI. 001C1704 and 001C1732 pass it to the line and projection calls. 001C173B can skip the square. 001C174B pushes white and 001C1783 queues it. |
| 001E5D00 | PAK1 comes from the asset survey. The reader uses count and directory offsets without validating that signature. | 001E5D9A publishes the base and 001E5DB6 clears entry +0C. See [effects](EFFECTS.md). |
| 001E6E90 | The same model receives +38 and the clear at +34. | 001E6EA6 and 001E6EAC both load the model through instance +18 before the two stores. |
| 001EE100 | The helper repacks its input. The caller constructs world times view. | 001EF438 multiplies, 001EF43D and 001EF43E supply the same +140 buffer, and 001EF508 uploads 48 words. Source strings at 0035C2A8, 0035C260 and 0035C7EC connect the first two rows to texture coordinates and the third to fog. See [lighting](LIGHTING.md). |
| 0020CE00 | Point geometry can be reused. The spot path emits geometry every time it enters this branch. | The spot call is at 0020CE63. The low-bit reuse test at 0020CE91 and 0020CE94 governs the point call at 0020CEA4. |
| 002363B0 | The intervening operation services the additional-info stream. | 002363E9 calls 00215F30. It gates on +AC and +B8 before calling 00215B60 and 00215BF0. |
| 00256110 | Build 5558 selects 00255740. No CPU capability check was established. | 0025C890 returns one, bypassing 00255C10 here and in the adjacent wrapper at 00256160. The second predicate at 0025C8A0 also returns one. This says nothing about other callers of 00255C10. |
| 002A7A80 | Keep the library name and explain both uses. | The local 5849 comparison matched the 45 fixed bytes of a 57-byte RestoreVertexShaders candidate and the caller relocation at 002AC937. 002A7A9B and 002A7AA2 emit method 1E9C with address zero, then 002A7AAE calls 002A6CB0. The build differs, so rely on the actual callers for behavior. |
| 002AC870 | Swap setup loads the copy program. Restore happens later. | Setup passes eight words at 002BAA68 to 002AC937. The call at 002ACA92 takes eight words from device +1098. |
| 002E87AF | The result is the least significant set-bit index for nonzero input. | BSF at 002E87B3 is followed by POP and RET. There is no defined zero result for zero input. |
| 002E8980 | Usage mask 10000h clears Format bit 3. | 002E89B3 applies FFFFFFF7h, clearing mask 08h. |

## Additional checks

The confirmed row for 0020EF90 reported only four of five facts supported. The disputed cache claim is visible across functions. 0020F103 calls the template builder and 0020F10C stores its result at record +04. 0020F144 reads that field, 0020F147 compares it, and equality skips the jump at 0020F153 to 002AEE50. Keep the cache interpretation with that scope.

Two more comments now identify the two range sources for 002A5E70 and the passthrough call at 002B62DA before fog checks in 002B62D0. The movie message at 001D5FA0 still has direct and queued cases. For 001A5990 the 13 listed call sites missed 000D0901 and 0010C120. Both form an object-relative +8C pointer. 00209D9F is an additional call to 001EE3C0. Capture caller context under CV07 before inferring actual usage.

The working XBE annotations now cover 706 labelled addresses, including 14 additions in the [cross-section review](RENDERER_COVERAGE.md). This pass revised 18 existing comments. The 975 renderer bookmarks also include instruction sites, so they must not be added to the function count.

## Replay

From the repository root, with Python and Capstone, run the fixed call, operand, branch, table and string checks using the original executable.

```powershell
python -B tools/graphics_review.py path/to/default.xbe
```

The optional reconciliation requires the frozen pre-edit export and independent review. Use the original 692-entry snapshot, since later exports have different membership.

```powershell
python -B tools/graphics_review.py path/to/default.xbe --snapshot path/to/review_06241f1.tsv --external path/to/renderer_re_audit.csv
```

The TSV fields are `address` (hex), `name`, `offsets` (space-separated hex instruction offsets relative to entry) and `incoming` (space-separated site and Ghidra type, e.g. `001EF43F:UNCONDITIONAL_CALL`). The independent CSV supplies `addr`, `doc_name`, `verdict`, `facts_checked` and `facts_confirmed`. The optional run writes `review_rows.csv`, `review_xrefs.csv` and `review_overlaps.csv` in `build/graphics-audit/coverage`. The source files and Ghidra project stay local.
