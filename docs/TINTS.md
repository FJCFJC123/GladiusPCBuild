# Material tint and inherited draw state

A submesh can select its own skinning shader and draw while using the previous material and textures. In the [surveyed retail archive](MATERIALS.md) this happens on **170 assignments in 78 models** under a static replay of the transformed list. Each has an earlier writer in that same list with the same visibility mask, tint mask, pixel program and upper 28 vertex-key bits. The differing low nibble agrees with the highest occupied weight lane on both draws.

For asset upgrades, keep material state in draw order, record where it came from and retain the trailing state changes. Splitting a mesh by skin influence count does not imply a second material. Merging two draws that share a program can erase an intervening state change.

This investigation uses the original [Xbox build 5558](GRAPHICS_AUDIT.md), [Protius](PROTIUS_MESH.md) and the three pinned local converter sources. The archive comparison runs only the character writer. Addresses, keys, opcodes, masks, packet words and field offsets prefixed by + are hexadecimal. Sizes, table indices, source ordinals and program byte offsets in examples are decimal. Runtime validation is pending.

## Where the engine stores an editable tint

1. At 001E4625 and 001E4646 the model preparation routine pushes -1 for both measurement and copying. In the copy routine the stack allocation is 5DE4h, four registers are saved and the fourth argument is at ESP+5E04h. The return at 002191C1 pops 16 argument bytes. At 00219111 the -1 comparison selects the copy block at 002191DF. The alternative at 0021916A can retain the command pointer for other arguments.
2. On the first occurrence of a program pointer, 00219100 copies eleven 32-bit words, then the command loop advances by command byte +01 and includes four bytes for the terminator. A repeated pointer takes the equality branch at 002190B4 and reuses the copied program at 002191D3. This applies within a single copy invocation. Check whether two actors share a prepared model before attributing a tint to one actor.
3. At 001E4430, the argument is the **model**. Its +2C points to the geometry instance, whose +18 and +1C hold the two material arrays. The model itself holds the program-state pointer array at +20 and its count at +24. Each record starts zeroed and spans 76 bytes. Only a command 02 immediately after the four-byte prefix causes the engine to write the command pointer at record +48 and copy program +10 into record +40.
4. At 001E46C2 the model applies defaults from its PTX at +08. The path at 00118930 reapplies defaults, then optional sets from the associated object's +A0 and +A4 in that order. The actor preparation path also calls the set applicator at 00050BE4 and 00050C03. Capture the actual paths and timing per actor.

There are 8,378 distinct program offsets and 83,280 assignments. All 8,209 programs with command 02 have an initial enable byte of zero. The other 169 omit both 02 and 01. Of 3,480 programs with a nonzero raw tint mask, 3,352 have a local command to edit. Of those, 1,246 are shared by multiple submeshes, accounting for 4,841 assignments. The other 128 raw masks on programs without a local command account for 129 assignments.

## PTX defaults and custom colors

The PTX scan found 475 bundles with six DTNT entries each, among 3,775 PTTP files. All 2,850 entries have alpha FF. Each serialized entry is a little-endian NAME index followed by R, G, B and A bytes. Xbox 001C4FC0 reads count +20 and payload +28. It constructs up to six entries at set +08, stride 12, each containing a name pointer, an AARRGGBB word and an enable byte at +08. Fewer than six entries leave disabled placeholders. More than six takes the all-placeholder path. Neither partial case was observed in a nonempty retail DTNT.

| Source | Observed or constructed order |
| --- | --- |
| Retail DTNT | Skin, Hair, Cloth1, Cloth2, Armor1, Armor2 |
| Custom set constructor 001C4CC0 | Cloth1, Cloth2, Armor1, Armor2, Skin, Hair |
| Model selection bits | STYP entries in file order whose type intersects 08, each resolving its SELS index |

