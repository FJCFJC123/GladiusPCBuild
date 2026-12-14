# Pixel programs and fixed-function combiners

This pass follows [deferred state](DEFERRED_STATE.md) and [vertex selection](VERTEX_PROGRAMS.md) into the original build 5558 XBE. Addresses, offsets, masks and methods use hex. Counts and slot numbers use decimal. Local 5849 names help interpret the tables. The observations below come from the retail instructions and data.

## What identifies a pixel program?

State command 09 reaches Renderer_ApplyShaderRecord at 001EEC90. Mask 4 leads through 001EEF00 to Renderer_BindPixelProgramIfChanged at 0020F140. The object at 005247AC caches the key at record +4. A change passes the definition pointer at record +0 via 0020F153. A separate wrapper at 0020F060 calls the same API at 0020F065 without comparing keys. Its runtime use remains open.

SetPixelShaderProgram at 002AEE50 keeps the supplied pointer at device +928 inside a reusable handle at +920. Both branches jump to SetPixelShader at 002AF290. A trace keyed only by handle address can therefore miss program changes. Record the key, definition address and contents at bind, plus the active mapping at constant update.

| Device offset | Meaning seen in the XBE |
| --- | --- |
| +780 | Active handle or zero. Handle +8 points to the definition. |
| +784 | OR of definition +20 and +24 on bind. A nonzero to zero transition dirties 2000. The null path tests this field without clearing it here. |
| +788 | Definition +EC masked by 100, enabling texture mode adjustment |
| +78C | Requested texture modes from +D8 |
| +8E0 | Packed constant cache indexed by logical register with stride 4 |

When device +8 mask 10 is clear, the bind copies the first 57 definition words into 002C53D0 and separately mirrors +D8 at 002C55F0 (slot 136). The last three words at +E4, +E8 and +EC are mapping and control data.

## Bind packets

| Header instruction | Definition offset | Method | Payload words |
| --- | --- | --- | ---: |
| 002AF3A3 | 00 | 0260 | 8 |
| 002AF3B5 | 28 | 0A60 | 32 |
| 002AF3CF | A8 | 17F8 | 1 |
| 002AF3DF | AC | 1E20 | 2 |
| 002AF401 | B4 | 1E40 | 9 |
| 002AF41E | DC | 1E74 | 2 |
| 002AF44B | 20 | 0288 | 2 if +784 is nonzero |

The block occupies 60 or 63 words including headers. The cursor advances by F0 or FC. Bump replay is additional. The 56 possible payload words match the independent single-state headers at 00342FC0 for slots 0 through 56 except slot 54. Its table method is 1D90. The bind routes that word (+D8) through dirty bit 4000 and the stage resolver at 002B5D60.

At 002B5EC6 the programmable path uses +78C directly when +788 is zero. Otherwise it processes four five-bit fields from stage 3 down to 0 using device +18, +14, +10 and +0C. With the sign bit set, only modes 4, 5, A and 11 survive. For modes 1 through 3, mask 04 selects 3, otherwise mask 40000000 or a high nibble of 30 in the low byte selects 2, with 1 as fallback. Modes D and E select E when mask 04 is present and D otherwise. The result goes to 1E70 at 002B60C9. The identity of each flag still needs a writer trace.

## Constant routing

State command 06 calls 002AF490 at 001EF293. Another call is at 001EE2CF. The routine reads the active definition before testing count. It clamps ordinary finite lanes to [0,1], scales by 255 and converts with CVTSS2SI, so the rounding mode matters. Input lanes land at bit positions 16, 8, 0 and 24 respectively.

The 16 words at 0038A3C0 replicate each index across eight nibbles. XOR with each mapping word and a zero test per nibble let one logical value update multiple outputs. The table length alone does not establish which indices the game uses.

