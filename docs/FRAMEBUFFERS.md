# Framebuffers and presentation

This pass follows the original build 5558 default.xbe. Addresses, offsets, method numbers and masks are hexadecimal. Dimensions, pitches in bytes and counts are decimal. RXDK 5849 helps interpret names and flags. The instructions and tables below come from the original executable. Reachability and visible output remain open until [FB01–FB08](RUNTIME_TESTS.md) run.

The initialization path requests a vertically doubled render surface and selects a copy for presentation. The engine also describes the depth memory through two texture headers. A replacement will need to track the backing allocation separately from the format and dimensions of each view. Whether both views need to be sampled remains unresolved.

## Display setup

00209CC0 calls 001EE1A0 for Direct3DCreate8 and ring sizes 180000/8000, then calls 001EE400 at 00209D0F. Configuration +C values 0 and 1 select interval 1, otherwise 80000000. Engine offsets in this section use context 004E1AF0.

0021B620 reads video flags and standard (+7AC/+7B0). 0021B5D0 looks up width, height and two option bytes (+8/+9) in 18 records of 12 bytes at 00385820. A miss yields index zero. The table covers 640 and 720 widths with 480 and 576 heights and all four option pairs, plus 1280 × 720 (1,1) and 1920 × 1080 (0,1). At 0021B560 the 480 checks use flag 1 for the second option and 8 for the first. The 576 first option requires 8. Heights 720 and 1080 use flags 2 and 4. Selection can retry with the first option cleared and fall back to 640 × 480. Normal initialization supplies zero for the fourth argument. Table membership alone gives no evidence of actual selection.

| Context field | Value at device creation (001EE4B1) |
|---|---|
| +768/+76C | Selected width and height |
| +770/+774 | 6 A8R8G8B8, one backbuffer |
| +778/+77C | 2012 linear supersampling (1 × 2), swap effect 1 |
| +788/+78C | Automatic depth enabled, 2A D24S8 |
| +798 | Presentation interval |

001EEBC7 and 001EEBD2 acquire color and depth into +7B4/+7B8 (004E22A4/004E22A8). Before releasing the getter references, the engine builds two single-level 640 × 960 headers with pitch 2560 from the same depth Data word at surface +4.

| XGSetTextureHeader call | Header | Format |
|---|---|---|
| 001EEBFD | 004E22AC | 2E LIN_D24S8 |
| 001EEC28 | 004E22C0 | 3F LIN_A8B8G8R8 |

The header dimensions are literal even when the selected mode changes. The separate routine at 001CD5F0 follows the return at 001CD5E5. It can select 004E22C0 at 001CD772 and draw inline at 001CD787–001CD884. It also uses 004E2304 and 320 × 240 constants. No direct caller or literal pointer to that entry was established in .text. Keep this candidate separate from the frame path below.

## Allocation, binding and scaling

Offsets here use the D3D device. 002B2340 stores backbuffer count plus one at +1A00. GetBackBuffer2 (002A96E0) maps index 0 to render +1A04, −1 to display +1A08 and other indices to the optional +1A0C. Depth occupies +1A10. A sample word (+195C) with any 3000 bit or swap effect 3 (+1960) sets flag 4000 at +8 and selects a separate display allocation. The engine's 2012 satisfies that test.

002B2F70 maps 06 to 12 and 2A to 2E. 002B30F0 derives row bytes using format metadata at 002BA4F0 (mask 3C), rounds up to 64 bytes and takes the first sufficient pitch from 26 ascending entries at 002BA8E0. Beyond the table it uses the aligned size. 002B1020 initializes six-word standalone surfaces.

- SetRenderTarget (002A9340) keeps current color (+19F4) for null color. Null depth detaches +19F8. Internal references at 002AE390/002AE790 step by 80000 and propagate first and last surface references to the parent at +14. Track the old owner's timestamp at +8.
- Attached depth refreshes scale +944 and pitch +948. A two-iteration sequence emits 020C (depth pitch high, color low), 0210 and 0214 (addresses) interleaved with 0100/0110. Detached depth gets address zero even when the pitch cache persists. Check surface control 0290 at 002A6060 and gated depth/stencil enables 030C/032C.
- 002B3130 builds +19FC from 002B31EC and depth selection at 002B3234. Depth contributes 20 for 24-bit or 10 for 16-bit. Without depth the color density guides selection.
- 002A6230 sets physical dimensions +950/+954 and scales +958/+95C. A change to the minimum +960 updates sampler bias +964 and dirties 10F. Follow 0208 surface format and 1D7C sample control into viewport refresh.
- SetBackBufferScale (002AD1C0) combines requested factors +968/+96C with the two sample nibbles. Outside effect 3, non-unit scaling selects copy. Unit scaling with identical Format and Size permits flipping. Log the effective flag at each swap.

## Viewport, scissors and clear

