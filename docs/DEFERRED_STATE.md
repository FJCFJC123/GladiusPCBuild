# Deferred D3D state on Xbox

Follow-up to [the graphics audit](GRAPHICS_AUDIT.md). Addresses refer to the unmodified build 5558 XBE. The evidence comes from instructions, call sites, state tables and a local comparison with build 5849 libraries. No replacement code is installed.

See [pixel programs and combiners](PIXEL_STATE.md) for the operation tables, constant destinations and bump replay across shader changes.

## The order matters

Writing a render state can update cached values and set dirty bits without submitting a packet. Four paths call the shared dispatcher at `002B71B0`.

| Caller | Call site | Condition |
| --- | --- | --- |
| Swap state setup | 002AC92B | After render and texture stage setup |
| D3DDevice_Begin | 002ADEA7 | Before the initial primitive packet |
| Vertex buffer path | 002B7253 | Tests the original dirty word against 3FFFFF8F, clears bits 0x50 in memory before dispatch |
| User memory path | 002B73E2 | Tests the same mask, reloads the dirty word after dispatch |

The dispatcher snapshots the dirty word at 002C51C8. The combiner routine can replace that snapshot with its return value. Later conditions therefore depend on the result of earlier work. The final write to 002C51C8 preserves only bits selected by C0000070. Track all three values when comparing frames.

| Mask | Call site | Destination | Role | Different / compared bytes |
| --- | --- | --- | --- | ---: |
| 00000100 | 002B71C4 | 002B5BF0 | Point parameters | 2 / 297 |
| 00000800 | 002B71D0 | 002B9F30 | Combiners and updated dirty word | 1 / 1,236 |
| 00004000 | 002B71DD | 002B5D60 | Shader stage program | 3 / 876 |
| 0000000F | 002B71E9 | 002B60E0 | Texture state by stage | 3 / 457 |
| 00002000 | 002B71F4 | 002B62D0 | Specular and fog combiner | 4 / 412 |
| 00000400 | 002B71FF | 002B64B0 | Texture transforms | 6 / 918 |
| 00FF1000 | 002B720E | 002B6C60 | Lighting and material state | 9 / 774 |
| 00000200 | 002B721A | 002B6FB0 | Transforms | 10 / 435 |

The dispatcher matches all 82 fixed bytes in the 126-byte reference fragment. The eight names come from its call relocations, with the destinations read from the XBE. None of the eight target fragments matched every fixed byte. For example, shader stage setup reads device +0x780 in this XBE. The reference reads +0x784. Texture state starts at +0x770 in this XBE and +0x774 in the reference. Use per-field evidence for layout. The texture-transform decompiler timed out, so that row relies on assembly and call-site evidence.

## What sets the bits?

The render state dispatcher uses the dirty mask at 00342D90 + 4 × slot for slots 92–135. The following groups are taken from the image. Names describe the corresponding state family in the local reference.

| Slots | Mask | Consequence |
| --- | --- | --- |
| 92–97 | 2000 | Fog settings feed the specular and fog combiner |
| 98–101 | 000F | Wrap settings invalidate all four texture stages |
| 102 | 1200 | Lighting enable invalidates lights and transforms |
| 103 | 3000 | Specular enable invalidates lights and the specular and fog combiner |
| 104–115 | 1000 | Viewer, vertex color, material source and ambient state affect lighting |
| 116–117, 119–123 | 0100 | Point size and scale settings |
| 118 | 0900 | Point sprite enable invalidates point parameters and combiners |
| 124–135 | 0000 | No bits via this table. Check other readers before treating any slot as unused |

Texture state follows a separate path at 002A5D10. Slots 0–11 set the single stage bit. For slot 12 the unsigned comparison at 002A5D53 selects 0800 for values below 25 and 480F otherwise. Slots 13–20 use 0800 and slot 21 uses 0400. The texture state consumer advances 128 bytes per stage and shifts the dirty mask right once each iteration.

## Shader packets and identity checks

- The library name RestoreVertexShaders at 002A7A80 covers two uses. Swap setup at 002AC937 supplies eight words from 002BAA68. Restore at 002ACA92 supplies eight from device +1098. Both emit method 1E9C with value zero and call 002A6CB0. This program writer emits method 0B00 in chunks of up to 32 words. The constant data path uses method 0B80. Keep program and constant traffic separate.
- 002AE8D0 is now labelled Direct3DCreate8. Its eight-byte body also occurs inside two unrelated functions. The entry boundary, zero argument at 001EE1A5, and neighboring adapter functions at 002AE8E0 and 002AE910 support this identification. It is distinct from device creation at 002AE820.
- 002B1050 matches CreateSurface2 over 128 fixed bytes. The port calls it D3D_CreateSaveSurface. Two allocations follow the format helper. Keep the existing port alias for compatibility.
- 002CB1B8 has competing surface and volume wrapper matches. The call at 002CB1C0 goes to 002AE150, the volume entry, while the surface entry is 002AE050. This favors the volume wrapper. Its start is still undefined in the initial Ghidra survey.

## Reproduce the comparison

With the same Python environment as the graphics audit and locally installed libraries, run from the repository root

```powershell
python -B tools/compare_graphics_libs.py path/to/default.xbe "$env:RXDK_LIBS\lib"
```

The tool reads standard i386 COFF members without executing them. It compares fragments bounded by symbols and section ends, ignoring only four-byte DIR32 and REL32 fields. A candidate requires at least 32 fixed bytes and one matching location within the corresponding XBE section. This is a screening threshold. A fragment can include padding or start inside another function.

| Section | Candidate addresses | Single label | Single label at initial Ghidra start |
| --- | ---: | ---: | ---: |
| D3D | 232 | 232 | 135 |
| D3DX | 452 | 451 | 417 |
| XGRPH | 484 | 484 | 474 |

The last column comes from intersecting the comparison with the local Ghidra snapshot. The tool does not require Ghidra. Results depend on library revision and the scope of each search.

Three reports are written to `build/graphics-audit/`. Use `library_candidates.csv` for candidate addresses, `library_transfers.csv` to check relative call and jump destinations, and `deferred_calls.csv` for the eight projected roles. The transfer report uses the byte preceding each REL32 field as a candidate opcode. Check instruction boundaries before accepting a match.

These reports do not establish execution frequency. Outstanding work includes confirming dynamic combiner changes, resolving texture-transform table paths and comparing deferred state before and after actual draws. The graphics audit remains open.
