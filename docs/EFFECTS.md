# Particle systems and visual effects

**Preserve the source chosen at load time, the order of draw calls and the actual texture binding.** The Xbox archive contains different versions of some effects under the same name. Two texture names also have different base images. A converter that always takes the text file or deduplicates by filename could change particle density, omit a sprite or select the wrong image.

This is a static analysis of the [build 5558 executable](GRAPHICS_AUDIT.md). Addresses, offsets, masks, register values and inline layouts are hexadecimal. Counts, token IDs, packet types and dimensions are decimal unless marked. See the [function index](EFFECT_FUNCTIONS.md) and [pending tests FX01–FX12](RUNTIME_TESTS.md). No game code or assets were modified.

## Reproduce the survey

```powershell
python -B tools/audit_effects.py path/to/default.xbe --bec path/to/gladius.bec
```

The XBE check runs independently when `--bec` is omitted. It verifies the retail hash, 140 direct call destinations, 72 other instruction sites, 38 virtual slots, 41 token names and IDs and four literals. These are selected checks of the paths described below. They cannot establish execution frequency or resolve all indirect calls.

The archive used here has SHA-256 `808142dcc2c65cf5e30b57f804a05e6f5c58044b8fc675a00952979eb613a500`. The reader in [fx_archive.py](../tools/fx_archive.py) targets its observed formats. It checks member spans, dictionary references, version, block boundaries, envelope indices and key counts, packet field order and frame tags. Unrecognized variants can fail the survey. BEC paths are hash candidates. A path miss or a filename inferred from a reference needs independent confirmation.

The optional scan writes seven local CSVs under `build/graphics-audit` or `--out`. Join sources and definitions by source variant and file, then packets by block index. Keep anonymous hashes. Indexes start at zero except the first differing token line, which starts at one.

| File | Use |
| --- | --- |
| fx_catalog.csv | Config, alias, load flag and root emitter |
| fx_sources.csv | Variant, BEC hash of text counterpart, inferred name, catalog membership, counts and BRF availability |
| fx_differences.csv | First different token line or EOF, line totals and ordered particle rates on both sides |
| fx_definitions.csv | Block names, curve and key counts, texture, flags, blend preset, draw type, rate and explicit frame fields |
| fx_packets.csv | Packet order, child type, launch, delay, count, rate and candidate archive and pack hits |
| fx_textures.csv | Texture reference totals, candidate path hashes and file magic |
| fx_texture_candidates.csv | Matching PTTP names across bundles, dimensions, raw format and mip words, offsets and SHA-256 for the first level and entire stored payload |

## Which file does the executable read?

00087CE0 loads a catalog under the config directory. Calls at 0006DFC1, 0007FDD1 and 00163BC0 identify newfx.tok and BattleFX.tok. During catalog loading, 00087DEF calls 000848E0 to open `$d\buildpaks\fx_files.pak` through 001E5D00. The active pack base is 004CF1DC. A PAK1 header gives the member count at +04. Each 16-byte directory entry stores name offset, data offset, size and a reference field. 001E5F50 strips the path, compares basenames ignoring case and increments the field at +0C on a match.

1. At 0008491A and 00084928 the loader requests fx_strings.bin and fx_lines.bin. 001ACA20 publishes line and word tables at 004B2A2C and 004B2A30. A reader initialized by 001ADBF0 copies these to +1564 and +1568.
2. The table at 0037FDD8 holds keyword pointers paired with integer IDs. 001AD290 replaces the three-byte string offset of each first word it resolves with its token ID followed by FF FF. The offline reader uses pristine dictionaries before this mutation.
3. 001AD900 tests for an active pack at 001AD93E, appends `.brf` and calls the basename lookup at 001AD9FA. A hit supplies cursor +155C and remaining bytes +1560. A miss or no active pack reaches the original path open at 001ADAE0. A previously cached asset may avoid a new read entirely.
4. 001AD730 consumes a packed line index. A byte below 128 is the index. Otherwise combine its low seven bits with the next byte shifted left seven. 001AD390 reads a four-byte line descriptor with low 24 bits giving the offset and high byte the word count. Word indices use the same variable width. 001ACA40 resolves three-byte offsets and strips the high bit marking a word's final character.
5. 00088166 and 00088170 release the dictionary members. 00088178 closes the active pack. Record the active pack, cache and reader for each open. File availability alone cannot decide which source reached an instance.

### Measured differences

The two catalogs contribute 51 and 48 SETFX aliases. The 99 distinct aliases have 60 set and 39 clear load flags. They name 87 distinct emitters, all with packed counterparts. 000881B0 also supports registration by emitter name outside those catalogs.

