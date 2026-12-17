# Original Xbox graphics audit

The goal is to identify the original rendering contract before changing the port. This is a static baseline. It establishes addresses, branch targets and selected data flows. It does not establish runtime coverage or visual equivalence.

[Actor appearance](APPEARANCE.md) traces outfit selection, cutscene callbacks, preview reuse, equipment exclusions and material inputs. It also compares the content behind shared texture names.

[Shared textures](SHARED_TEXTURES.md) traces the common preload, all 2,573 FFFFFFFF references, model bindings, file and texture cache ownership, and deferred release.

[Atlas ownership](TEXTURE_ATLASES.md) maps UI subimages to backing pages and standalone sources, checks UV boundaries and follows interface replacement through School, League and regional changes.

[Atlas callers](ATLAS_CALLERS.md) traces the other 245 atlas entries through class definitions, dialogue scripts, town images, HUD and common UI setup. It follows three queued image types from wrapper storage to replay.

[Material tint and inherited draw state](TINTS.md) traces PTX defaults and overrides, accounts for all 170 assignments without local texture binds and tests eight converter differences.

[Material construction and shader inputs](MATERIAL_BRIDGE.md) compares the two material constructors with retail XRND programs, checks vertex layouts and traces converted texture choices through Protius passes.

[Xbox and Protius mesh comparison](PROTIUS_MESH.md) follows the two version 14 loaders, tests the XRND prefix against LOD exclusions and compares output from the three local converters.

[Renderer coverage](RENDERER_COVERAGE.md) revisits the historical counts below, traces the D3DX and XGRPH paths, and connects all 88 replacements to planned captures. The [secondary label review](RENDERER_REVIEW.md) records the independent audit decisions and the caller checks.

## Reproduce the checks

Use the unmodified US Xbox executable and Python with Capstone (tested with 5.0.7). From the repository root run

```powershell
python -B tools/audit_xbe_graphics.py path/to/default.xbe
python -B tools/check_renderer_calls.py path/to/default.xbe
```

The audit accepts SHA-256 `ffa7da6f4a8b9015e6509c29775b08a3f0a70ea4695b7eb12bf9f4dcd8c22064`. The XBE library records at 0001092C, 0001093C and 0001094C identify D3D8, D3DX8 and XGRAPHC build 5558. All addresses below are virtual addresses in that image. The script writes local reports under `build/graphics-audit/`. Keep these reports with the corresponding image. The script never writes the input executable.

| Report | Evidence | Limitation |
| --- | --- | --- |
| api.csv | Each port entry, declared ABI, observed return cleanup, C++ source and export | Register meanings, types and behavior require further evidence |
| xtlid.csv | Graphics tag, ordinal and target from the image | Some targets are data |
| states.csv | Per-slot packet header, dirty mask or function pointer | A slot may be unused or share a method |
| dispatchers.csv | Repeated comparisons and their setter destinations | Linear order cannot establish runtime reachability |
| transfers.csv | Possible calls and jumps from .text with instruction boundary evidence | Excludes dynamically computed targets |
| literals.csv | Operand locations for selected addresses and packet words | Literal location can differ from instruction address |
| packet_candidates.csv | Possible immediate method stores, count and addressing mode | Includes false positives and misses computed packets |
| d3d_indirect.csv | Classification of 71 recorded indirect sites in the D3D section | The site list is a snapshot, not a discovery algorithm |

## How much code is present?

Ghidra survey before assigning new labels in this pass. Counts are based on entry addresses within the virtual section bounds. Each disassembly's instruction count was checked against the number of returned lines. Section data, padding, shared routines and unrecognized code make these counts unsuitable as completeness percentages.

| Section | Inclusive range | Function starts | Default names | Instructions | Indirect transfers |
| --- | --- | ---: | ---: | ---: | ---: |
| D3D | 002A4CE0–002C7E6F | 279 | 152 | 17,313 | 71 |
| D3DX | 002C7E80–002E875F | 506 | 423 | 41,088 | 335 |
| XGRPH | 002E8760–0030C937 | 724 | 704 | 44,709 | 73 |

The .XTLID section at 005DF240 contains 64 tag-8, 92 tag-9 and 26 tag-13 records. One tag-13 target is in .text at 00285DF5. Tag 8 includes 002C51C0, 002C5668 and 002C5670. Treat them as data when examining the device. Only ten of the port's 88 entry addresses occur in those records.

## What the port intercepts

