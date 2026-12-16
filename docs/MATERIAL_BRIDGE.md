# Material construction and shader inputs

For an upgraded asset, preserve the original submesh, material program, texture names **in stage order**, coordinate source, selection mask and physical stream strides. In the surveyed Xbox archive, a second texture can use UV1, reuse UV0 or use coordinates generated from a normal. Two texture indices alone cannot distinguish these cases.

This pass compares [build 5558](GRAPHICS_AUDIT.md), the earlier [Protius PC build](PROTIUS_MESH.md) and the converter outputs. Addresses, asset keys, offsets with a plus sign, masks, opcodes and packed words are hexadecimal. Counts, sizes, indices and selector values are decimal. All predictions below assume that the relevant path runs. No game or shader was executed.

## Which material path is present?

At 001DC3C7 and 001DC495, Xbox `Pax_LoadFromMem` recognizes SHDR and SHD2. Their payload pointers go to PAX +18 and +1C respectively. Both store the count at +7A. Two Xbox array builders have matching input strides and corresponding constructors in Protius.

| Record | Protius call chain from gfx_MeshData | Xbox array loop and constructor | Source stride |
| --- | --- | --- | ---: |
| SHDR, pax_Material | 0060388B to 005F9FF0, then 005FA072 to 005F9BA0 | 001DC0B0, call at 001DC0FE to 001DBE70 | 164 |
| SHD2, pax_Shader | 006038C3 to 005FA0E0, then 005FA15F to 005F9590 | 001DC140, call at 001DC192 to 001DBA90 | 32 |

Both Xbox loops allocate 76 bytes per object and write the ordinal at +32. The second loop starts after the return at 001DC13B. A scan for direct E8 and E9 transfers in .text found no incoming transfer to either loop entry. A search for their four-byte addresses in .text, .rdata and .data also found none. Indirect or computed entry remains a runtime question.

**Zero of the 1,832 VERS files containing a parsed XRND included either SHDR or SHD2.** This result is limited to those files. Their observed Xbox route uses PAX +4C, the [XRND material lists](MATERIALS.md) and shader command 09. The old constructors help interpret converter output. The presence of a parser branch alone gives no evidence that a particular model invokes it.

## From the model request to its last reference

001E4B60 starts the load through 001E4AA0. The model stores the PAX handle at +1C, the PTX handle at +08 and the texture table at +18. State +A4 starts at 5 for a deferred request or 6 for immediate polling. The PTXCallback check can affect the name used for the texture request.

001E47C0 checks PAX readiness, calls 00179BB0 with the texture list and polls PTX completion via 001DB1B0. Texture records can be populated on the immediate path at 00179C0D or later at 001E489E. The call to prepare geometry follows at 001E48C7. PAX and PTX have separate name-hash caches and reference fields. At zero each file leaves its cache and enters a queue. Capture final destruction separately. On teardown, 001E4A25 releases XRND vertex storage when the PAX reference count is one, PAX +4C is present and the prepared flag is set.

## SHDR fields and live material state

| Serialized field | Xbox 001DBE70 | Protius 005F9BA0 |
| --- | --- | --- |
| +80, converter tint mask | Copy to +40 | Copy to +08 |
| +84, flags | Translate into byte +31 | Translate into word +1A |
| +8C, +8D, texture indices | Copy wrappers to +28 and +2C | Copy wrappers to +40 and +44 |
| +94, +95, blend choices | Table 00380C94 to +34 and +38 | Table 009482A0 to +0C and +10 |
| +9C, +9D, coordinate choices | Copy to +3C and +3D | Copy to +14 and +15 |
| Derived mode | Byte +30 | Dword +1C |

The loop stops at FF or after two slots. A source wrapper and its +10 record must both be present. The effective count follows the last accepted slot index plus one. A missing first wrapper can therefore leave a gap. The blend tables for indices zero through four are `04 07 03 04 0E` on Xbox and `2100 0104 1E01 2100 2101` on PC. Out-of-range blend choices yield zero.

For fewer than two effective slots the mode equals the count. For two, raw blend bytes `00 04` with coordinates `04 00` select mode 2. Blend `00 03` with coordinates `00 01` selects mode 4. Other pairs select mode 3. The 32-byte SHD2 path dispatches on a type instead. Xbox types 1 and 2 call 001D9FA0, matching the flag logic of Protius `Material::AutoSetupSorting` at 005F94D0 with input flags at +0C.

The order of operations matters. Input mask 04 sets live mask 01. When textured, it also sets 28 and clears 10. Input 01 adds 02. Input 02 adds 04 and clears 38 last. For a textured record, inputs 01, 05 and 07 therefore give 02, 2B and 07 respectively.

