# Vertex programs in the Xbox renderer

This is a static map for the build 5558 executable identified in [the graphics audit](GRAPHICS_AUDIT.md). The [call checker](../tools/check_renderer_calls.py) verifies 26 shader call destinations in addition to the 17 submission checks. It does not execute the game.

## Trace an object draw

1. State record 09 reaches `Renderer_ApplyShaderRecord` (001EEC90) at 001EEF54. It updates constants, then calls `Renderer_SelectOrSpliceVertexProgram` (0020E360) at 001EEEEC with ECX = 005239F0. Flag 4 also invokes `Renderer_BindPixelProgramIfChanged` (0020F140) with ECX = 005247AC.
2. The vertex selector can choose an existing variant through `Renderer_BindVertexProgramVariant` (0020D960) or build a list of fragments at context +0xD30. Selection depends on object flags and the current state. Variant zero is one fallback.
3. On the splice path, the selector compares the accumulated program cost with context +0xDB0 and a second total with object +0x114. It can return before loading if the first addition exceeds a limit. Track these exits when checking which program remains active.
4. The call at 0020E609 combines the fragments into the buffer referenced by object +0x128. The caller loads program address zero at 0020E617 and selects it at 0020E62C using the format at object +4. The cached variant becomes -1.
5. The pixel path compares the record's second word against a cached key. On change it passes the first word to D3DDevice_SetPixelShaderProgram through the tail jump at 0020F153.

### Why a load and a selection need separate observations

The vertex context caches the object at +0x0C and variant at +0x10. Its program pointer comes from the first word of a 12-byte entry in the table referenced by object +0x124.

| Change | XBE behavior at 0020D960 |
| --- | --- |
| New object | Load at 0020D985 and select at 0020D990 |
| Same object, new variant | Load at 0020D9E0 and return at 0020D9FD without a selection |
| Same object and variant | Keep the cached binding |

The list lookup at 0020DA00 is a separate routine after the return. Its load and selection at 0020DA30 and 0020DA3B are outside the variant-only path.

## Address space and packet evidence

`Renderer_InitializeProgramSlotsAndState` (0020AC50) starts at 135 and subtracts three program lengths in turn. It stores the resulting addresses at 0050AF3C, 0050AF40 and 0050AF44. At 0020AEF0 the lowest address is stored at 005247A0. This equals 005239F0 + 0xDB0, the splice budget read at 0020E507. A local PC frame-zero trace logged loads at 125, 121 and 118 and selections at 121. These observations do not establish fixed slot numbers for all runs.

| Routine | Observed layout or action |
| --- | --- |
| LoadVertexShaderProgram, 002A7800 | Read a 16-bit count at input +2. Multiply by four to obtain the DWORD count. When device flags at +8 have bit 0x10 clear, mirror the payload at device +0x1098 + 16 × address. Emit 0x1E9C and pass input +4 to the program packet writer. |
| SelectVertexShaderDirect, 002A6D20 | Copy a non-null 256-byte format to 002C7BD4 and pass a tagged handle to 002A7870. Null bypasses the copy. |
| SelectVertexShader, 002A7870 | For a nonzero handle update device +0x790 and +0x794 and mark state dirty. Both paths emit 0x1EA0 and store the start address at +0x798. |
| D3D_InitializeVertexShaderFromFvf, 002A6AB0 | Fixed-function branch from 002A7C1D. Initialize 16 attribute formats at 16-byte intervals and derive their layout from the FVF. |
| D3D_ParseDeclarationConstants, 002A6F20 | Size or emit declaration constants. Header 0x1EA4 selects the destination. Method 0x0B80 carries up to eight vectors per chunk. |
| D3D_ShadowVertexShaderState, 002A6C00 | Follow shader packets from object +0x114 until the zero terminator. Mirror program words and constants separately. This is a CPU copy, unrelated to shadow rendering. |

## Two open compatibility questions

**Variant reload.** [d3d_shader.cpp](../src/d3d_shader.cpp) writes the source hash into the addressed slot on a tagged load. Selection resolves the slot to the current shader ID. [d3d_program.cpp](../src/d3d_program.cpp) uses that ID at draw time. Check whether a variant-only change reaches a draw with a different slot hash but the previous shader ID. A later selection or identical variants could make this harmless.

**Spliced programs.** The call at 0020E609 passes zero as the sixth argument. At 002F0EB2 the splice routine skips its optimizer path for zero. It copies the fragment payloads in order and updates the end bits. The optional path calls `XG_ConvertPackedDWordsToUCode` (002EA4B5) and `XG_OptimizeVertexShader` (002F0086). Both targets agree with the library relocation evidence.

The port's [xg_shader.cpp](../src/xg_shader.cpp) writes a tag at +4 and a source hash at +8. Its lookup reads those two fields. If tagged fragments pass through the original non-optimizing splice, different suffixes following the same first fragment could resolve to one shader ID. Compare the full sequence of fragment identities, output identity and selected shader for two draws with different suffixes. Confirm that this path is reached and that the source fragments actually differ.

The available local traces did not show address-zero loads or selections. Neither hypothesis is a confirmed rendering defect. No runtime behavior was changed.