The pack has 1,488 members. Two dictionaries contain 6,002 strings and 9,222 line descriptors. The other 1,486 members are 615 EMT, 575 SPR, 273 PRT and 23 LGT streams. All have candidate text counterparts. The scan compares ordered fields after removing text comments and splitting whitespace and commas. It preserves spelling and numeric strings. Equality is at this token level.

- **1,429 pairs match and 57 differ.** Differences include 16 emitters, 37 particle files and four sprite files. All 37 particle files have different ordered rate lists. For example, affinityair_teleporta.prt has rates 162 and 32 in text and 324 and 64 in the pack. This file is outside the direct catalog children.
- Four catalog roots differ. The aliases `react crit`, `react die`, `react weak` and `react norm` resolve to template_hitblood C, H, L and M respectively. C, H and M each add a puddle sprite packet in the packed stream. L has the same child name on both sides. A source change can matter even if the child set is unchanged.
- The text variants of the 87 roots reference 144 distinct children. Their packed variants reference 147. Every direct child has a candidate BEC path. Two in each set have no BRF member, template_stunring.rng and template_hitblockring.rng. These exercise the fallback when opened uncached with this pack active.
- The full archive search takes entries with FX_M3K_VERSION within the first 512 bytes, then validates the version 2 token structure. Of 74 text files beyond the paired set, 61 match ring child paths. The remaining 13 have 17 blocks of 45 envelopes, consistent with rings. Their identities remain open.

| Observation | All text | Packed streams only |
| --- | ---: | ---: |
| Files | 1,560 | 1,486 |
| FX_NAME blocks | 4,243 | 4,164 |
| Envelopes | 102,943 | 98,912 |
| Keys | 214,131 | 205,890 |
| Emitter packets | 3,444 | 3,453 |
| Packets with count 255 | 565 | 567 |
| Distinct non-null texture names | 140 | 131 |
| Candidate direct PTTP paths | 129 | 124 |

The sets overlap. The packed column excludes text fallbacks. Neither total predicts resident objects. Across all emitters, template_swingaffinitywindsparks.prt and 36u_applehit.rng each miss the candidate child path twice per variant. None of those references occur in the 87 catalog roots.

## Asset graph and parsing

000867F0 selects one of 128 buckets at 003D2C50 with the low seven hash bits and compares full hashes. 00087A00 registers or reuses entries. 000879B0 acquires an emitter through 00019700, which compares names ignoring case and maintains +14 references. 000192B0 calls 00018F60 to load definitions. 00087860 requests resources, 00086B10 walks definitions linked at +78 and packets starting at +8C, and 000868A0 dispatches by packet type. At 00086C60 entry state +08 of zero fails, two succeeds and other values require a readiness check or empty asset.

001BB6B0 uses shared fields from 001B7280 and appends packet definitions via 001B4CE0. A packet occupies 0x24 bytes. Emitter head and tail are +8C and +90. The packet has launch at +08, type at +0A, float delay, count and rate at +0C, +10 and +14, label at +18, child at +1C and filename at +20. The six FX_EFFECT fields have consecutive IDs 42–47 in packet, name, launch, delay, count and rate order.

| Type | Child | Acquire | Constructor | Stream reader | Text packets | Packed packets |
| ---: | --- | --- | --- | --- | ---: | ---: |
| 0 | Sprite | 001BB410 | 001BAB60 | 001BA010 | 2,163 | 2,172 |
| 1 | Ring | 001BB330 | 001BA8C0 | 001B9D40 | 133 | 133 |
| 2 | Particle system | 001BB4F0 | 001BAE00 | 001BA320 | 977 | 977 |
| 3 | Mesh | 001B62C0 | 001B5DB0 | Model or animation path | 127 | 127 |
| 4 | Lightning | 001BB5D0 | 001BB090 | 001BA5F0 | 44 | 44 |

Type 3 resolves four candidate files under `data/effects/mesh`. Three PAX files account for 22 references. One PAN accounts for 105. The mesh update and draw stay with the parent emitter. Standalone Blank FX has its own list. No sixth packet type was established.

### Fields and envelopes

Shared fields include delay +04, count +08, period +0C, lifespan +10, material +14, attributes +18, blend preset +1A, draw type +1B, texture name +20 and curve pointers beginning at +24. Per-family readers extend or repeat this layout. 00203DA0 uses 00202E70 before parsing particle rate +98, life range +B0/+B4, launch range +B8/+BC, fade range +C0/+C4, four colors +C8 through +D4 and atlas fields.

