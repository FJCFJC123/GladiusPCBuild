# XRND materials, texture slots and shader assignment

Static analysis of default.xbe build 5558 and the [Xbox archive surveyed for texture upload](TEXTURE_UPLOAD.md). Addresses, offsets and opcodes are hexadecimal. Counts and slot indices are decimal.

A material can be shared across submeshes and copied into an instance. A texture command can retain the same XRND object while the active table changes. For an asset upgrade, preserve the original submesh, material and program identities and capture the actual texture and shader state at each draw.

See [material construction and shader inputs](MATERIAL_BRIDGE.md) for the model and texture file lifetimes, vertex key to stream comparison, Protius texture order and the variant-name experiment.

## Model setup and instance copies

1. 001E44E0 publishes the object's +18 texture table and +14 count to 004CF130 and 004CF12C. It calls 00219C40 at 001E45D9. Header +8 bit 2 marks a relocated XRND. Repeated visits set bit 4, return the existing geometry and write FFFFFFFF to the optional output. The first visit computes the body base from header +4 and calls 00219910.
2. Geometry block +2C has two lists. Geometry +1C/+20/+24 and +28/+2C/+30 hold counts and parallel submesh/material pointer arrays. These refer to blocks +30 and +48 respectively, whose elements target +34 and +4C. Pair entries by index within each list. Both lists reach 00219700 at 00219AF7 and 00219B8E.
3. Material +4 counts passes and +8 begins the program references into block +50. The resolver tracks visited programs before fixing up program +14 against command block +64. Commands advance by byte +1 and end at opcode zero. Capture original offsets before these writes.
4. 0021A140 creates a 0x170-byte instance with geometry at +10 and material arrays at +18/+1C. 00218E40 measures the copy and 00218FD0 populates it. The caller at 001E464E passes -1 for the selection count. This copies each distinct program and command stream once per invocation. Repeated source pointers reuse that copy. See [material tint and inherited draw state](TINTS.md) for the instruction checks.
5. 001E42D0 can reorder instance texture slots. 001E4430 uses 00218D50 to enumerate distinct instance program pointers and creates 76-byte state records. When opcode 02 follows the four-byte prefix, record +48 points to it and +40 receives program +10.

## Texture identity from lookup to draw

002193A0 fixes the +10 name and +14 header of each 64-byte texture object in block +70. At 00219657 it calls 0020B0C0. Name preparation at 0017A110 normalizes separators, extracts the filename, uppercases and removes .TGA occurrences. 001DB420 accepts a leading star in the second argument or compares lowercase names after removing six-character spans starting with _var. The archive audit approximates these operations on ASCII names. Runtime comparisons use wrapper records, which can differ from the file's TXTR list.

The first match stores the runtime table index at texture +C, clears +4, sets +14 to the matched record's embedded header (+74) and copies allocation dimensions +9C/+9E to +28/+2C. A miss clears +4 and +14. It does not clear +C. For fewer than 256 XRND textures, 001E42D0 matches again using +C as destination, skips an identity permutation and otherwise copies reordered pointers back with null for missing mappings.

Opcode 01 subtype zero resolves command +8 to an XRND texture object. Subtype 2 instead resolves a name and was absent from the surveyed programs. At 001EEF6C, 0020A9E0 prefers object +4 or reads the current table at index +C. Object routing and scissored drawing can replace 004CF130. For a live wrapper the engine uses +B bits 0 and 1 for U/V addressing and follows +10 to the texture record, then +74 to its header. Missing command input or a null lookup selects context +CE4. See [texture binding](TEXTURE_STATE.md) for switch suppression.

**NO_TEXTURE requires a trace.** All 1,064 such commands target stage zero and have raw slot zero. A failed name match alone cannot prove that +CE4 is selected. Check remapping, overrides, current slot zero and cached header together. The one duplicate match is archive key 06FEE041, chunk index 7, TXTR indices 18 and 20, both flag.tga.

## Shader construction and submission

00219700 processes opcode 09 before drawing. A vertex key with mask 70000 nonzero sets 00565FE4. At 0021983A the key at +4 passes through 0020EF40. Geometry +60 bit zero selects lookup or generation using bytes +61, +63, +62 in that order. With that bit clear the word passes through. At 00219848 the pixel index at +8 becomes [005247B0] + 12 decimal × index.

0020E810 searches a linked cache using the packed key. On a miss the budget check compares three times byte +61 plus byte +63 plus four times byte +62 against 164. The source builder uses color selectors at bit positions 4 and 7 (three bits each), and texture-coordinate selectors at 10, 15, 20 and 25 (five bits each). 0020B9D0 emits a preamble. 0020DE20 and 0020DCE0 generate texture and color output code and can call 0020B6C0 for attribute layout. 0020B880 calls XGAssembleShader at 0020B8CC, copies assembled bytes and advances the manager cursor.

At 001EEF54 opcode 09 enters 001EEC90. Vertex selection at 001EEEEC can [splice a variant](VERTEX_PROGRAMS.md). Flag 4 gates the [pixel program](PIXEL_STATE.md) cache check at 001EEF00. Original keys, resolved pointers and actual device changes are separate observations.

In the fog batch path a program change can apply trailing state at 002111E9 and enter the command interpreter at 002111FD. The direct indexed draw at 00211215 also runs for a repeated program. A command list without 08 can still supply draw state. The transformed batch path can execute embedded draws and apply trailing state at 001EF749. Which route consumes each program remains open.

## Archive results

The survey covers 1,832 VERS/XRND blocks with one geometry each. Every submesh appeared once in the paired lists and each referenced material had one pass. Counts below distinguish submesh assignments from distinct program offsets within each XRND.

| Measurement | Result |
|---|---|
| Assignments | 80,056 in A and 3,224 in B, totaling 83,280 |
| Distinct programs | 8,378, each with one opcode 09 and flags 05 |
| Vertex selection | 18 packed keys and 18 distinct key/geometry-byte combinations. All geometries enable lookup or generation. |
| Pixel table index | 3 on 6,899 programs, 7 on 21 and 8 on 1,458 |
| Embedded draw | 6,966 programs include 08. The other 1,412 account for 69,422 assignments. |
| Texture commands | 8,209 on stage zero and 1,474 on stage one |
| Candidate TXTR matches | 8,618 unique, one duplicate and 1,064 NO_TEXTURE placeholders |

Run `python -B tools/audit_materials.py ../Protius/default.xbe --bec ../Protius/gladius.bec`. Without --bec it verifies 45 calls, five address operands and two name literals. Archive checks assume the surveyed single-geometry, single-pass layout. Under build/graphics-audit, join material_pairs.csv, material_programs.csv and material_bindings.csv on key, chunk and program. CSV offsets and indices are decimal. Archive keys, packed vertex words, raw geometry bytes and opcode sequences are hexadecimal. [MA01–MA06](RUNTIME_TESTS.md) cover remaining runtime questions.