[The replacement table](../tools/d3d_table.py) has 88 distinct addresses. Of these, 65 were Ghidra function starts in the initial snapshot and 23 lacked a defined start. Capstone decoded from all 23 addresses. Twenty follow INT3 padding, two immediately follow a return and 002A4CE0 begins the section. Seventeen occur in the complex state table. The front-face setter at 002A56D0 jumps to the cull-mode setter at 002A5660, so taking the next sequential RET would cross a function boundary. These 23 addresses have review bookmarks in the working project. 002AE040 is called D3DTexture_GetLevelDesc in Ghidra and D3D_Get2DSurfaceDesc in the port. It jumps to the shared routine at 002B3410. The VBlank wrapper at 00211A20 jumps to 002A8900.

For all 88, the observed return cleanup agrees with the port's declared stack words. The audit follows direct branches and tail jumps without entering callees. It expands four targets for SetDepthClipPlanes and two dispatch tables for Clear. Clear's second table has eight entries before padding. The legal range of format inputs remains to be verified. The return check cannot validate argument contents, external writes or runtime branch coverage.

All 88 names have matching exports and source definitions. Of those, 47 are generated stubs and 41 have separate implementations. Handwritten functions can still be partial. Four entries use ECX and EDX per the table. Check register and stack arguments independently at their callers.

## Cross-section calls

A raw E8/E9 search followed by x86 decoding from aligned padding boundaries found these **candidates**. Three extra byte hits fell inside other instructions at 0027736C, 00285F36 and 00285FB1. They remain flagged in the CSV.

| Destination | Calls | Jumps | Distinct destinations |
| --- | ---: | ---: | ---: |
| D3D | 797 | 31 | 89 |
| D3DX | 2 | 0 | 2 |
| XGRPH | 47 | 126 | 28 |

The D3DX destinations are D3DXMatrixTranspose and D3DXLoadSurfaceFromSurface. Transfers to XGRPH include short helper thunks. This scan does not count internal library calls. The initial Ghidra references exposed only 237 direct calls from .text to the D3D targets surveyed. Even the later linear scan can mistake data for instructions or miss valid paths after a decode failure.

All 88 table entries appear in the D3D candidates. The extra destination 002AE8D0 returns one and pops four bytes. At 001EE1A5 the caller passes zero and stores EAX at object +0x760. The [deferred-state investigation](DEFERRED_STATE.md) identifies this as Direct3DCreate8 using neighboring adapter functions and a library comparison.

## Device and notification paths

1. Direct3D_CreateDevice stores 002C5670 in the pointer at 002C5668. It passes the former as ECX to D3D_InitializeDeviceResources at 002B28E0 via 002AE879.
2. At 002B2947 the device code forms the miniport address at device +0x1C18. At 002B2959 it calls CMiniport_InitHardware (002B5078).
3. The kernel call at 002B508F registers D3D_MiniportDispatchDpc (002B48C0) with the miniport context. Its status-bit path at 002B4906 can reach D3D_MiniportProcessVBlank (002B40F0) via 002B491E.
4. SetVerticalBlankCallback writes device +0x1DA8. The callback read at 002B41BE uses miniport +0x190, the same field. The indirect call is at 002B41E5. Verify event timing and callback contents separately.

The initial D3D survey identified 45 indirect calls through kernel slots, six register calls with likely kernel origins, twelve indexed dispatch sites and eight dynamic calls. The tool verifies the instruction class at each recorded address. The register and callback classifications are manual interpretations. Pointer table lengths describe observed entries, not input guarantees.

## Render state and texture stage state

At 002A4D40, the original render state dispatcher uses the following paths.

| Slots | Behavior |
| --- | --- |
| 0–91 | Fetch header from 00342FC0 + 4 × slot, send ECX and EDX to 002A4D10, cache value at 002C53D0 + 4 × slot |
| 92–135 | OR mask from 00342D90 + 4 × slot into 002C51C8 and update the cache |
| 136–165 | Call setter through 002BA330 + 4 × slot, starting at 002BA550 |

Fourteen separate .text blocks each compare against all thirty complex slots. All 420 comparisons agree with the pointer table. The code tests slot 147 before 146. These copies explain why a rarely used state can have many static callers.

Texture state dispatch at 002A5D10 uses 002C51D0 + 128 × stage + 4 × slot. Slots 0–11 set stage dirty bits. Slot 12 uses a value-dependent mask. Slots 13–21 use masks at 00342EA8 + 4 × slot. Slots 22–27 tail-call 002A5C10. Slots 28–30 route to 002A5B00, 002A5C80 and 002A5CC0, respectively.

## Push-buffer writes outside the SDK