**Use names to join these lists.** The positional orders differ. At 001C4B8B the entry first passes a case-insensitive name comparison. The second lookup at 001C4BB2 passes the entry name and mask 8 to 001DA8A0. Its byte comparison at 001DA8F6 is case-sensitive. Preserve spelling as well as capitalization. A nonmatching type consumes no bit. The bit at 001DA91B advances only after a matching-type entry fails the name test.

Across the 159 models with tint bits, 789 entries have type 8 and five have type 9. The latter consume positions in both the type-1 visibility and type-8 tint lists. They name set_faceFront or set_faceEyes in 3C980FC3, 8504A35C, 2DDAC93C and 18AEEF11. Their five relevant program masks cover 25 assignments. They have no matching default tint name in the retail DTNT sets. Filtering solely by the prefix set_tint would shift later bits.

The custom path can parse TINTING, TINT, COLOR and ENABLED records or take six RGB triples at 001C4C60. The RGB path uses alpha FF and disables an all-zero triple. The default PTX path enables supplied entries, so black is not a universal disable marker. The merge at 001C5270 skips disabled source entries. The one at 001C5300 copies them. Applying a disabled entry skips the write. It does not undo a prior write. Test persistence after equipment or team changes.

### What reaches the draw

At 001C4BCF the entry bit is tested against record +40. An enabled match calls 001B2790 to write R, G and B scaled by 1/255 to command offsets +04/+08/+0C and +14/+18/+1C. Both alpha floats remain untouched. 001B2540 sets command +02 to one.

- If context +D00 mask 2 is set, 001EF157 calls D3DDevice_SetMaterial with command +04.
- Otherwise 001EF161 chooses command +04 for an enable byte of one, or 0050AEF8 for the fallback. This path also copies +44 to +30. With 004B2C84 equal to zero, the vector goes to constant indices A4 and A5. On the alternate path the first write targets A5 with all four components interpolated, followed by another A5 write with the selected vector at 001EF269. Capture the ordered packets and the final constant bank. A single snapshot at the first write could be misleading.
- Protius 00603DB0 builds a set using PTX +24 for the payload. 00600C40 tests the filtered bit against material +08. Unlike the Xbox RGB writer, 0062A6A0 stores four normalized channels at +30 through +3C. 00601600 sets +16 mask 10h. The activation path at 00629A90 also handles color interpolation, alpha overrides and the component mask. Neither path guarantees identical final color on its own.

## Pairing texture bundles without a path list

The BEC path hash in [becdiff.py](../tools/becdiff.py) is a linear CRC starting from zero. For equal-length suffixes the prefix contribution cancels when XORing two hashes. Replacing the last three characters of a presumed path gives a candidate PTX key by XORing the model key with 37B5E614 for PAX or B46663D3 for PAO. The audit accepts only a key present as a PTTP bundle. These are same-stem candidates. PTXCallback, an explicit alternate name, cache reuse or a later override can select something else.

| Check | Archive result |
| --- | --- |
| Model to PTTP candidate | 1,772 via PAX and 59 via PAO. Only 3A622D64 lacks a pair and its sole texture object is NO_TEXTURE. |
| Model and PTX both have tint data | 103 models, accounting for 2,397 locally editable programs with a matching default and 5,103 assignments |
| Only one side has tint data | 56 models with tint bits and no candidate defaults, 12 with candidate defaults and no tint bits |
| Texture object to PFHD | 4,716 unique normalized name candidates and 119 NO_TEXTURE objects. The assignment and command counts differ from these object counts. |

The game builds its wrapper array in PFHD order. At 00179A63 it compares TXTR names against wrappers for address flags. Mask 1000h at wrapper +0A marks a handled wrapper. Check the duplicate-name case before assuming the second TXTR row can change the same wrapper. The later XRND resolver at 0020B0C0 stores the first matching wrapper index in texture +0C. 001E42D0 can remap the active model table. At 0020A9E0 an explicit texture +04 pointer takes priority over the current table indexed by +0C. The audit uses [normalized file names](MATERIALS.md) as candidates and does not simulate cache contents, missing wrappers or overrides.

