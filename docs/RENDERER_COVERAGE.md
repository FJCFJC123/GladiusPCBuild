# Cross-section renderer coverage

**The port's 88 D3D replacements describe an interception surface.** The original also submits commands inline, uses D3DX utilities, builds shader programs through XGRPH and runs deferred state handlers. Treat those as separate sources of evidence for the engine-level replacement. The [secondary review](RENDERER_REVIEW.md) covers the label corrections at the start of this pass.

All addresses refer to the original build 5558 [audit image](GRAPHICS_AUDIT.md). Addresses, field offsets, opcodes and masks are hexadecimal. Counts are decimal. Results here come from static analysis. The [runtime register](RUNTIME_TESTS.md) contains plans for a later logging campaign.

## From the game to the libraries

The scan accepted 1,003 possible relative calls or jumps at linear instruction boundaries in `.text`. Three other byte hits fall inside instructions and remain separate in the report. A decoded site alone says nothing about how often its routine runs.

| Destination | Complex dispatcher | C++ unwind action | Other | Distinct destinations outside unwind |
| --- | ---: | ---: | ---: | ---: |
| D3D | 420 | 0 | 408 | 89 |
| D3DX | 0 | 0 | 2 | 2 |
| XGRPH | 0 | 158 | 15 | 6 |

### D3D

The 420 sites come from repeated complex state dispatchers. Of the other 408, 407 lead to table entries and 001EE1A5 calls Direct3DCreate8 at 002AE8D0. Keep this separate from device creation. All 88 table entries agree with the declared stack cleanup and 23 still lack a defined Ghidra start. This check cannot establish register meanings or visual equivalence.

47 entries use `d3d_stubs.cpp`. There are 105 non-dispatcher sites addressing 28 of those stubs, including 11 TexCoordIndex, 10 SetTransform and nine SetRenderTarget sites. Some stubs log or drain work. Trace effective state at the next draw or present before judging the effect of a missing implementation. The first priorities are the dispatcher and alternate writes (CV01 and CV02), direct versus inline submissions (CV03), and off-screen passes (FB04).

### D3DX

1. **Matrix transpose.** In the record 07 path, 001EF29A tests mask 2 at +D00. When set, 001EF2AB calls SetTransform. Otherwise 001EF2BB calls 002C8742 with the matrix at record +08. At 001EF2CD the engine supplies 16 words to 002A72E0 with ECX equal to byte +03 plus 60h. None of the 8,378 [surveyed XRND programs](MATERIALS.md) contained 07. Check runtime-generated commands separately.
2. **Save image.** The candidate at 00272C60 requests a 64 by 64 surface of format 0C at 00272CB7, gets source level zero at 00272CD2 and calls 002CBEDB at 00272CE7. Success can reach the XPR writer at 00285DF5 via 00272D49. The name is `SaveImage.xbx`. The writer calls the XG layout helper at 00285EC1. No incoming direct call in the game scan or literal pointer established that 00272C60 runs. The PC patch returns zero here, so use an original capture for CV04.

The D3DX surface route can use 002B1170 and 002B1190 for description and lock outside the 88-entry table. The conversion code checks swizzle state, can unswizzle into temporary storage at 002CBFB7, and calls 002CB52E at 002CBFDE. That path can swizzle again at 002CB709. Capture format, pitch, rectangle, mip, ownership and output before deciding whether the save path shares the normal texture uploader.

### XGRPH

Of 173 sites, 158 are linked to unwind actions with 22 distinct targets. There are 126 jumps and 32 calls in that set. The check follows the handler stub targeting 002730DA to the 19930520h descriptor and its bounded unwind map. For example, 0037B200 links via 0037B1FC to 0029A844. A guard can skip the jump at 0029A857. A destructor can also have ordinary callers. Classify the site and retain both contexts.

| Target | Other sites in .text | Role |
| --- | --- | --- |
| 002E8A0D | 001EEBFD, 001EEC28, 00215563, 00215603 | Set texture header |
| 002E87E1 | 00285EC1 | Compute layout in XPR writer |
| 002F0DE3 | 0020B8CC, 0020F0AE | Assemble shader |
| 002E8B67 | 0020B8FC, 0020F0CF | Get buffer pointer |
| 002EC851 | 0020B938, 0020B947, 0020B955, 0020F11C, 0020F12A | Release buffer |
| 002F0E17 | 0020E609 | Splice vertex fragments |