The device's first two words hold the cursor at 002C5670 and limit at 002C5674. Simple state writes reserve eight bytes, retry through MakeSpace at 002AC310 if needed, and store the header and payload. The same cursor is also updated directly by game code.

| XBE site | Observation |
| --- | --- |
| 001EDD50 | Renderer_EmitVertexConstant4 adds 96 to the slot, writes four words and advances 28 bytes |
| 001EDDA0 | Reserves the same packet and returns a payload pointer |
| 001EE0D0 / 001EE0F0 | Reserve and commit using EAX. The large path calls 002AC320 for counts of at least 128 |
| 001EE2E0 / 001EE320 | Stack-argument reserve and commit helpers. The first returns its pointer through argument two |
| 001EED1E | Emits a four-word constant packet |
| 001EF1AE / 001EF22B / 001EF263 | Three four-word constant emissions inside the state interpreter |
| 001EF67B | Changed palette slot writes twelve words from a 64-byte source stride, advancing the cursor by 60 bytes |

The byte scan found 17 .text cursor operands, including six missing from the initial Ghidra reference list. Seven sites write the slot header for method 0x1EA4 followed by method 0x0B80. Compare the SDK constant setters at 002A71E0 and 002A72E0. The palette path writes three four-word vectors. It provides a place to check the bone palette interpretation in [xchar.py](../tools/xchar.py).

The broader packet search only tests the encoding of possible immediate stores. A constant can match by accident. Confirm each candidate's destination, cursor movement and payload length. Follow register-computed packets and prebuilt push buffers independently.

## Remaining verification

[Full-motion video](MOVIES.md) follows Sofdec startup, decoder service, AIX audio, picture ownership, YUY2 submission, captions and release. See the [movie function index](MOVIE_FUNCTIONS.md).

[UI, fonts and overlays](UI_RENDERING.md) traces command replay, clipping, sprite regions, font assets, inline text, console and loading paths. See the [UI function index](UI_FUNCTIONS.md).

[Particle systems and visual effects](EFFECTS.md) compares compiled definitions with text sources and follows emitters, attachment, clocks, cameras, inline geometry and material state. See the [effects function index](EFFECT_FUNCTIONS.md).

[Joint shadows and reflections](SHADOWS.md) traces model attributes, joint pairs, inline geometry, pixel program generation, texture projection and off-screen target switches.

[Lighting and fog](LIGHTING.md) traces scene settings, volumes, shader constants, environment coordinates and world-map transitions.

[Render queue and transparency](RENDER_QUEUE.md) follows group selection, bucket order, state replay and queued quads. [Equipment and visibility](VISIBILITY.md) traces attachments, culling, LOD and selection masks. [Skeletal pose and palette submission](SKINNING.md) covers bind pose, track sampling, joint transforms and shader constants. [XRND materials](MATERIALS.md) connects submesh assignments to texture slots and shader programs. [Texture upload](TEXTURE_UPLOAD.md) follows PTTP entries, atlas views and compressed mip chains. [Device and resource lifetime](RESOURCE_LIFETIME.md) traces allocation, registration, locks, references and teardown. [Framebuffers and presentation](FRAMEBUFFERS.md) traces display setup, depth views, clears, clipping and swap paths. [Push buffers](PUSH_BUFFERS.md) covers inline packets, ring submission, fences and recorded buffers. [Geometry buffers](GEOMETRY_BUFFERS.md) follows XRND resources through registration, stream selection, indexed draws and release. [Texture state](TEXTURE_STATE.md) covers binding, layout, sampler packets and matrix routing. Track outstanding draw-time questions in the [runtime test register](RUNTIME_TESTS.md).

- Reconcile Ghidra function definitions with the 23 bookmarked starts. Trace reachability for repeated dispatchers and unlabelled library code. Compare indirect targets with the actual initialized tables.
- For each state, follow deferred bits to their consumers. Check resource lifetime, texture and surface layouts, locks, stream state, shader constants and draw submission. Test the D3DX save-image and transform routes and separate XGRPH compilation from exception cleanup in captures.
- Resolve callback registrations and scheduling, device teardown, interrupts, fences, presentation and display changes. Record which branches execute for menus, arenas, characters, effects, movies and transitions.
- Verify actual packet streams, including non-incrementing and computed commands, against the original execution. Separate original Xbox observations from traces captured after the port replaces an entry. A port trace alone cannot prove Xbox behavior.

See [the engine submission map](XBE_RENDERER_MAP.md) for the higher-level draw paths. No runtime code changes are part of this audit.