On Protius, 0062A640 can substitute an override material before 00629A90 tests its cached material and pass. Live mask 02 affects culling, 04 selects the alpha-test branch with comparison 0204 and reference 0.5, and 10 and 08 govern the final depth read and write choices. Check blend overrides as well. In particular, setting input 04 alone does not select the PC alpha-test branch. These are PC state transitions. Xbox XRND needs its own draw-state trace.

## Xbox key to vertex inputs

The resolver at 00219832 passes zero for the optional extra attribute mask. On a cache miss 0020E810 extracts the position selector from the low nibble, then two three-bit color selectors at bits 4 and 7 and four five-bit texture selectors at 10, 15, 20 and 25. All 18 surveyed keys have color 0 equal to 2 or 3, color 1 equal to zero and texture selectors of the form `1, T1, 0, 0`. All have bit 30 set. The table counts distinct program offsets within each XRND separately from their submesh references.

| Pixel index | T1 | Second coordinate output | Programs | Assignments | Programs without local opcode 01 |
| ---: | ---: | --- | ---: | ---: | ---: |
| 3 | 0 | None generated here | 6,899 | 78,965 | 164 |
| 7 | 1 | UV1 from attribute 5 | 20 | 2,063 | 0 |
| 7 | 2 | UV0 again from attribute 4 | 1 | 1 | 0 |
| 8 | 14 | Normal dotted with two worldview rows | 1,458 | 2,251 | 5 |

These pairings describe this archive. Test new keys independently. The 169 programs without local texture commands represent 170 assignments. Keep their preceding state available in traces.

- 0020DE3F requests attribute 4 plus the output index. 0020DE5E always requests attribute 4. 0020E2BD requests attribute 1 and emits two dot products. For skinned positions it first sets the transformed normal's w component to one. Although selector 14 falls outside the six-value test at 0020B210, its emitter uses a normal. Both observed color selectors already request a normal and enable the +123 path.
- 0020B6C0 places attributes in index order within each stream and ignores repeat declarations. Position takes 12 bytes, packed normal 4, optional color 4 for color selector 3, then each distinct UV input takes 8. UV0 therefore begins at byte 16 or 20. The [skinning selectors](SKINNING.md) add one to three weight bytes to the input span and two bytes per reference in stream one. The stored weight area is four bytes and the linked stride is six even when fewer lanes are read.
- The 18 keys produce 19 observed key and stride combinations. Key `40000430` uses the first 28 bytes with strides of 28 on 49,685 assignments and 36 on 18,438. For the latter, the final two floats were both zero for all 628,063 vertex references counted once per distinct index within each submesh. For `40008430` those floats supply UV1. All 45,141 such pairs were nonzero as pairs, and 44,427 differed from UV0. Use the [stored stride](GEOMETRY_BUFFERS.md) for stepping.
- `BA71411A` ordinal 2756 uses `40008430`, program byte offset 1936 decimal. The arena conversion emits VFLG 15h with only one UV set. Its mesh 52 uses two names, grass5 and imperia_multi. The arena writer regroups draws, so a range-level match still needs verification.

The [follow-up audit](TINTS.md) traces the 170 assignments without local texture commands to earlier material writes and compares the resulting texture predictions for all 46 retained character meshes in that group.

## From converted slots to the PC draw

On the PC pax_Texture route, 00603682 calls 005FA310. Immediate completion at 005FA39E and deferred completion at 006037CD both reach 005FA7F0. The loop multiplies the TXTR index by 152 at 005FA925, looks up the name via 005F9280 and stores the wrapper at that same array index at 005FABE4. The PTX lookup can fail or return a different matched name. The comparisons below use serialized names and assume valid wrappers when predicting modes.

The mesh loop calls `Material::GetNumPasses` at 0060D3C2. Only mode 2 gives two passes. Its first pass binds the **second** SHDR slot on unit 0 at 00629DC2. Its second pass binds the first slot on unit 1 at 00629E72 with generated S and T coordinates, then the second slot on unit 0 at 00629FE3. This explains why comparing source and converted texture lists in order can be misleading.

The in-memory run covered 439 SKEL assets and four other samples. Only the character writer was paired by original submesh ordinal. Its 2,852 emitted meshes predict 2,509 mode-1 and 343 mode-2 materials. Of the mode-1 records, 360 have flags 07 and the remainder have 01. Every mode-2 record has flags 01. The simple and arena writers add 104 mode-1 meshes and one mode-3 mesh.

| Character results | Meshes | Interpretation |
| --- | ---: | --- |
| Same normalized names in order | 2,467 | Includes 20 selector-14 pairs and the single selector-2 pair. Verify the units after pass selection. |
| Same names in reverse order | 306 | All have selector 14 and a skygold texture. The PC mode-2 slot order puts the base texture back on unit 0. |
| Different names or multiplicity | 33 | 18 variant fallbacks, 12 one-to-two expansions and 3 NO_TEXTURE cases across 16 assets. |
| No local Xbox texture command | 46 | The PC output names a texture. The effective Xbox binding depends on prior state. |