Assembly and splicing have distinct optimizer decisions. The sixth argument at 0020E609 skips the optional [splice optimizer](VERTEX_PROGRAMS.md). Original assembly enters 002F090B at 002F0E0E, then dispatches at 002F0D4D. The vertex branch reaches 002F0751 and can reach the optimizer at 002F0399 through 002F02E6. Pixel calls occur at 002F08C8 and 002F08DF. The port replaces the outer assembler. Compare original output, replacement IDs and the later binding separately under CV05, VS01 and VS02.

## Internal code and remaining gaps

The local export listed 11,730 starts across the image. Of those, 1,509 fall in the three graphics sections. The walk uses file-backed Ghidra starts, game transfers, XTLID targets and individually checked blocks. Direct library calls add candidate entries. A library comparison alone never starts a walk. The 5849 library candidates are supporting evidence for the 5558 executable.

| Section | Ghidra starts | Default FUN_ names | Walk entries | Entries with a game route | Indirect sites | Indirect sites with a game route |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D3D | 279 | 86 | 357 | 258 | 75 | 62 |
| D3DX | 506 | 423 | 518 | 57 | 335 | 35 |
| XGRPH | 724 | 684 | 742 | 566 | 73 | 64 |

A game route begins at one of the 97 destinations outside unwind actions. The walk takes both sides of conditional branches, follows direct calls and jumps, expands 24 known tables, continues after unknown calls and stops at unknown jumps. The graph allows infeasible paths and misses dynamic targets. It does not prove the calling game code runs. Removing only the assembly, surface conversion and XPR layout roots leaves 256, 1 and 369 entries respectively with such paths. This sensitivity check keeps the original Xbox instructions throughout.

The walk recovered all 479 indirect sites from the earlier survey. Expanding the 25 pointers at 002EC789 from 002EBD22 brought back 002EBF18, 002EBF93, 002EBFAE and 002EC76C in the vertex token converter. Four **additional** sites in D3D bring the new inventory to 483.

| Site | Parent | Evidence | Game route |
| --- | --- | --- | --- |
| 002AE656 | 002AE5E0 | Private data setter candidate, flag 1, call through object table +04 | No known path |
| 002AE6EC | 002AE690 | Getter candidate returns stored pointer and calls table +04 | No known path |
| 002AEA9E | 002AE9B0 | Adapter mode candidate selects one of four formats at 002AEAF4 | No known path |
| 002B3192 | 002B3130 | Depth format selector in [framebuffer setup](FRAMEBUFFERS.md) | Static path |

The depth path uses format minus 2A, unsigned range 0 through 7, and selector bytes 0, 0, 1, 1, 0, 0, 1, 1 at 002B323C. The two pointers at 002B3234 lead to 002B31D1 and 002B31E5, contributing 20h or 10h to the format for method 0208. CV06 should also check the two private data callbacks before assigning an AddRef role.

Of the 483 sites, 24 are expanded tables, 45 use known kernel slots, six are kernel register candidates and ten are dynamic candidates. **394 memory and four register transfers still lack target classification.** Prioritize the 91 unknown memory transfers with a game route. CV07 covers additional caller candidates and CV08 reconciles capture coverage across scenes.

| Section | Decoded bytes | File bytes | Unclassified spans of at least 16 bytes | Library candidates without a walk entry |
| --- | ---: | ---: | ---: | ---: |
| D3D | 66,708 | 129,220 | 87 | 49 |
| D3DX | 117,083 | 133,336 | 66 | 23 |
| XGRPH | 126,835 | 144,732 | 92 | 8 |

There were no overlapping instruction starts and 12 INT3 stops. The byte accounting separates padding and virtual tails. Remaining spans may include embedded tables, constants and missing code. Classify these before using any byte count as a progress estimate.