gfx_SetViewport (001BCA50) caches at 0037FFF4, computes Y as [004C96E8] − y − height and calls 00209760 to write constant slots BF/BE/BD at 0020996E/7A/86. This path bypasses the device setter. 00226280 sends x, y, x+w, y+h to the device and the original extents to constants. Its callers remain unresolved.

002A9E40 clamps ends against +1A08 for the primary target, applies effective bounds, stores six words at +ED0 and dirties 100. Even a null refresh reapplies zero-count scissors and projection/depth state (002A5E70). 001BD090 caches at 0037FFE4, defaults zero extents to 640 × 480, flips Y and requests one nonexclusive rectangle. At 002AAF40 count zero follows the scaled viewport. One nonexclusive rectangle scales its edges. Multiple or exclusive rectangles use full extents at 0200, mode 02B4 and banks 02C0/02E0 with inclusive ends (scaled end minus one). Inspect cache +1B70.

001BC530 tests 0037FFB0 bits 1 and 2 for color and depth and requests stencil unconditionally. 002095D0 maps engine bits 2/4/8 to F0/1/2 and calls Clear at 0020960D with zero rectangles and depth 1. 002AF7D0 intersects with the viewport, drops the low bits without depth and scales the edges. The seven-word sequence contains 1D98 with two bounds and 1D8C with packed depth/stencil, color and mask.

| Format pair | Depth scale | Clear branch |
|---|---:|---|
| 2A/2E D24S8 | 16777215 | 002AF8FF, depth shifted by 8 |
| 2B/2F F24S8 | 1e30 | 002AF969 |
| 2C/30 D16 | 65535 | 002AF8CD |
| 2D/31 F16 | 511.9375 | 002AF931 |

The viewport scale table at 002B3298 agrees with clear dispatch at 002AFB98 for all eight entries after conversion to single precision. Floating formats load double constants and use distinct packing paths.

## Frame order and display

1. sys_Update (001CD2D0) tests byte 004E2891 at 001CD441 and 001CD589. It starts zero. No direct writer was established. If enabled, 001CD481 restores cached color/depth, 001CD49C copies 640 × 480 from 004E22FC to color and 001CD4A1 calls 0020A350. This quad uses stages 0 and 2 (0050AED8 and 004E22D4), applies a shader record and calls DrawVerticesUP with primitive 8, count 4 and stride 48.
2. The common path at 001CD4B2 enters 001BD030, then 00209E20 calls Swap(0) at 00209E3D. Follow counter 0050AC48 and optional callback 0050AC44 before stages 0/1 reset to 004E27D4. Other callers include a tail jump at 0019358E.
3. Non-unit factors at 004E289C/004E28A0 can reach 001CD52F. The next clear at 001CD54F precedes the gated alternate target bind at 001CD5A1 (004E22FC and depth).

Swap (002AD0D0) expands zero to 5 (COPY 1 plus FINISH 4). BYPASSCOPY is 2.

- **Copy** at 002ACD90 saves bindings via 002ACB10 for flags & 3, targets +1A08 without depth, binds +1A04 on stage 0 and clears stages 1–3. COPY saves pipeline state at 002AC450, configures it at 002AC870 and draws a triangle at 002ACC10 (primitive 5, three attribute 9/0 pairs). Check fourfold extents and half-texel adjustment for filter 4/5 and scale 2. 002AC990 restores pipeline state. FINISH restores bindings via 002ACBA0. Three-buffer handling rotates +1A08/+1A0C before the later notification.
- **Flip** at 002ACF80 rotates Data words and timestamps and emits 0210. Track storage identity across swaps even when surface pointers stay fixed.
- **Completion** uses SetFence(2), a previous-parity wait at +1964 through BlockOnTime mode 1 and counter +2468 on copy setup or flip finish. 002AD090 stamps +1A08 or its parent and stores SetFence(0) for current parity. Swap dirties FF1000. Follow method 0100 notification 1 through 002B4410 to 002B4010 at 002B44FD and the VBlank path at 002B4131. A matching target counter can reach 002B1BC4 and the conditional write at register base +600800. Count API calls, GPU completion and display-start updates separately.

## PC comparison and reproduction

src/d3d_core.cpp stores scale factors and presents regardless of swap flags. src/d3d_resources.cpp uses static surfaces. SetRenderTarget, CopyRects, SetViewport, SetBackBufferScale and PersistDisplay are stubs in src/d3d_stubs.cpp. src/d3d_render.cpp clears full views and handles the first nonexclusive scissor. Account for resolution and cache patches in src/game_resolution.cpp when pairing captures. Visible consequences depend on which paths actually execute.

Run `python -B tools/audit_framebuffers.py ../Protius/default.xbe` from the repository root. The hash guard pins the build. The script checks 102 selected direct calls, two tail jumps, 34 operands, 18 modes, eight depth entries and 26 pitches. It writes display_calls.csv, display_modes.csv and display_depth.csv under build/graphics-audit. The call CSV covers direct calls only. These checks verify selected instructions and data. They cannot establish live frame order or branch frequency.