An ENVELOPE line supplies slot, key count, mode, high, low and a time, value and bend triplet per key. Observed slots are contiguous from zero. Text emitters have 20 envelopes per block, sprites 31, particles 26 and named rings 45. Lightning usually has 40. Both versions of test_01.lgt have 39. Preserve the declared lengths.

001B2000 searches backward for a key time at or before the input. Each eight-byte key stores a float time and two unsigned words. The scale at 003563A4 is approximately 1/65534. Map value to low + value × scale × (high − low). For a segment fraction f and difference d between mapped endpoints, the interpolated value is

```text
start + f*d + sin(pi*f)*d*(bend*scale*8 - 4)
```

A time above one returns the selected mapped value on this path. Capture exact endpoints and repeated times before encoding boundary rules. 001B2270 has a separate alternating phase path. 001B2420 reduces equal-valued two-key curves to a scalar at +14 with count +18 zero. 001B6B70 searches for matching curves. Track sharing when replacing a single effect.

## Spawning, clocks and lifetime

00087170 passes an actor's position and controller to the same entry dispatch used at 00087448 for position firing. 001B9810 can resolve a named joint via 00015890, then retry bodyThoracic. The result is stored at instance +82. 001B52A0 composes the joint matrix from controller +3C with +40 into instance +58. 00087480 goes through 001B9B90 to copy an initial matrix. 000875E0 goes through 001B99E0 to retain a matrix at +84 and its translation pointer at +44. Preserve these ownership rules when a parent moves or disappears.

001B4C80 links a 0x18-byte handle at 004B2D1C/004B2D20 and publishes the current handle at 004B2CAC. Handle fields include count +08, state +0A, flags +10 and elapsed time +14. 001B8F60 creates emitter instances with handle +30, definition +38, matrix +58, child head and tail +60/+64, and age +1C starting at negative delay. It consumes shared random state 004CA344. 001B8950 creates packet instances with definition +64, negative delay +1C, zero budget +58 and the low byte of the converted count at +41.

- 001B6C60 is the root update target. 001B6D06 calls evaluation slot +04. Launch zero copies the root's XYZ at +20 into packet +10. Other launch values point at the root's +20. The position pointer goes to packet +44. 001B6D66 calls packet slot +0C.
- 001B96A0 advances packet age using time_RealDelta at 0049C214 when handle flags intersect 05. Otherwise it uses time_delta at 0049C218. Once eligible, budget always grows by rate × time_delta. 001B9712 truncates the accumulated budget and caps launches to the remaining byte. FF caps this update at 255 without decrementing the byte. With a child present, the loop subtracts one budget unit per iteration. Check zero counts, missing children and pausing separately.
- Sprite, ring, particle and lightning launches call 001B9240, 001B91D0, 00203880 and 001B92B0. For a type 3 packet the parent checks child +28 and compares child timestamp +38 against time_clock at 0049C210. 001B6DB3 advances its animation on a timestamp change. The draw at 001B6E0F goes through 001B6180 to 001A5990 or 001E6E90.
- 001B1820 warns and returns on a repeated update while 004B2B5C is set. It clears handle counts and runs the six lists in the table below. Walkers retain the next link +50 across a possible destruction. On eligible instances, handle state 2 clears +41 before update, and 3 goes to destruction. Update slot +0C can also request destruction via slot zero.
- 001B187D tail-jumps to 001B0F90. The sweep adds time_delta and unlinks empty positive-age handles whose state differs from 1. 001B1890 clears instances and 001B19A0 performs shutdown. Compare creation and first update on the same frame because child lists run before emitters.

## Layer and family order

The [queued quad replay](RENDER_QUEUE.md) at 001CD389 precedes the main FX call at 001CD3B3. The main call passes one. 00085210 and 00085220 enqueue menu callbacks via 001BFA30 at 004BC2B0/004BC2B4. The record has vtable 00356C2C, argument +0C and function +10. Slot +04 reaches 001BE000, which calls the function at 001BE004.

| Pass | Callback | Call to 001AF8E0 | Selector at 004B2CB0 | Argument |
| --- | --- | --- | --- | ---: |
| Main | Frame update | 001CD3B3 | Normally zero, confirm at entry | 1 |
| Menu back | 00085160 | 000851A9 | 80000000 | 0 |
| Menu front | 000851D0 | 000851EF | 40000000 | 0 |

The menu callbacks select camera 003D3050, set the selector, reset it to zero and restore the previous camera. FX_Fire2d sets the high bits at 000870F6 or 0008710A, with an optional OR of 05 at 00087122. The list filters accept a missing handle or an exact match between handle flags masked by C0000000 and the selector. Definition flags, instance flags and nonnegative age also matter. Menu placement relative to other queued commands needs a trace.

