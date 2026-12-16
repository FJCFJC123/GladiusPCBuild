# Scene lighting, shader constants and fog

Static findings for original Xbox build 5558. Addresses, offsets, masks and GPU methods are hexadecimal. Counts, shader register numbers and scene values are decimal. See [LF01 through LF12](RUNTIME_TESTS.md) for runtime verification and the [Ghidra index](LIGHTING_FUNCTIONS.md) for individual routines.

## What an asset upgrade must preserve

* Keep the scene scale, light list order and per-light volume switches. A switch determines whether a light receives a local color blend. A black directional light still occupies a slot.
* Keep the lighting sample joint, world transform and geometry normals. A character can change tint as it crosses a plane even with identical textures and shaders.
* Preserve the packed vertex key and geometry budget bytes with the material. Lighting, environment coordinates and fog depend on different parts of that key. Capture generated shader text or hashes and the values actually bound at each draw.

## From scene tokens to the active light list

0019F4B0 uses the token table at 0037FB08. The switch at 0019F8C3 dispatches LIGHTS to 0019F996, FOG to 0019FA03, SCALE to 0019F8DF and LIGHTINGVOLUMES to 0019FD30. The object tables resolve parser and apply methods that have no direct calls.

| Scene component | Constructor | Table | Parse slot +14 | Apply slot +30 |
|---|---|---|---|---|
| Lights | 0019A4B0 | 00355A60 | 00196600 | 0019A890 |
| Fog | 0019A160 | 00355A20 | 0019A2B0 | 0019A410 |
| Lighting volumes | 0019B5B0 | 00355860 | 0019B6B0 | Query through scene +2C |

0019A4B0 links four 68-byte records, ambient at +14 followed by directionals at +58, +9C and +E0. The head is +14C. The parser reads RGB triples normalized by 255 and up to three PARALLEL pairs in turns. It multiplies the pair by 2π before 00188630. A zero aggregate color enters a fallback branch. VOLUMETRIC flags at +124 through +130 correspond to the list in order. At application, +15C gates lighting and +154 can offset the directional angles. A separate list at 00418808 also reaches the builder through 001ECFB0.

001ED7C0 refreshes the view from camera +B0. It processes up to eight records with flag 2 at +38. Input type +3C selects the output descriptor. The normal scene emits one ambient mask 01 followed by three directional masks 12. Their pointers go to 004E2848, with descriptor storage at 004E1140 and stride 110. The base count and next free pointer are at 004E1128 and 004E112C.

### Volume data and tint

The LGM reader at 0019B6B0 and scene registration at 0019D370 were checked in raw XBE disassembly and bookmarked. Ghidra had no function definitions at those entries. The reader appends .lgm and tries 001E66F0 then 001AE670. It checks version 1 at 0019B7D7 and reads count at file +4.

| LGM location | Meaning |
|---|---|
| File +8 | Array of 44-byte records, in lookup order |
| Record +00 | Four floats consumed as a color by 00199E40 via 000F1F10 |
| Record +10 | XYZ reference point, also used by 00196E00 for debug display. +1C remains unassigned |
| Record +20 | Plane count N |
| Record +24 and +28 | Serialized words replaced at load with pointers to the planes and signed weights |
| After all records | For each record in order, N float4 planes followed by N float weights |

001957D0 rejects a point P when any plane gives `(dot(normal, P) - plane.w) * weight < 0`. Equality passes. 00196F80 returns the first containing volume. Reordering overlapping volumes can change the result. The loader calls 001FB600 per plane, a return-only routine in this image.

The animated draw at 0019CF40 samples a joint translation from controller +3C and transforms it by +40. If the joint index at [controller +24]+6 is zero, the fallback is world translation with 0.5 added to Z by the caller. This sample can differ from the [culling center](VISIBILITY.md).

At 0019D034 the blend state starts at object +14. 00199E40 compares the hit to blend state +14. It keeps separate values for color interpolation (+0C) and influence (+10). The caller supplies zero or five times frame delta. On a changed hit the previous output becomes the source and interpolation resets. A hit increases influence toward one, a miss decreases it toward zero. The byte blender at 00195620 shifts each weighted term separately before addition. The comparison field's writer remains open. At 0019D03B the four switches control flag 1 in the light list. 001EDCE0 publishes packed color and influence, then rebuilds the list.

### Effects and local lights