The packet report groups 287 candidate method keys from 92 state headers, 193 game instruction candidates, 229 library candidates and 56 pixel words. Of the 229, 207 coincide with decoded MOV starts. The other 22 need boundary review. Even a valid MOV may target ordinary storage. Verify the destination, payload length and cursor and separately capture computed or prebuilt packets. No method support percentage follows from this count.

## Reproduce

From the repository root run the baseline with Python 3.10 or later and Capstone 5.0.7. The hash check rejects another image. The first command runs 19 checks without the private exports. It discovers fewer entries because fewer starting addresses are available.

```powershell
python -B tools/renderer_coverage.py path/to/default.xbe --out build/graphics-audit/coverage-core
```

The full local run adds the library comparison, Ghidra reconciliation, asset and movie checks. It completed all 20 checks. Supply local paths for the inputs available.

```powershell
python -B tools/renderer_coverage.py path/to/default.xbe --functions build/graphics-audit/functions.tsv --evidence build/graphics-audit --lib path/to/lib --bec path/to/gladius.bec --movies path/to/movies
```

`--functions` is a TSV of hex `address` and `name`. With that list, `--evidence` can also check `verified_labels.tsv` against the names and `indirect.csv` against the original 479 sites by `site` and `kind`. Without a movie directory, the BEC option still runs the other asset surveys. Supply both for the subtitle comparison. Use separate output directories for runs with different inputs.

Reports under `build/graphics-audit/coverage` stay local. See the [secondary review](RENDERER_REVIEW.md) for the frozen snapshot replay.

| Output | How to use it |
| --- | --- |
| summary.json and base/ | Check image hash, input switches, completed jobs, per-tool logs and base CSVs. |
| text_routes.csv and unwind_links.csv | Follow each game transfer to its class and any linked frame descriptor. |
| sdk_entries.csv and sdk_edges.csv | Inspect starting evidence, candidate names, attributed instructions and typed non-fallthrough edges. The distance counts instruction edges. Blank reasons mark unseeded matches. |
| sdk_indirect.csv and extra_switches.csv | Compare original sites and table inputs, targets and selectors for the 12 additional switch expansions. |
| sdk_spans.csv, overlaps.csv and decode_stops.csv | Check exclusive range ends, missing code and decoder conflicts. |
| port_matrix.csv and capture_plan.csv | Join all 88 entries to a primary capture ID. The planned tests also cover routes with no direct table entry, including the [Protius comparison](PROTIUS_MESH.md). |
| methods.csv | Compare candidate method keys across evidence sources without assuming GPU execution. |

## Working Ghidra index

The labels below are working descriptions. The bookmarks preserve evidence even when a function start has yet to be established.

| Entry | Name | Evidence |
| --- | --- | --- |
| 002F090B | XG_AssembleShaderInternal | Called by XGAssembleShader at 002F0E0E. Prepare source and intermediate buffers, invoke the assembler and dispatch compilation at 002F0D4D. The port replaces the outer entry. |
| 002F0894 | XG_DispatchShaderCompilation | Test the low byte at EBP+1C. Nonzero calls the vertex compiler at 002F0902. Zero selects one of two pixel routes at 002F08C8 or 002F08DF. |
| 002F0751 | XG_CompileVertexShaderToUCode | Allocate a 1324h work area. Optionally convert tokens at 002F0798, process the program at 002F07C4 and emit a four-byte header plus sixteen bytes per instruction. |
| 002EBC4F | XG_D3DTokensToUCode | Convert D3D vertex tokens into a working program. The switch at 002EBD22 has 25 entries. Indirect error reporting uses the supplied log object. Called at 002F0798. |
| 002F02E6 | XG_InstructionsToMicrocode | Process the working vertex program before final packing. The call at 002F0399 reaches XG_OptimizeVertexShader independently of the optional splice branch. |
| 002FFD9F | XG_CompilePixelShaderToUCode | Pixel path from 002F08DF. Create a F0h-byte XG buffer and process input through XGBuffer_GetBufferPointer and XGBuffer_GetBufferSize. |
| 003026A3 | XG_CompilePixelShaderToUCodeOpt | Alternate pixel compiler at 002F08C8. Forward nine arguments to 0030201E. The caller selection depends on flags and assembler state. |
| 002EC8E2 | XG_DestroyBufferStorage | Release nonzero storage at object +04 through XMemFree. Reached by both normal library calls and cleanup actions. Distinct from the public XGBuffer_Release entry. |
| 002F9E36 | XG_DestroyInstructionSequence | Optimizer instruction sequence destructor. Release the nested lists and restore object tables. Confirmed by a matched caller at 002FA00C and unwind actions. |
| 002F6B1B | XG_DestroyInstructionList | Reset the list table and remove nodes through 002F4701 while +0C is nonzero. Called during instruction sequence cleanup at 002F9ECE. |
| 0030276D | XG_DestroyAssembler | Release six DWORD stacks through 00308D15 and the string stack through 00308DA2. Reached at 002F0C0E and through the cleanup action at 0029A450. |
| 00308D15 | XG_DestroyDwordStack | Release the stack allocation when the first word is nonzero. Six calls in the assembler destructor and separate cleanup actions share this target. |
| 00308DA2 | XG_DestroyStringStack | Free each nonzero string up to the count at +04 and then the pointer array. Called by the assembler destructor at 003027CF. |
| 00215F30 | Sofdec_ServiceAdditionalInfo | Require player +AC and +B8 other than one before calling 00215B60 and 00215BF0 under the CRI lock. Called from 002363B0 at 002363E9. |

