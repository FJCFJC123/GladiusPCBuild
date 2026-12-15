# Joint shadows, reflection materials and off-screen rendering

This pass covers build 5558 of the original Xbox executable. Addresses, field offsets, methods, masks and opcodes are hexadecimal. Counts, dimensions and pixel program indices are decimal. See the [58 verified function names](SHADOW_FUNCTIONS.md) and [pending capture plan](RUNTIME_TESTS.md).

**For asset replacement, preserve joint names, base texture alpha and the original draw order.** An apparent typo in a joint name can turn an elongated shadow into a single spot. A fully opaque replacement diffuse texture can remove the reflection contribution. Five reflective assignments have no texture command of their own.

## Reproduce the checks

```powershell
python -B tools/audit_shadows.py path/to/default.xbe --bec path/to/gladius.bec
```

The executable-only check verifies the [retail hash](GRAPHICS_AUDIT.md), 161 call destinations, 71 immediates, 33 operations, selected tables, strings and floats. It also compares the complete .text E8/E9 byte scan for 002A9340 against nine decoded call sites. This scope excludes indirect transfers, inlined writes and SDK-internal calls.

With the optional local Xbox archive, six CSV reports go under build/graphics-audit. The text readers target the observed retail formats. The model survey uses distinct class MESH names plus PAX configuration names and the candidate path `data/characters/<name>/<name>.pax`. The archive stores hashes. A missing candidate establishes only that this spelling and path failed.

| Local report | Unit of analysis |
|---|---|
| shadow_sets.csv | Declared sets, pair counts, deliberate same-name pairs and matched candidate models |
| shadow_models.csv | Model stem, class and configuration counts, inferred set, path status and resolution totals |
| shadow_pairs.csv | Pair ordinal, two original names, two numeric bytes and predicted controller indices |
| shadow_coordinates.csv | Texture selectors, pixel index, program and assignment counts, occurrences of opcode 07 |
| shadow_reflections.csv | Pixel 8 program, use count and local stage-one texture candidate |
| shadow_neighbors.csv | Assignments missing a local stage-one command and the preceding program in the same file group |

## From configuration to an instance

At 0006DD29 startup loads pax.cfg (4F51266B). The parser at 001E5870 **prepends** a new record for every PAX token. 001E5390 inserts or updates an attribute within that record. 001E5430 normalizes the input path and searches by lowercase stem. 001E5350 returns the first matching record from 004CF144. The key comparison at 001E4D50 is case-insensitive. The actor path at 00050B60 and scene path at 0019D600 both select Basic when no shadowset value is returned. An explicit unknown name can fail the next lookup without a second Basic attempt.

There are 94 records for 92 stems. Both bow_recurve and meshursulanecklace appear twice. The first necklace entry requests NoShadow. The later entry omits that attribute and wins the observed list search. The survey predicts Basic if queried. Check live configuration edits, attachment eligibility and the actual query before assigning visible behavior.

At 0006DF87 startup loads shadowsets.tok (45CB01CF). 001E3FA0 selects the table at 00380C7C. 001E3C90 appends definitions at 004CF120/004CF124. The set lookup compares names case-insensitively in file order. On shutdown 0006E51A enters 001E3F90.

| Object | Fields |
|---|---|
| Set, 0x14 bytes | +0/+4 list links, +8 name, +C pair array, +10 unsigned 16-bit count |
| Pair, 4 bytes | +0/+1 joint name indices, +2 alpha, +3 size. Both numeric values clamp to 0 through 255. |
| Name table at 004CED10 | 255 slots. Name at node +0, reference count +4. 001E2DE0 interns case-insensitively. 001E31B0 releases. |
| Instance, 0x18 bytes | +0/+4 links, +8 controller, +C wrapper, +10 resolved pairs, +14 count. The list head is 004CF118. |

001E2F50 requires the controller, a nonempty set and a wrapper. It copies the four-byte records and overwrites just the first two bytes. The two calls to 00015890 compare the retained spellings against controller +24 skeleton names **exactly**. FF denotes failure. A single failure takes the surviving joint twice. Two failures yield 0,0 at 001E3033. Those entries can still draw. NoShadow is an empty set and fails the count test earlier.

* **Actor.** 00050B60 stores the selected set at +3C and requests `$t\shadow.tga` into +28. 0004F980 checks readiness, stores the instance at +24 and passes actor +8C as controller. It ignores the bind result. 001E3A00 checks the pair pointer and pose before drawing.
* **Scene object.** 0019B2E0 requests `$g\texture\shadow.tga` into 0049C404. 0019D600 uses controller +2C and instance +40 and tears down a failed bind. 0019AB50 visits virtual slot +30, then submits shadows on a second walk for type 7. 001961A0 requires a successful height query at 00196245.
* **Prop file.** The separate PROP token table at 00380BE8 maps SHADOW to 10. Jump table entry 001E25D4 selects 001E20F3. Comparing four bytes with OFF sets mask 2 at current record +C on equality and clears it otherwise. LIGHTING uses mask 1. The downstream shadow consumer of this flag remains open.