001AF8E0 clears the update guard on entry, performs camera setup for a nonzero argument, and tests noDraw_fx at 004B2B74. This gate is distinct from the firing control NoFX at 004B2CB4. The table follows **update order**. The draw order is lightning, rings, emitters, sprites, particle systems and Blank FX.

| Family | Head | Update walker | Vtable | Update +0C | Draw walker | Draw +10 | Draw order |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| Ring | 0050ABC8 | 001B11F0 | 003569E0 | 00206410 | 00205CD0 | 002058D0 | 2 |
| Sprite | 004E10EC | 001B1150 | 003569F8 | 001EADF0 | 001EA120 | 001E9350 | 4 |
| Particle system | 005095CC | 001B1290 | 00359AB4 | 00203700 | 00202850 | 00202C00 | 5 |
| Blank FX | 00509588 | 001B1470 | 00359908 | 001FFCF0 | 001FEE90 | 001FDC40 | 6 |
| Lightning | 0050AC38 | 001B1330 | 00356A18 | 00209070 | 00208940 | 00208510 | 1 |
| Emitter | 004B2D30 | 001B13D0 | 00356AF8 | 001B6C60 | 001B59A0 | 001B6DD0 | 3 |

001B66E0 and 002029A0 insert sprites and particle systems in descending unsigned order of the material pointer at definition +14. Equal keys insert newest first. Recreating this with a distance sort can change blended overlaps. Record effective order and resource identity because pointer values vary between runs.

## From instances to NV2A

**Sprites.** 001E9350 passes draw type +1B to 001B0A40 at 001E93A3. Type 0 projects through 002094A0 and divides by W. Size includes camera +270 and a factor near 0.707. Rotation adds π/4 for the corner basis. One axis uses sys_aspect. Type 1 reactivates the camera and uses half the supplied size. A changed nonzero material closes an open batch and replaces 004E10C0. The path can open mode 8, count zero, layout 0C, write four 24-byte XYZ, UV and color vertices through 001AF580, then check for restart. The walker closes the last batch. Projection rejection can still yield a successful return.

**Particle systems.** 002015E0 is the evaluation slot. FX_RATE controls a second budget inside the particle system. 002035BF–002035CB copies definition +98 to remaining budget +88. For nonzero lifespan the evaluation computes time_delta / lifespan × FX_RATE. With zero lifespan it takes FX_RATE directly. It caps the contribution to the remaining budget, subtracts it there and adds it to fractional carry +6C. After allocating a group and linking it at 00201F8F, 0020200C truncates the carry and subtracts the integer portion. 002027F6 calls 00200900 to initialize each allocated node. A doubled FX_RATE can change the total emission budget. Actual counts also depend on lifetime, timestep, gating and allocation success.

**Atlas selection.** The definition constructor calls 001B28C0. At 001B29A0–001B29AE the atlas defaults are 1 × 1 at zero fps. Of 455 text particle blocks, 328 specify those same values and 127 omit them. Of 460 packed blocks, 333 specify them and 127 omit them. No sampled block asks for animated frames.

00203450 copies width, height and fps from definition +D8/+DA/+DC to instance +94/+96/+98. At 00202CE4 and 00202D32 the draw checks textures and applies material state. 00202D37–00202DE2 uses signed arithmetic and computes one UV rectangle for the system at 005095B4 through 005095C0. For positive dimensions and nonnegative elapsed time the operations are

```text
frame = trunc((time_clock - instance.start_at_84) * fps) % (columns * rows)
column = frame % columns
row = frame / columns              # integer division
uv_min = (column / columns, row / rows)
uv_max = uv_min + (1 / columns, 1 / rows)
```

There is no local zero-divisor check before the signed divisions. Keep dimensions positive in any future test asset. Separate an artificial multi-frame replay from evidence of retail use.

00202AC0 prunes expired nodes and requests four mode 8, layout 0C vertices per survivor. It can return the survivor count when reservation fails. 00201050 may also reject a survivor during projection. The aggregate return from 001AF8E0 mixes per-family results and cannot measure draw calls or emitted vertices.

**Streak geometry.** At 00201076 and 002010D6, 00209420 evaluates the same node at two ages. Offsets in the expressions below refer to the node unless qualified.

```text
age      = time_clock - birth(+38)
fraction = age / life(+08)
tail_age = max(0, age - (base_lag(+1C) + fraction * lag_delta(+2C)))
P(t)     = origin(+20) + direction(+10) * speed(+0C) * t - owner(+40).vector(+70) * t²
size     = (width(+30) + fraction * width_delta(+34)) * camera.scale(+270) / head_W
```