| Additional bookmark | Evidence or question |
| --- | --- |
| 002AE5E0 | XTLID tag 8 ordinal 115. SetPrivateData candidate from the library comparison. Flag 1 stores a pointer at node +20 and calls its slot +04. No Ghidra function start in the survey. |
| 002AE656 | Private data setter. ECX comes from the supplied object table. Record the actual slot +04 target and reference transition if reached. |
| 002AE690 | XTLID tag 8 ordinal 109. GetPrivateData candidate. Check output size before choosing the pointer or byte copy path. No Ghidra function start in the survey. |
| 002AE6EC | Private data getter. Flag 1 returns the pointer from node +20 and calls its table slot +04. Compare with 002AE656 and cleanup slot +08. |
| 002AE9B0 | XTLID tag 8 ordinal 198. EnumAdapterModes candidate with four format branches through the indexed jump at 002AEA9E. |
| 002AEA9E | Index 0 through 3 selects 002AEAF4 entries. The branches write format values 1E, 11, 1C and 12 to output +10. |
| 002B3192 | Second GetSurfaceFormat switch. Depth format minus 2A in range 0 through 7 indexes bytes at 002B323C, then two targets at 002B3234. Compare with method 0208. |
| 001EF2BB | D3DXMatrixTranspose branch of record 07. The result feeds 002A72E0 at 001EF2CD. Capture the source, 16 output words and selected constant address. |
| 00272C60 | Save image writer candidate. Requests a 64 by 64 format 0C surface, loads from source level zero and writes SaveImage.xbx. The PC patch returns zero here. Original reach remains open. |
| 00272CE7 | Only linear .text call to D3DXLoadSurfaceFromSurface. Source level zero and destination from 002B1050. Success can reach the XPR writer at 00272D49. |
| 0029A857 | Guarded unwind tail jump to 002F3607. Descriptor 0037B200 references the action at 0029A844 through 0037B1FC. Keep separate from regular XG calls. |
| 002EBD22 | Token switch with unsigned maximum 18h and 25 pointers at 002EC789. Following its arms recovers indirect sites 002EBF18, 002EBF93, 002EBFAE and 002EC76C. |
| 002F0399 | Vertex compiler optimizer call. Test shader assembly independently from the sixth argument of the splice call at 0020E609. |
| 002F0D4D | Assembler calls the vertex or pixel dispatch routine. Compare the original output with the tagged PC assembler replacement and the subsequent binding. |
| 000D0901 | Direct call to 001A5990 using the object at [ESI+BC] plus 8C. Additional site beyond the original Ghidra caller list. |
| 0010C120 | Direct call to 001A5990 after adding 8C to the object from [ESI+0C]. Compare with 000D0901. |
| 00179EA0 | Inline quad path. Begin at 00179F3C, four calls to 000700B0 from 00179F7D through 0017A04C, end at 0017A054. |