Names use the [existing normalized comparison](MATERIALS.md), including removal of variant suffixes. The three NO_TEXTURE cases are comparisons to a placeholder. Joining the 33 different rows to `protius_sets.csv` on asset key and original ordinal shows that **all 33 passed the prior visibility comparison**. The visual impact remains unverified.

### Diagnostic comparisons

1. **99281907, ordinal 0.** The sole key `40010432` uses one skin influence, a 32-byte first stream and a six-byte linked stream. Xbox supplies UV0 to both texture outputs for m_plain_cloth and m_d_design2. The converted record keeps indices 0 and 1, yet selects mode 2. Its first pass uses m_d_design2 and its second pass generates coordinates for m_plain_cloth. Preserving both names is insufficient to preserve the coordinate source.
2. **FF624B79, ordinal 0, and CB412FED, ordinal 14.** Compare the common skygold reversal with a pair that stays in order. In the latter group the second source names are skyblue_r.rm on ten meshes, skinshine_r.rm on nine and appleshine_r.rm on one. The character writer recognizes skygold by substring. A name ending in `_R.rm.tga` has a stem ending in `.rm`, so a simple stem test for `_r` misses those other names. Check both PC passes before judging the result.
3. **8208A4AE.** The XRND list contains armor and skin names with `_var01`. The corresponding TXTR entries use `_var04` and a different order. The converter tries exact names and stems, then falls back to a valid numeric index. XRND index 3 means skin, while TXTR index 3 means eye. XRND index 1 means armor, while TXTR index 1 means skygold. The Xbox comparison removes the variant span when finding candidates.

For the last asset the audit repeats conversion with only the two decoded lookup names changed from `_var01` to `_var04` in memory. No files or converter code are patched on disk. Among 20 output meshes, 13 slot lists change from `3` to `2`, two from `1` to `4`, and three from `1 1` to `1 4`. Ordinals 0 and 19 stay unchanged. The trial yields 17 ordered and three reversed matches with the same mode, flag and coordinate fields. This isolates the fallback for this one asset. Do not globally replace variant names.

## Ghidra index

The 27 Xbox names below are descriptive analysis labels. Each was read back with its function comment in `default.xbe`. The local verified-label ledger now contains 736 entries. Existing Protius debug names were retained.