001B5370 writes animated RGB, direction and weight in a table at 00380D10 with stride 24. 001B8D84 clears weight during teardown. The scene builder can blend ambient with the first entry and blend directional data via 004E1138. It increments this index by two while below four. Record the starting value and reset site. The incoming direction is negated before blending and the result negated for storage.

001ED260 selects zero lights when disabled. Otherwise it updates the first color and can append up to two local descriptors in list order. It compares distance from the supplied center with node +20 using a strict less-than test. Hits use mask 2A. **Local-light production is unresolved.** On the type 2 construction branch, 001ED83C accesses [EBX] after EBX was cleared at 001ED7C5. The verified scene constructor creates only types 0 and 1. The allocation at 001ED622 and the consumer at 001ED2E4 both reference 004E1134. This does not establish that the type 2 branch supplies valid nodes in play. Check reachability and count lifetime before modeling this path.

Immediate indexed draws at 00211136 and [queue type 2](RENDER_QUEUE.md) at 0021A89D use 001ED200 instead. It selects one ambient descriptor from 004E19C0 and uses the separate RGBA at 004E1AE0. Queue type 1 calls 001ED260 at 0021A94A with a null center. Queue type numbers and light types are independent.

## From descriptors to vertex programs

001ED200 and 001ED260 jump to 0021AB10. For each light it packs the low seven bits of descriptor +10 at bit position 7 times its list index in context +D88/+D8C. Fields starting at descriptor +18 are float4 vectors. A set bit consumes one vector, in bit order.

| Bit mask | Field | Treatment |
|---|---|---|
| 01, 02, 04 | Ambient, diffuse, specular | Copy selected color vectors |
| 08 | Position | Reserve slot, then multiply all four components by context +40 |
| 10 | Direction | Reserve slot, then multiply XYZ by the upper 3×3 at +40 |
| 20, 40 | Distance and cone terms | Copy selected parameters. Generated source includes attenuation and range tests |

At 0020CE00, specular work requires mask 04 and at least one of 08 and 10. Only the point path can reuse geometry via the low two bits at 0020CE91. The spot path calls 0020BD60 at 0020CE63 before the power calculation.

The transformed draw prepares inverse world at context +40 at 001EF424 before optional scale adjustment. 0021AC50 fills reserved vectors and writes the next logical constant index into the first vector's W per light. 001EEC90 uses shader +110 as the base and +114 as the capacity. The +11D path uploads at most that many vectors from context +324 when dirty. On a base change 001EED24 sets hardware address BB, logical c91, with the base in W. Check the conditional first-vector rewrite at 001EEEDD. The separate +11E path packs first-light fields 3, 4 and 6 when present into +724.

0020E650 initializes variant zero. 0020AA00 adds four standard keys and alternate key 13. 0020DA50 compares both words. On a miss the [vertex selector](VERTEX_PROGRAMS.md) can splice light fragments. 0020B300 and 0020B3F0 limit complete groups by vector and instruction budgets during source generation.

| Normal variant | Packed key | Vectors before budget limits |
|---|---|---:|
| 0 | 0 | 0 |
| 1 | 1 | 1 |
| 2 | 901 | 3 |
| 3 | 48901 | 5 |
| 4 | 2448901 | 7 |

For the surveyed material keys, the base is **c39** and capacity is **25 vectors**. A full standard scene predicts c39 ambient, c40/c41 first diffuse and direction, c42/c43 second and c44/c45 third. The expected W links are 40, 42, 44 and 46. Confirm each at upload and at draw. Per-frame usage remains open.

## Environment coordinates and fog

001EF438 multiplies world by view. 001EE100 packs the first two columns as half-scaled XYZ with W = 0.5 and keeps the full third column. The upload at 001EF508 starts at hardware A8, logical c72, for 48 words covering world, packed world-view and world-view-projection. The environment and fog vectors are prepared before optional scaling at 001EF4BF. For texture selector E, the generated dot products at 0020E2F3 and 0020E301 use the lighting normal and c76/c77. At 0020ECEC, keys with low nibble other than 1 generate fog from the negative input position dotted with c78.

Scene COLOR and BACKCOL are separate packed values at +14 and +18. STARTSTOP integers are multiplied by the current SCALE at 0037FAFC. 0019A410 uses COLOR. 001BDA90 substitutes 1 and 300 for a non-increasing range. Display setup through 00225780 maps selector values 0 through 3 to mode 3. The scene range setter changes the endpoints independently. 002A5610 swaps red and blue for method 02A8 and preserves original ARGB in the state mirror.