| Mapping | Selectors from low nibble upward | Methods | Mirrored slots |
| --- | ---: | --- | --- |
| +E4 | 8 | 0A60 through 0A7C | 10 through 17 |
| +E8 | 8 | 0A80 through 0A9C | 18 through 25 |
| +EC | 2 | 1E20 and 1E24 | 43 and 44 |

For logical index zero, 002AF719 also sends the first three original float words to 181C, independently of selector hits.

## Returning to fixed function

A null handle sets dirty bits 4800, adds 2000 when +784 is nonzero, restores texture factor via 002A5750, replays bump data and writes 210000 to 1E78. The first non-null bind after null also replays bump data. A non-null to non-null change skips that replay.

002A5C10 caches stage slots 22 through 27 regardless of whether it emits a packet. Hardware stage is logical stage plus one in fixed function and unchanged with a pixel program. A zero low pair of bits suppresses emission. D3D_ReplayBumpEnvironment at 002A5E00 reconstructs all three six-word groups from 002C5228 with stride 80, advancing the packet cursor by 21 words.

| Hardware method | Fixed logical stage | Programmable logical stage |
| --- | ---: | ---: |
| 1B68 | 0 | 1 |
| 1BA8 | 1 | 2 |
| 1BE8 | 2 | 3 |

## Combiner dispatch beyond the indirect jump

002B9F30 returns the incoming dirty word when +780 is nonzero. Otherwise the initial stage is 3 if 002C55A8 (slot 118, POINTSPRITEENABLE) is nonzero and 0 otherwise. The routine reads COLOROP and arguments from slots 12 through 15, then ALPHAOP and arguments from 16 through 19. Slot 20 equal to 5 selects the temporary result. The loop advances by 80 bytes and stops at stage 4 or a disabled subsequent color op. DISABLE on the first stage has its own path at 002B9FEE.

* 002B9FE7 indexes 002BA488 by operation minus one. The 26 entries have 22 distinct targets. Operations 12 through 15 converge at 002BA108 and 25 and 26 at 002BA237. Shared entry addresses do not imply identical results.
* All 28 direct calls in the case region before 002BA316 target D3D_CombinerInput at 002B9B20. Nearby standalone arithmetic helpers found by library matching cannot be counted as calls from this switch.
* EDI supplies the argument selector. Six known targets at 002B9BA4 cover diffuse, current, texture, factor, specular and temp. The mask permits more indices than the six defined entries. There is no visible bounds check here. Missing texture produces all ones before the lane shift. Specular sets device flag 40. At 002BA318 the caller tests for an all-ones high byte.
* 002BA40A writes 1E60 then copies four eight-word groups with headers for 0AC0, 1E40, 0260 and 0AA0. That is 38 words total. A change in flag 40 with 002C556C zero adds a 03B8 write. If either old or new flags contain 10000, the returned dirty word gains 400F.

## Reproduction and limits

Run from the repository root with Python and Capstone.

```powershell
python -B tools/audit_pixel_state.py ..\Protius\default.xbe
python -B tools/check_renderer_calls.py ..\Protius\default.xbe
```

The pixel audit requires the original SHA-256. It writes pixel_words.csv and combiner_tables.csv under build/graphics-audit. It checks header positions, method agreement, constant mirrors, selected replay instructions, jump targets against decoded instruction boundaries and direct calls. Definition offsets and enum names are manual annotations. These checks do not emulate the GPU or establish which branches run.

The PC path in src/d3d_shader.cpp and src/xg_shader.cpp resolves a tagged source hash. src/d3d_program.cpp copies up to eight logical float vectors into shader constants. The direct bump setter in src/d3d_stubs.cpp logs a stub call. Check translated shader use and other state paths before attributing a visual difference to any of these choices.

The next comparison needs a material with a shader change, repeated constant selectors, register zero and a return to fixed function. Capture the stage descriptors and resolved modes at draw time. Include a point-sprite draw and a missing texture case if encountered. No such runtime capture was made in this pass.