| Xbox address | Function | Evidence |
| --- | --- | --- |
| 001E4B60 | `Renderer_InitModelData` | Clear the AC-byte model object and call 001E4AA0 to begin PAX and texture preparation. See allocation path ending at 001E6C12. |
| 001E4AA0 | `Renderer_BeginModelLoad` | Acquire PAX at model +1C, check PTXCallback and set +A4 to 5 for deferred work or 6 before polling at 001E4B2B. |
| 001E48E0 | `Renderer_ReleaseModelData` | Release material and texture tables, PTX +08 and PAX +1C. At 001E4A25 release XRND storage only on the prepared last-reference path. |
| 001DD220 | `Pax_AcquireFile` | Look up the name hash in 32 buckets at 004CAFF8. Increment the +8A word on hit. On miss initialize an A4-byte file and cache it unless +14 has bit 20h. |
| 001DCB30 | `Pax_InitFile` | Store the path at +0C and acquire data at +08. Synchronous success calls Pax_LoadFromMem at 001DCCDB. Deferred load passes callback 001DA060. |
| 001DD330 | `Pax_ReleaseFile` | Decrement the +8A word. At zero remove the cache entry, set +14 bit 10h and queue the file via 004CB0F8 and 004CB0FC. |
| 001DB320 | `Pax_RegisterListCommand` | Register the paxlist console command with callback 001DB150 and description List loaded PAX files. |
| 00179BB0 | `Renderer_RequestModelPtx` | Build the ptx path and acquire the file via 001DCF60. Synchronous requests call Renderer_LoadPttpTextureRecords at 00179C0D. |
| 001DCF60 | `Ptx_AcquireFile` | Look up the name hash in 32 buckets at 004CAEF0. Increment +0C on hit. On miss initialize a 38h-byte file and check +14 bit 20h before caching. |
| 001DB230 | `Ptx_InitFile` | Initialize name +08 and refs +0C. Read into +1C or request callback 001D9E80. Synchronous success calls 001DB1B0 at 001DB2E3. |
| 001DB1B0 | `Ptx_FinalizeFile` | On readiness locate NAME and DTNT, set NAME header +2C, DTNT count +20 and payload +28 when present, then set +14 to 8. |
| 001DD060 | `Ptx_ReleaseFile` | Decrement +0C. At zero remove the cache entry, set +14 bit 10h and queue the PTX file via 004CAFF0 and 004CAFF4. |
| 001DA940 | `Pax_FindChunkHeader` | Walk headers by the length at +04. Compare byte-swapped tags and stop at END., the buffer limit or a non-advancing step. Used for PTX NAME and DTNT. |
| 001DA9D0 | `Pax_GetNameByIndex` | Check for a NAME header and walk NUL-terminated strings from +10 to the requested index. Return a pointer or zero. |
| 001DB300 | `Ptx_GetNameByIndex` | Pass the NAME header at PTX +2C and the supplied index to 001DA9D0. The header is set by 001DB1B0. |
| 0017A3B0 | `Renderer_CopyTextureWrapper` | Copy fields +08 through +10. For a distinct wrapper link into 0041E64C and retain the texture record and its optional owner at record +94. |
| 0017A710 | `Renderer_ReleaseTextureWrapper` | Clear the current wrapper if matched, release +10 through 0017A620 when present and unlink the wrapper. Called at 001E4982 during model teardown. |
| 001DC0B0 | `Renderer_BuildPaxMaterialArray` | Allocate 4Ch per material, call 001DBE70, store the index at +32 and advance by A4h per source. No direct retail caller established. |
| 001DBE70 | `Renderer_InitMaterialFromPaxMaterial` | Compare Protius 005F9BA0. Read +80, +84 and two slots at +8C, +94 and +9C. Derive mode +30 and flags +31. Separate from XRND command decoding. |
| 001DBA90 | `Renderer_InitMaterialFromPaxShader` | Compare Protius 005F9590. Switch on the first word of a 20h-byte record, use texture indices at +18 and +19 and call 001D9FA0 for types 1 and 2. |
| 001D9FA0 | `Renderer_SetupPaxShaderSorting` | Compare Material::AutoSetupSorting at Protius 005F94D0. Translate shader +0C masks 4, 1 and 2 into material +31. Mask 2 clears 38h last. |
| 0020B210 | `Renderer_IsTexcoordNormalVariant` | Test selectors 6, 7, 9, 10, 12 and 13 for the generator flags at +121 and +123. Selector 14 reads a normal independently at 0020E2BD. |
| 0020B270 | `Renderer_TexcoordNeedsEyeVector` | Test texture selectors 13, 7 and 10. The builder also checks the second color selector for the +122 eye-vector generation flag. |
| 0020B2B0 | `Renderer_GetSkinInfluenceCount` | Map position selectors 2 through 5 to one through four influences, else zero. Result at vertex program +118 selects the normal source. |
| 0020B660 | `Renderer_InitVertexAttributeTable` | Initialize 16 entries of 10h bytes with stream zero and type 2 at +08. Used for the built-in programs at 0020AC76. |
| 0020B970 | `Renderer_AssembleBuiltinVertexProgram` | Reserve a 12-byte program slot at descriptor +124, call 0020B880 and copy 100h bytes of attributes to +04 on success. Three calls from 0020AC50. |
| 0020B630 | `Renderer_FreeVertexProgramBuffers` | Release aligned buffers at manager +14, +1C and +00. Called at 001EE3E2 with manager 005239F0. |

The four additional Xbox bookmarks mark the list unlink code at 001DB3E0, the second material loop at 001DC140 and the two coordinate cases at 0020DE5E and 0020E2BD. The first two had no defined function at those addresses. The PC comparison bookmarks cover 005F94D0, 005F9590, 005F9D9F, 005F9FF0, 005FA0E0, 005FA7F0, 0060DB40, 00629A90, 00629DC2, 00629E72 and 0062A640.

## Reproduction

Run from the branch root with the same original binaries, Python dependencies and [pinned local writers](PROTIUS_MESH.md). The [audit tool](../tools/audit_material_bridge.py) checks 68 Xbox and 32 PC calls, 92 other instructions across both images, direct references to both Xbox loops and constructors, blend tables, selector dispatch tables and selected literals. The archive comparison is specific to the surveyed single-geometry, single-pass files. The converter option executes the three hash-checked local scripts on in-memory files.

```powershell
python -B tools/audit_material_bridge.py ../Protius/default.xbe --pc ../Gladius/protius.exe
python -B tools/audit_material_bridge.py ../Protius/default.xbe --pc ../Gladius/protius.exe --bec ../Protius/gladius.bec --converters ../Protius
```

The archive run writes `bridge_programs.csv` and `bridge_layouts.csv` under `build/graphics-audit/protius`. The converter option adds `bridge_converted.csv` and `bridge_variant.csv`. Program offsets and submesh ordinals in the CSVs are decimal. The layout columns end0 and end1 give the exclusive end of declared input bytes in each stream. Tail counts refer only to stride 36 and can count a shared vertex once per submesh. Join character rows to the earlier `protius_sets.csv` using key and submesh against key and source_index. [MB01 through MB05](RUNTIME_TESTS.md) cover the remaining runtime checks.