Dirty mask 2000 reaches 002B62D0. With fog enabled, 02A0 and 02A4 select coordinate generation and enable, 029C carries the mode and 09C0 receives bias, scale and zero. With fog off, 02A4 receives zero. Final combiner writes at 0288 depend on pixel program state and specular enable.

| Table mode | GPU mode | Bias and scale sent by build 5558 |
|---|---|---|
| 0 | 2601 | 1 and 1, generation zero |
| 3 | 2601 | 1 + end × r and −r, with r = 1 / (end − start). Equal endpoints use the value at 002C44D0, initially 8192 |
| 1 | 0800 | 1.5 and density × approximately −0.09016807 |
| Other nonzero | 0801 | 1.5 and density × approximately −0.21233003 |

The scene fallback occurs upstream of the equal-endpoint SDK branch. Packet parameters alone do not prove final pixel output.

### World map

000F9427 supplies the path to Config/WorldMapTimeSettings.tok, hash 7B4CDCBA. 000F5120 uses a different token table at 0037E278. It maps DuskDawn to morning. Each of the twelve combinations uses a 32-byte row indexed by cloud + 4 × time bucket. Offsets relative to the object plus row displacement are +E4 scene color, +E8/+EC fog range, +F0 fog color and +F4 through +100 light colors. 000F57A0 prepares two samples for a transition. 000F1A70 folds time bucket 3 to zero. The DuskDawn/Clear entry uses COLOR, while eleven other entries use FOGCOLOR. The table at 0037E2A0 names FOGCOLOR. Trace token handling and the resulting +F0 before drawing conclusions.

## PC comparison

[shader_translate.cpp](../src/shader_translate.cpp) recognizes matching generated fog instructions and substitutes clip W. Its linear formula uses the same bias convention for ordinary ranges, with a denominator floor. Use the addresses above for build 5558. The fog addresses in the translator comments differ. [d3d_render.cpp](../src/d3d_render.cpp) mirrors the red/blue swap. [d3d_program.cpp](../src/d3d_program.cpp) reads the mode and endpoints from render-state slots 92 through 96. Include slot 97 in original captures because it affects coordinate generation.

PC lighting recognition inspects emitted source. Per-pixel lighting, sunlight relighting and the four effect lights derived from prior-frame particles are additional PC paths. Record their settings and compare with a vertex-lighting baseline. Keep these separate from original effect overrides, local lights and the SDK's fixed-function lazy light handler.

## Reproduce

```powershell
python -B tools/audit_lighting.py ../Protius/default.xbe --bec ../Protius/gladius.bec
```

Omit --bec for XBE checks alone. The script checks the build hash, 143 calls, four tail jumps, 55 immediates, 24 operations, constants, tokens, virtual slots and dispatch tables. Local CSV reports under build/graphics-audit contain derived data.

* **scene_lighting.csv** covers 637 version-14 single-scene entries with both fog and lights. All specify scale 1, one ambient and three directional records. Four have black RGB on all three directionals. None trigger the aggregate-zero color fallback. Volume switches in list order are 0110 on 611 scenes, 0111 on 20, 1111 on four and 1110 on two. There are 52 distinct input ranges. Four entries use 1,1 and predict the scene fallback.
* **light_volumes.csv** covers 338 resolved references to 28 unique LGM files. The independent size and version scan found the same 28 candidates. All 549 reference points passed their corresponding plane tests, 6,257 in total, with nonzero weights. The largest absolute difference between signed distance at the reference point and stored weight was below 0.0000008 in the Python calculation. This is a layout check using double precision.
* Header paths matched 611 of 637 scene keys. Resolve by key first. Scene BCEA28C1 has a matching header but references ChannellersTemple_lightvolumes under roanortemple. Candidate FFBFE69D is absent. Check actual loader resolution and any fallback. No replacement mapping is assumed.
* **light_programs.csv** groups [material assignments](MATERIALS.md) by original key and budget. All 18 combinations take the fog source branch. Of 83,280 assignments, 9,316 have color selectors 2/0 and 73,964 have 3/0. Selector 3 multiplies by vertex color. Texture selector E occurs 2,251 times on output 1. Draw counts remain open.