002094A0 checks depth against the inclusive camera +274 and +278 interval, then transforms by camera +20. Both head and tail must pass. After perspective division, projected length is at least the computed size. Color uses base bytes +3C and signed channel deltas +48 with a rounded fraction² × 256 weight. 002012CE checks the batch before 002007A0 emits the aspect-adjusted quad with shared UVs. This explains a particle streak. Other persistent trails need their own submission evidence.

**Ring and lightning geometry.** 002058D0 can delegate to 002054D0. Both have mode 6 batches of 80 vertices with layout 04 and separate mode 2 paths. 00208510 invokes lightning slot +14 at 00207130. Its mode 6, layout 0C reservation uses 2 × (point count − 1) × (section count + 1). Blank FX dispatch is located, but its visual output and use remain open.

All of these inline submissions should be correlated with the [push buffer audit](PUSH_BUFFERS.md). 001C2340 starts method 17FC and reserves the 1818 header at 004BECEC. 001C25C0 can restart a short batch. 001C24E0 derives the actual 1818 word count from the cursor at 004BEBD0, closes 17FC and commits at 001C2563. Capture the final split packets and the PC decoder's actual inputs.

## Texture selection and blending

001B7280 treats both none and null as absent. On the material construction path 00084B90 builds `$d\effects\texture\%s` and 00085430 initializes a material. Attribute handling copies the low byte of definition +18 to material +31 and preset +1A to +34. 001B2560 checks each nonzero wrapper at +28 and +2C. 001B2780 jumps to 001B2650, which skips repeated material pointers through 004B2C74. The sprite and particle walkers clear this cache on entry.

For types other than 2, 4 and 5 the stage loop visits up to two consecutive wrappers, stopping at a null slot. It calls 00178DF0 with the stage selected at 004B3174 and 001BD260 for presets +34 and +38. [Blend presets](RENDER_QUEUE.md) 0, 1 and 2 all use source alpha. Preset 0 uses inverse source alpha for the destination. Presets 1 and 2 use one. The equations are 8006, 8006 and 800B respectively.

| Material +31 mask | Action |
| --- | --- |
| 02 | Disable culling if set, otherwise call 001BD6A0 |
| 04 | Enable alpha test GREATER with reference 0.5, disable blending and initially enable depth writes |
| 41 | When 04 is clear, disable alpha testing and enable blending if either masked bit is present |
| 10 | Disable depth testing if set, otherwise enable it |
| 08 | Disable depth writes if set, otherwise enable them. This final decision can override the earlier enable |

The 140 distinct text texture names give 129 direct PTTP hits. Matching those names across standalone v3 PTTP bundles gives 177 inline records. Of 47 repeated names, two have different SHA-256 values even when restricted to the first compressed level using the [texture upload](TEXTURE_UPLOAD.md) size calculation.

| Name | Direct FX hash | Other bundle hashes | Consequence |
| --- | --- | --- | --- |
| blob1.tga | 04F8AB60 | 523E4A0E, B878F5FF | First two records share a 32 × 32 image. B878F5FF carries a different 64 × 64 image. |
| water.tga | 1E25639A | 1422A98C | Both are 128 × 128. The first level differs and the mip words are 0 and 8 respectively. |

Eleven names miss both the direct path and the case-folded PTTP name index. None belongs to a direct child of the 87 catalog roots in this survey. Other pack types, aliases and dynamic requests remain open. Capture the name lookup, resident record and final generation before treating an unresolved name as a missing texture.

## PC comparison and replacement constraints

In [d3d_render.cpp](../src/d3d_render.cpp), the hook at 001CD3B3 runs sun shadows and SSAO, scopes in_fx around the original call and marks the 3D boundary. The **back menu** hook at 000851A9 can force 4:3 aspect and invokes that same wrapper. The front call at 000851EF is redirected by [game_resolution.cpp](../src/game_resolution.cpp). [d3d_program.cpp](../src/d3d_program.cpp) selects soft particles when enabled, inside the wrapper, with a G-buffer view, blending and depth testing on, and depth writes off. This predicate can include more than particle-system nodes. Log actual eligibility and bindings for both menu layers.

For future asset work, keep both definition forms, resolve the loaded variant per request, preserve packet order, curve slots, clocks and attachment lifetimes, and key texture replacements by the resolved resource. The generated reports support comparison and selection. They do not rebuild the pack or establish visual parity. The next useful trace follows the callback FIFO into the 2D renderer, including font and sprite commands, clipping and state restoration around both FX callbacks.