The candidate data/texture/shadow.tga (1BD8CB30) contains a 64 × 64 PTTP image, PFHD format 43 and 4,096 bytes of PTDT. This agrees with [DXT5 upload](TEXTURE_UPLOAD.md). Confirm the two path aliases and the actual wrapper generations at bind.

## What the skeleton survey predicts

All 21 sets parsed with matching declared counts. They contain 278 pairs and 157 interned names. The largest is DarkAffinityFire with 26 pairs. Five pairs explicitly use the same joint twice. The name comparison uses the first SKEL-count entries of NAME following the [skeleton audit](SKINNING.md).

| Source | Unique candidate stems | Skeleton hits | Two names found | One missing | Both missing |
|---|---:|---:|---:|---:|---:|
| 127 class MESH fields | 126 | 125 | 1,249 | 184 | 166 |
| Additional PAX configuration stems | 39 | 17 | 100 | 20 | 84 |

The three right columns count pairs across unique matched models. Of the 125 class hits, 92 have at least one single miss and 14 at least one double miss. Classes include props and special models. The simulation assumes the corresponding controller reaches bind. No frame or draw counts follow from these numbers. The class path miss is channelerExp (47064B57).

* On Valens, Basic pairs 8 and 9 request body_Thoracic2. The model has bodyThoracic2. Exact lookup predicts elbow pairs 35/35 and 63/63. Check those indices on a moving pose. Renaming the model joint or normalizing punctuation would change the result.
* Both darkaffinityearth and darkaffinityearthgreater request DarkAffinityFire. Each predicts 10 complete pairs, three single misses and 13 double misses. A separate DarkAffinityEarth set exists. Retain the explicit assignment for comparison.
* Scarab resolves all ten pairs including two deliberate zero-to-zero name pairs. Separate authored coincidences from failure recovery in the trace.

## Ground, geometry and state

000514D0 uses the joint at signed +116 or the actor position at +4C. The optional callback at +1F0 receives a position, 16.0 and a height pointer. A successful sample updates +60. Failure reuses +60. With no callback the height is −0.0625. The gap is the actor world matrix Z translation at [+CC]+38 minus ground. The draw skips when the gap exceeds 2.

For an ordinary gap from 0 to 2 and nonnegative actor scale s at +5C, let f = 1 − gap / 2. The actor passes ground + 0.0625, size scale (f + 1) × s / 2 and alpha multiplier trunc(trunc(256 × f) × s). The first conversion is reloaded as unsigned before the next multiply. Preserve both conversions and check below-ground and out-of-range cases. The scene caller passes the queried height, 1 and 256 directly.

001E3A00 stores the controller at 004CF110, plane at 004CED04, size scale at 004CED08 and alpha multiplier at 004CED00. For each record, 001E3380 performs the following work.

1. Compose each current global joint matrix at controller +3C with the transform at +40. Read XY translation and use the common Z plane. The skinned vertex palette at +38 has a different purpose.
2. Compute size S = byte[3] × size scale × 0.02. The file describes centimeters. Preserve the literal 0.02 and the corner construction when converting units.
3. For distinct XY points, normalize the direction. Move half of max(distance, S) either side of the midpoint along that axis. Extend each end by 0.707 × S and offset both sides by the same amount perpendicular to it. For identical XY, emit a diamond using the four axis offsets of magnitude S.
4. RGB is white. The packed alpha byte is ((byte[2] × multiplier) >> 8) AND FF. At multiplier 256 it preserves the authored byte. The seven call sites to 00065FA0 comprise three per branch plus a shared fourth emission. UV order is (0,1), (0,0), (1,1), (1,0) before the inline cursor permutation.

The batch requests alpha test GREATER (0204) with reference 4, blend preset zero, depth test on, depth writes off and culling off. 00178DF0 can adjust blend and alpha state from the wrapper. 001EC1C0 selects the +74 texture header or fallback with cache checks. Capture the resulting state at draw. The identity world and unit scale suit the already transformed vertices.

The call at 001E3AD5 requests inline mode 8, four vertices per record and layout 0C. The layout reaches 001C21C0 with mask 4 set, selecting pixel record +24 (index 3). The actor subsequently enables depth writes and selects blend preset zero at 0006FF00. The scene caller disables blending and resets its active wrapper. Check the state inherited by the next draw on each route.

## Generated pixel programs and reflections

001EEB94 calls 0020F600 with manager 005247AC. It allocates 2800 hex bytes of storage and a table of eleven 12-byte records. The initializer builds index 0 from register c0 with fog and opaque alpha, then index 1 from vertex color including alpha. Indices 2 through 9 use direct calls and index 10 uses the final jump at 0020F6D3. The [function index](SHADOW_FUNCTIONS.md) describes each generated operation.