- **8208A4AE** pairs with B5BD42BA. XRND armor index 1 maps by name to PFHD 4 and skin index 3 to PFHD 2. Both PFHD names use variant 01, while the corresponding TXTR names use 04. This independently supports the [variant lookup experiment](MATERIAL_BRIDGE.md). The model's first tint bit names Armor2. Program offset 132 instead has mask 04 for Skin, which joins to DTNT entry zero, color FFE6C29D.
- **7D16DE0D** has two variant spelling differences and **1B0C4531** has one. Together with 8208A4AE these account for five non-placeholder objects where the first PFHD and TXTR candidates differ in spelling after folding case.
- **06FEE041** has flag.tga at TXTR 18 and 20 but one PFHD candidate at 18. The pirgdoor2 texture then has PFHD index 20 and TXTR index 21. A TXTR ordinal cannot stand in for a verified live binding.

## Draws with no local texture command

The following trace assumes the normal transformed list at 001EF3E0, an unchanged exclusion word and the original command streams. It tracks the most recent requests within that list. It leaves the initial state unknown and never carries it across groups. Other entry points, callbacks, intervening device writes and the actual shader constants at draw time need a capture.

1. The bit test at 001EF50D selects the list. At 001EF5BA a nonzero intersection of submesh +30 and the exclusion word skips to 001EF74E. For a surviving pair, follow the first program at material +08, then program +14 at 001EF705. The call at 001EF711 enters 001EF330.
2. Opcode 0E enters 001EEF10 at 001EF395. Opcode 09 applies the shader record via 001EEF54 and opcode 08 issues the indexed draw at 001EF36A. Every program without 01 and 02 takes the form `0E 09 08`, optionally followed by `0C` or `0C 03`, before termination.
3. Opcode 0C returns the cursor after that command. A non-null return leads to the second state call at 001EF749, including when two adjacent entries reuse a program. Opcode 03 requests a render state via 001EF128 when the cache requires it. Slot 60 selects alpha testing through the packet header 00040300 at 003430B0. Slot 147 dispatches through 002BA57C to 002A5660 for culling. Zero requests no culling and 900h requests clockwise culling. The [port's cull handler](../src/d3d_render.cpp) uses the same values.

The 170 assignments cover 169 distinct programs, all in group A of skinned models. Define the **writer** as the nearest earlier visible pair in that group that binds textures. Each writer has a material command, an embedded draw and no 0C tail. It supplies stage zero for all 165 assignments using pixel program 3 and stages zero and one for all five using pixel program 8.

- The writer is the immediately preceding draw in 163 cases. Seven require looking farther back. Both raw tint masks and both submesh exclusion masks agree in every pair. With the same exclusion word, either both pass or both fail. Replaying the named LOD masks preserved the writer for all 178 surviving occurrences across levels 0 through 4 (55, 42, 30, 28 and 23). These are repeated views of the same assignments.
- Only the low nibble changes within the vertex key. On each side it equals one plus the highest occupied [weight lane](SKINNING.md), counting lanes from one. Comparing writer to later draw gives 117 transitions from 3 to 2, 23 from 3 to 1, 19 from 2 to 3, nine from 2 to 1 and two from 1 to 3. A later draw can use more influences than its writer.

| Model | Submesh ordinals | Ordered requests in the static trace |
| --- | --- | --- |
| A6A7C07C | 2, 3, 4 | Program offset 88 requests no culling. Keys change from 40000424 to 40000423 to 40000422. The last draw requests clockwise culling in its tail. |
| D4FD8C99 | 15, 16, 17 | Offset 528 requests no culling and binds titan_armor_titan_armora.ra. Both later draws use offset 572 with visibility mask zero and tint mask 10h. Ordinal 16 enters with no culling requested, then requests clockwise culling in its tail. Ordinal 17 enters with that request in effect and repeats it after the draw. Grouping by program pointer alone loses this distinction. |
| 94F02A25 | 2, 3 | Offset 88 enables alpha testing and provides the material for mask 02, set_tintHair. Offset 132 draws before clearing the alpha test with 0C 03. |

## Character writer experiment

The character writer retained 2,852 submeshes from 439 SKEL models. Every emitted SHDR +80 mask equals the original program +10 word. All filtered tint names agree after taking the writer's selection for the 46 retained draws without a local bind. Those 46 belong to 41 models. Of those draws, 30 in 25 models carry a nonzero raw mask even though the Xbox state record lacks an editable local field.

Compare the writer's ordered normalized names with the emitted MESH material index, SHDR +8C/+8D slots and corresponding TXTR names. **38 agree and eight differ**. These eight come from the previously unclassified `no_local_binding` group. They are separate from the 33 differences in [the earlier comparison](MATERIAL_BRIDGE.md) where local bindings were available.

The fallback in Converter_Character.py near lines 915–962 searches forward for populated slots or uses texture zero. Ramp pairing is handled separately. Four differences have a following populated block and four reach the end with slot zero named eye.

| Asset key | Writer → draw | Predicted from earlier bind | Original converted names in order |
| --- | --- | --- | --- |
| 272BDB17 | 7 → 8 | titanwater_armor_titanwater_armora.ra | eye |
| BF814D45 | 13 → 14 | summoner_armor_summoner_armora.ra | skygold_r.rm, summoner_armor_summoner_armora.ra |
| 101C9CF1 | 0 → 1 | skeleton_skin | skeletonimp1_armor |
| 8504A35C | 11 → 12 | samniteste_armor | samniteste_skin_samniteste_skina.ra |
| 8BD0FDE1 | 3 → 4 | grid512 | eye |
| A7E1BC89 | 3 → 4 | grid512 | eye |
| 9B3A050F | 3 → 4 | grid512 | eye |
| 0D1A2C35 | 3 → 4 | archerf_armor_archerfa_armor.ra | archerf_skin |

For each difference the audit repeats conversion in memory. It copies the parsed material slot list and fills only the target's empty block with the preceding writer's slots. All eight trials produce the predicted names for the target with unchanged MESH and TXTR chunks. This isolates a slot-selection decision. It does not establish a visible defect, prove equivalence of other output chunks or change any converter or source asset on disk.

## Ghidra reference

These 18 new names in default.xbe describe the observed behavior. The existing descriptions at 00218FD0 and 001E4430 were revised to identify the copy argument and the owner of the state records. The Protius comparison notes retain the PC symbols.

| Xbox address | Function | Evidence |
| --- | --- | --- |
| 001E40D0 | `Renderer_ApplyDefaultPtxTints` | For model +08 PTX, construct a six-entry set, apply to this model and destroy the temporary set. Called at 001E46C2. Compare PC 00603DB0. |
| 001C4FC0 | `Tint_InitSetFromPtx` | Use PTX count +20 and DTNT payload +28. Map NAME indices, pack RGBA as AARRGGBB and enable supplied entries. Over six defaults gives six disabled placeholders. |
| 001C47B0 | `Tint_InitEntryFromDefault` | Read a six-byte DTNT entry, resolve the NAME index through 001DB300 and copy RGBA to entry bytes +6, +5, +4 and +7. The set constructor inlines this work. |
| 001C4CC0 | `Tint_InitCustomSet` | Initialize six disabled entries in Cloth1, Cloth2, Armor1, Armor2, Skin and Hair order. Each entry is 12 bytes starting at set +08. |
| 001C4C60 | `Tint_SetSixRgbTriples` | Read six consecutive RGB triples. Store opaque AARRGGBB at entry +04 and enable at +08 unless the RGB triple is black. |
| 001C4870 | `Tint_ParseEntries` | Read TINTING, TINT, COLOR and ENABLED tokens via the table at 00380060. Match existing names and update packed color and enable fields. |
| 001C4C40 | `Tint_ParseSet` | Pass six entries at set +08 and the input source to 001C4870. |
| 001C4820 | `Tint_AssignEntry` | For distinct entries replace the managed name and copy packed color +04 and enable byte +08. Called by both set merge routines. |
| 001C5270 | `Tint_MergeEnabledByName` | For each destination entry search the six source entries by name. Copy a matching enabled entry using 001C4820. |
| 001C5300 | `Tint_CopyByName` | Copy a matching source entry via 001C4820 even when disabled. Compare the enabled-only merge at 001C5270. |
| 001C4630 | `Tint_ReleaseEntryName` | Release the managed name at entry +00 and clear the pointer. Entry destructor passed to the six-element array cleanup at 001C477F. |
| 001C4730 | `Tint_DestroySet` | Release names at set +08 with stride 0Ch, clear the pointers and run six entry destructors. See 001E411A. |
| 001C4C10 | `Tint_ApplySetToModel` | Apply six entries at set +08 in array order through 001C4B30. Later enabled matches can overwrite earlier RGB values. Compare PC 00600DE0. |
| 001C4B30 | `Tint_ApplyEntryToModel` | Match STYP mask 8, resolve its filtered bit at 001C4BB2 and walk model +20 / +24. Test record +40 and entry +08 before writing RGB and enabling command 02. |
| 001B2790 | `Renderer_WriteMaterialTintRgb` | If record +48 exists, normalize RGB by 1/255 into command +04/+08/+0C and +14/+18/+1C. Neither alpha float is written. Compare PC 0062A6A0. |
| 001B2540 | `Renderer_EnableMaterialTint` | Set byte +02 of the material command referenced by record +48 to one if present. Called at 001C4BE8. |
| 001B2550 | `Renderer_DisableMaterialTint` | Clear byte +02 of the material command referenced by record +48 if present. Called by both PAX material constructors. |
| 00118930 | `Renderer_ReapplyModelTints` | Reach the model via +2C, then +0C and +B4. Apply PTX defaults before optional sets from the sibling object at +08, in +A0 then +A4 order. |

## Reproduce and follow up

Use the inputs and Python dependencies from the [Protius comparison](PROTIUS_MESH.md). Run the [audit](../tools/audit_tints.py) from the repository root, adjusting the sibling paths as needed.

```powershell
python -B tools/audit_tints.py ../Protius/default.xbe --pc ../Gladius/protius.exe --bec ../Protius/gladius.bec --converters ../Protius
```

With both executables the audit checks 71 direct calls, 90 other instructions, the pinned hashes and selected literals and tables. The BEC option adds the retail survey. The converters option additionally runs the pinned character writer. Outputs go to `build/graphics-audit/tints` and stay local.

| File | Use |
| --- | --- |
| tint_defaults.csv | Select a PTX key to read DTNT order, NAME index and packed color. |
| tint_models.csv | Compare the candidate PTX key and extension with filtered model and default names. |
| tint_textures.csv | Inspect original spellings and all normalized PFHD and TXTR candidate indices. |
| tint_programs.csv | Compare raw and locally editable masks and names. Use the model key and program byte offset together. |
| tint_prior.csv | Filter lod to all for distinct assignments. The other rows replay named exclusions. Empty alpha and culling fields mean no known request at that point or no tail write in the corresponding tail column. |
| tint_converted.csv | Join key and original submesh to the conversion results. Filter texture_status to different to inspect the eight trials. |

[Capture cases TI01–TI06](RUNTIME_TESTS.md) cover texture resolution, copied pointers, tint precedence, final constants, inherited state and the eight conversion differences. The [actor appearance audit](APPEARANCE.md) follows alternate PTX selection and the writers of 004B2C84 and context +D00.
