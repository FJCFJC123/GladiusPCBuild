# Skeletal pose and palette submission

Build 5558 default.xbe and the [surveyed Xbox archive](TEXTURE_UPLOAD.md). Addresses, offsets, masks and packet words are hexadecimal. Sizes, counts and indices are decimal. Evidence combines instruction review, the existing tools/xchar.py reader and a scan of each VERS/XRND entry. No animation was played during this pass.

## Asset findings

439 of 1,832 XRND blocks have SKEL, geometry +18 bit 0 and block +44 together. They contain 22,269 joints and 11,491 skinned submeshes. The remaining 1,393 lack all three indicators. A 28-byte stride by itself cannot identify skinning.

| Observation | Survey |
|---|---:|
| Models with 28 + 6 byte streams | 199 |
| Models with 32 + 6 byte streams | 240 |
| Vertices with one nonzero weight | 1,221,076 |
| Vertices with two nonzero weights | 575,689 |
| Vertices with three nonzero weights | 79,935 |
| Largest skeleton | 196 joints |
| Palette size range | 1–45 joints |

Stream zero ends with three weight bytes and one additional byte. Its linked stream contains three signed 16-bit references per vertex. Each nonzero weight has a nonnegative reference divisible by three. Dividing by three indexes the current submesh palette. Each zero weight has reference −1. All 1,876,700 weight triples sum to 255. All vertices were referenced. No index appeared in two different submeshes of the same model, so behavior for a shared vertex across distinct palettes remains untested.

Submesh +2C points into block +44. A count byte precedes the joint IDs. All IDs fit their skeleton. The 45-slot maximum matches the available three-register groups in the observed palette range. It is an observed maximum, not a proven hardware limit.

## Bind pose and runtime pose

001E4540 passes model asset +28 records, +78 count and +90 names to 001A6F60. Each 32-byte SKEL record contains position at +0 and quaternion at +C. Byte +1D selects the joint and +1F the parent. In this archive +1E duplicates the index, root zero parents itself and all other parents precede children. Byte +1C is variable. Values 0, 1 and 2 occur 406, 1,010 and 20,853 times respectively. Do not hardcode 2 from the reader's introductory comment.

Runtime joint records are 192 bytes each. The skeleton stores their base at +0, count at +4 and culling joint at +6. At 001E468E the engine uses a configured culljoint or bodyPelvis. Names are resolved by 001A17D0.

| Joint offset | Role |
|---|---|
| +0/+1, +4 | Joint ID, parent ID and runtime transform flags |
| +8/+C | First child and next sibling |
| +10/+20 | Bind rotation and translation |
| +30/+70 | Rigid inverse bind and composed bind matrices |
| +B4 | Pointer into sequential names |

Using row-vector notation, 00187A40 constructs a rotation, the engine supplies translation and 00173527 composes local × parent. The root or a joint with flag 8 uses identity at 0037F920. The inverse bind uses rotation transpose and transformed negative translation. Compare with the exporter after accounting for its coordinate conversion and matrix convention.

001A22E0 obtains the model skeleton at +30 and stores it at controller +24. It allocates two 64-byte-per-joint arrays and calls virtual slot +20. Their contents serve different purposes.

1. 001A82C0 invokes virtual +24 and advances active tracks via 001A81D0. Controller +60 scales the time step. A bounds check can return before sampling. Record both the animation clock and the last matrix update.
2. 001A6E30 initializes four scratch cursors, then walks controller +2C via track +10. 001A6D10 dispatches rotation, translation and other channels according to descriptor counts. 001A4ED0 handles float rotations. 001A5150 uses 001A16B0 to decode signed ten-bit fields at shifts 22, 12 and 2 scaled by 1/511. Low bits select the omitted quaternion component, reconstructed as the positive square root of the clamped remainder. 001A0CB0 corrects negative dot products and uses sine interpolation or near-aligned linear coefficients. 001A5380 samples scaled short translations.
3. Between virtual +28 and +2C, 001A4510 blends local rotations at 0049FF00 and translations at 004A0F00 with bind-pose fallback. Additional translation edits can occur before 001A4D20. Optional selection masks skip a joint when the joint mask OR current selection equals FFFFFFFF. Joint flags 4 and 2 bypass sampled rotation and translation respectively.
4. 001A4D20 writes **current global pose** at controller +3C. At 001A4E97, 001CCEB0 writes **transposed inverse bind × current pose** at controller +38, meaning transpose(inverseBind × currentGlobal). Neutral pose should give identity for updated joints under a matching rigid bind. This prediction needs a live check.

## From joint matrices to shader inputs

001FC2D4 reads the +38 array from model +34. Without that controller the alternate pointer is 004F89F0. 001FC2EC stores the address of a temporary pointer at instance +160 for immediate submission. 001EF557 dereferences it on the skinned path and initializes a local 256-byte cache to FF. Preserve the matrix contents during capture because the temporary address is stack-local.

After the submesh +30 mask test and stream binds, 001EF60E reads the palette. The reservation is 15 words per slot. Counts of nine or more reach BeginStateBig at 001EF650, covering 4,384 submesh records if visited. Actual output depends on draw order and the cache.

- At 001EF668 a repeated joint at the same palette slot skips the write. The load index still advances by three at 001EF6AC.
- A changed slot emits 00041EA4, the slot index times three, then 00300B80 and twelve floats from the first 48 bytes of the joint's 64-byte skin matrix. src/d3d_program.cpp handles methods 1EA4 and 0B80 in its constant window.
- 0020C010 generates position and skinning source from the low nibble of the [material vertex key](MATERIALS.md). For selector 4, attribute 8 takes six bytes from stream 1 and attribute 9 takes three weight bytes from stream 0. Relative constant offsets start at −96, −95 and −94. Position and optional normal paths use the selected contributions.

| Selector | Highest occupied weight lane, one-based | Submeshes |
|---|---:|---:|
| 2 | 1 | 3,444 |
| 3 | 2 | 3,709 |
| 4 | 3 | 4,338 |

All 11,491 assignments agree with this mapping. The generator includes selector 5 for four influences but none of these records exercise it. For replacement meshes check the local palette, reference scaling, stream layout and shader selector together. An added influence can change the selector even when stride stays fixed.

## Named joints and equipment

000540B0 chooses equipment assets and mount names. 00053E60 stores the name and appends a successful record. 00016180 separately resolves mpHelmet through 00015890 using the controller at object +8C. It transforms a joint translation using object +C8 and +CC, corresponding to controller +3C and +40. This demonstrates a world-point query. The final equipment draw transform and update order remain open. 001A4380 separately uses the mpCamera joint. The archive has 177 rigs naming mpHelmet, 177 naming mpCamera and 151 naming mpShield.

## Reproduction

Run `python -B tools/audit_skinning.py ../Protius/default.xbe --bec ../Protius/gladius.bec`. Without --bec the tool checks 54 calls, 33 immediate operands, the quaternion scale and identity matrix. The archive pass assumes the surveyed two-stream, single-pass layout. It writes build/graphics-audit/skin_palettes.csv. Join to material_pairs.csv using archive key, chunk and the submesh index multiplied by 56 for the material report's byte offset. The words column is a reservation estimate. See [SK01–SK07](RUNTIME_TESTS.md) for live verification.