0020F070 assembles the source from 0050B350, copies the output into manager storage and stores the definition at record +0. The value at +4 is now identified. 0020EF90 returns the start address of a 63-word packet template. The store at 0020F10C writes that address as the [pixel cache key](PIXEL_STATE.md). 0020F140 compares it but passes the definition from +0 to SetPixelShaderProgram. The template includes the 0288 group unconditionally. The D3D bind can emit 60 or 63 words. Trace actual submissions before equating a template with GPU traffic.

| Texture outputs 0–3, decimal selectors | Pixel index | XRND programs | Submesh assignments | Source |
|---|---:|---:|---:|---|
| 1, 0, 0, 0 | 3 | 6,899 | 78,965 | UV0, base times vertex color |
| 1, 1, 0, 0 | 7 | 20 | 2,063 | UV0 and UV1, two-texture product |
| 1, 2, 0, 0 | 7 | 1 | 1 | UV0 repeated on output 1 |
| 1, 14, 0, 0 | 8 | 1,458 | 2,251 | UV0 and normal-derived coordinates |

The [lighting constants](LIGHTING.md) feed selector E through dot products with c76/c77. Pixel 8 at 0020F480 adds stage one weighted by **one minus base alpha** to the vertex-modulated base, applies fog and outputs alpha one. Eight vertex keys use this combination. Keep base alpha available even on opaque materials. A texture replacement that discards it can alter highlights.

2,246 assignments have one local stage-one command and a unique candidate in TXTR under the [material name rules](MATERIALS.md). Of those, 1,674 name skygold_R.rm and 460 name skygold_R. All five remaining assignments have no local opcode 01 on either stage. Their preceding group A entries do request two textures.

| Archive key | Group A indices, zero based | Preceding stage one in file order |
|---|---|---|
| 2DDAC93C | 56 | skygold_R.rm |
| 3C68F992 | 18, 24 | skyblue_R.rm |
| 015E15D4 | 20, 27 | skyblue_R.rm |

These are file neighbors. Use visibility masks and the [queue trace](RENDER_QUEUE.md) to test whether those predecessors execute and state survives. The file association alone cannot establish effective bindings.

## Projection and target switches

0020DE20 selectors 3 and 4 can generate four UV dot products including W, using the matching UV stream or UV0. Neither selector occurs in the 8,378 surveyed programs. None contains command 07. At 001EF29A that command can call SetTransform with index +4 and matrix +8 when context +D00 mask 2 is set. Otherwise it transposes the matrix and uploads 16 words at byte +3 plus 60 hex. Six other direct SetTransform calls supply index 0 and two supply 1. The remaining generic wrapper at 001EE230 has no identified direct caller.

The [fixed-function path](TEXTURE_STATE.md) separately interprets projected bit 8 of stage slot 21 for texture matrices. Assembly of pixel index 10 also shows support for a dependent texture lookup. Neither establishes a projected shadow or a second camera pass in the observed materials.

| SetRenderTarget call sites in .text | Role and limits |
|---|---|
| 001CCA8A | Two-argument forwarding wrapper at 001CCA80. No direct caller identified. |
| 001CD481, 001CD5A1 | [sys_Update](FRAMEBUFFERS.md) checks 004E2891 twice. Restore cached targets, copy from 004E22FC, draw the pre-swap quad, then later bind 004E22FC with cached depth. Flag writer unresolved. |
| 001CD60E, 001CD897 | 001CD5F0 binds color at 004E2304 with depth from 004E2300. Set 320 × 240, sample the depth alias 004E22C0 via an inline quad, then restore 004E22FC and 004E2300 and clear with mask 6. |
| 001CD97F | 001CD960 restores cached color and depth, sets 640 × 480 and can sample header 004E22D4 on an inline quad. |
| 00209662, 00209691, 002096AF | 00209620 selects cached or level-zero surfaces. Selector 2 replaces color and retains current depth. Selectors 4 and 8 replace depth with null color argument, preserving color. Verify the release at 00209641 against object +14. |

001CD5F0 and 001CD960 both exit early if 003805C0 is nonzero. The on-disk word is 1. This gate is independent of 004E2891. No direct .text call, tail jump or literal pointer was found for either entry or 00209620. Trace writes, indirect entry and resource generations. None of the nine sites establishes a live mirror or a light-space depth pass. A new image from a second camera would need its own transform history and a later sample of that target.

## PC comparison

In [d3d_program.cpp](../src/d3d_program.cpp), the texture key shadow marks a blob draw. The draw can be skipped when d3d_shadows_on() succeeds. The port records eligible geometry, then [d3d_render.cpp](../src/d3d_render.cpp) calls d3d_shadow_apply on entry to 3D effects. [d3d_shadow.cpp](../src/d3d_shadow.cpp) implements the optional light-space depth replay and screen pass. [shader_translate.cpp](../src/shader_translate.cpp) can add view-dependent Fresnel weighting to the environment sample. Capture these options separately from the original baseline.

SH01–SH10 in the [runtime register](RUNTIME_TESTS.md) cover the unresolved cases. This pass installed no hooks and made no renderer or asset changes.
