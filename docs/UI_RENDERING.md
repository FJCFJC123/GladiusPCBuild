# Original Xbox UI, fonts and overlays

Build 5558. Addresses and field offsets are hexadecimal. Counts and dimensions are decimal unless marked. The [function index](UI_FUNCTIONS.md) records 135 verified working names and 16 additional bookmarks. The [capture plan](RUNTIME_TESTS.md) has UI01 through UI12. These are static findings. No game code, hooks or assets changed.

**Three paths matter for a replacement renderer.** The overlay queue can grow during dispatch. Direct draws can occur both inside callbacks and outside replay. Font measurement has its own byte parser, fallback and kerning behavior. Capturing just the list at frame end would lose draw order, original region coordinates and part of the text layout.

## Reproduce

```powershell
python -B tools/audit_ui.py path/to/default.xbe
python -B tools/audit_ui.py path/to/default.xbe --bec path/to/gladius.bec
```

[The executable check](../tools/audit_ui.py) requires the [original image hash](GRAPHICS_AUDIT.md). It checks 201 direct calls, 94 other instructions, allocation increments, constructor stores and both table entries for 13 record types, and nine prompt mappings. A second scan checks all E8 candidates in .text for callback enqueue, the replay stub, string draw and glyph draw. This covers direct candidates only. A match cannot establish frequency or exclude indirect dispatch.

[The optional archive check](../tools/ui_fonts.py) expects the local retail Xbox catalog and package layout. It compares members byte for byte, validates texture spans, joins page names to metrics and classifies possible lookup indices without accessing out-of-range data. It writes six local CSVs in `build/graphics-audit` by default. Keep the input image, archive and reports local.

| Report | Rows here | What to compare |
| --- | ---: | --- |
| ui_sysinit | 17 | Path, member length and SHA-256 after comparison with standalone entries |
| ui_slots | 17 | Slot index, metric file, two requested base scales |
| ui_fonts | 10 | Header metrics, page, source, nonzero widths, kerning table size |
| ui_glyphs | 2,560 | Every byte, bounds, offsets, advance, page, count, index, extra probe classification |
| ui_kerning | 2,363 | Stored table order, target byte and signed delta |
| ui_textures | 45 | Selected sources, logical extent, raw format and mip field, payload length and SHA-256 |

## Frame order and command lifetime

In sys_Update, queued quads at 001CD389 and the main [effects pass](EFFECTS.md) at 001CD3B3 precede the movie callback enqueue at 001CD3E5. The call at 001CD3ED goes through 001BC570 to 001C1550. Then 001CD3F2 updates console metrics and the optional safe-area outline. If the flag at 0049C2E8 is clear, 001CD417 sets 640 by 480 viewport constants and 001CD41C draws bars and fades. A forced loading update at 001CD4AA precedes the present at 001CD4B2. There is a second call to the replay stub at 001FA890.

| Address | Storage or step | Consequence |
| --- | --- | --- |
| 00380008 | Text cursor, base 004B32A0, capacity 4,096 bytes | 001C05D9 includes the terminator in the test. Exact fill fails. The cursor advances before the command space test. |
| 004B42A0 / 004B42A4 | Command cursor and limit, 004B42A8 through 004BC2A8 exclusive | A new cursor must stay below the 32,768-byte limit. E.g. 001C062D rejects equality. |
| 004BC2B0 / 004BC2B4 | Head and tail | Each node stores table at +00, next at +04 and previous at +08. 001BF2B0 links the old tail to the new node. Several producers inline this. |
| 0038000C | Replay enable | When set, select unlit blending, full viewport, texture reset and preset zero. Compute offsets 2/W and 2/H at 004B329C and 004B3298. |
| 001C15C5 / 001C15C8 | Call virtual slot +04, then fetch node +04 | A callback can append to the current tail and extend this same pass. Do not cache next before dispatch. |
| 001C15D0 through 001C15F8 | Reset both cursors, limit, head and tail | Also reached when the gate is off. Retained pointers can be reused next pass. |

### Command records

The [atlas caller investigation](ATLAS_CALLERS.md#queued-image-ownership) connects image, UV and textured quad command fields to the wrapper pool and to the record reads during replay. AC08 tracks replacement and reuse.

The base table at 00356BD4 has a separate non-drawing second slot. The table below uses one allocation site and one constructor per concrete type. Several text producers share constructors. Sizes are bytes in hex.

| Type | Reserve | Size | Store | Vtable | Replay |
| --- | --- | --- | --- | --- | --- |
| viewport | 001BF51B | 1C | 001BF542 | 00356C0C | 001BDFB0 |
| scissor | 001BF59B | 1C | 001BF5C2 | 00356C14 | 001BDFD0 |
| line | 001BF61B | 20 | 001BF657 | 00356BFC | 001BE990 |
| solid rectangle | 001BF6AB | 20 | 001BF6E7 | 00356C38 | 001BE610 |
| image | 001BF73B | 28 | 001BF786 | 00356BDC | 001BE650 |
| image region | 001BF7DB | 34 | 001BF84F | 00356BE4 | 001BE6A0 |
| solid quad | 001BF8AB | 30 | 001BF91B | 00356BEC | 001BE8E0 |
| textured quad | 001BF96B | 34 | 001BF9DF | 00356BF4 | 001BE930 |
| callback | 001BFA3B | 14 | 001BFA54 | 00356C2C | 001BE000 |
| projected circle | 001BFC91 | 50 | 001BFCA9 | 00356C40 | 001BEC70 |
| circle | 001C034B | 1C | 001C037C | 00356C04 | 001BEB50 |
| console text | 001C1035 | 28 | 001BE460 | 00356C1C | 001BE9C0 |
| styled text | 001C0627 | 30 | 001BE4CC | 00356C24 | 001BEA40 |

### Six direct enqueue calls to 001BFA30

001BE000 calls the pointer at +10 with the argument at +0C. Keep the position of each callback relative to viewport, scissor and other draws.

| Enqueue | Callback | Work |
| --- | --- | --- |
| 00068850 | 00068830 | 000668B0 draws four XYZ, UV and color vertices with depth test enabled and writes disabled. Jump back to unlit blend state. |
| 00085217 / 00085227 | 00085160 / 000851D0 | Back and front effects layers. See FX12. 00117CA0 selects the layer and gates the update. |
| 000C0876 / 001EBEE4 | 001EB880 | Translucent caption panel with eight layout 18h vertices and a direct string draw at 001EBACB. |
| 001CD3E5 | 001CCBB0 | Jump with object 004CAC18 to 001D5FA0. Mask 1 gates work. Mask 8 selects the missing-movie path. |

The missing-movie branch requires both masks 1 and 8. The file miss at 001D62EC writes 8 alone. If both masks are present, the branch enqueues two rectangles at 001D60B8 and 001D60D6 and a string at 001D610C during replay. On the other branch, 001D6D30 services audio, waits for vertical blank at 001D6D38 and updates at 001D6D3F. When +58 is at least two, the code requests YUV enable, changes stage-zero addressing and depth, selects vertex shader 104h and binds a pixel program. Stage zero uses the texture selected from +E0 by +E8. DrawVerticesUP at 001D6E2D uses mode 6, four vertices at +EC and stride 18h. The code requests YUV off afterwards. 001D604F can supply a caption, drawn twice via 001D5F00. See the [movie audit](MOVIES.md) for decoder ownership, timing, surface pitch and the status 3 draw after release.

## Sprites, clip regions and coordinates

See [atlas ownership](TEXTURE_ATLASES.md) for the regional and menu wrapper tables, the League tournament path and the three Nordagh cases that store a Y origin of FFFFh.

0006FAC0 and 0006FC10 queue full and partial images via 001BFE90 and 001BFF30. 000714D0 submits a region directly through 00070D70. Full images carry a preset at +24. 001BE610 picks preset zero for a solid rectangle. 00071760 requests preset one for an additive image. Line and quad replay have different state writes. A replacement must preserve preceding state until the trace identifies which settings can safely be shared.

For a region, the command's wrapper is at +2C and the texture record at wrapper +10. The record gives origin +0C/+0E, logical size +18/+1A and allocation +9C/+9E. Each axis becomes `lo + local * (hi - lo)`, where `lo = origin / allocation` and `hi = (origin + logical) / allocation`. 001BE76F through 001BE7A9 overwrite the four input UVs at +1C through +28. Capture local and remapped values separately. The command and immediate paths both submit mode 6, layout 14h, four XY/UV vertices through 000700B0. See [texture upload](TEXTURE_UPLOAD.md) for the distinction between allocated and logical extents.

0006F520 applies X = x times [0037CDF8] plus [003AD0C8] and Y = y times [0037CDFC] plus [003AD0CC]. The fade at 0037CE00 scales the packed high byte below one. For text scale s, these are the inputs to 001C0590.

| Mode | X coordinate | Y coordinate | Requested scale |
| --- | --- | --- | --- |
| Ordinary | X/320 - 1 | Y/224 - 1 | s, s times 480/448 |
| 003ABF24 equals 1 | (X times 600/640 + 20)/320 - 1 | (Y + 16)/240 - 1 | s times 600/640, s |

000701D0 takes 448 - y - h before 0006F3E0 converts to integer pixels. The global scale and translation apply to the origin. The extents use their own resolution and inset factors. 0007021E applies the scissor immediately and 00070227 queues it again. 001AB170 does both for the camera rectangle. The scissor and viewport caches at 0037FFE4 and 0037FFF4 compare inputs before converting Y to H - y - h. Either zero scissor extent resets to 640 by 480. A cache hit can suppress a second device call.

000BF060 scales talk box X, width **and height** by W/640, with Y scaled by H/448. 001EB440 clamps to a centered fraction of 0.85 or 0.90 when 004E110C equals 2. Active letterbox logic then mixes pixel Y with the original height and limits near 67.2 and 380.8. 00183C20 resets scissor and draws bars with normalized height `0.25 * h * h * (3 - 2*h)` from the fill value, followed by an optional full-screen color.

## Font asset chain

Startup at 001CE970 supplies PermFontTXT and PermFontTGA to 001CF3B0, ensures slot 2 at 001CEB1D, then releases the input section handles. The permanent slot uses 0.62 on both axes. After renderer setup, 001CEB60 opens sysinit.pak. Calls load the catalog, acquire slot zero, load the prompt wrappers and release the pack at 001CEB81.

* The 17 slot definitions in config/fontdef.tok occupy indices 0 through 17 except 5. Each 0Ch-byte slot at 004CA7F0 stores a font pointer, name and use count. The ten distinct files serve several sizes. Four Tahoma Bold slots share the same metric file.
* All 17 sysinit members match the standalone BEC paths. They comprise the catalog, font.ptx, nine metric files, four talk icons, skillpoint.tga and shadow.tga. PermFontTXT at 005C4AC0 matches all 17,724 bytes of the standalone tahomabold.txt. PermFontTGA at 005C9000 contains tahomabold0.tga. The other nine pages are in font.ptx. All ten use PTTP format 4300h, raw mip field zero, dimensions 256 by 256 and 65,536 payload bytes each.
* 001D0EC0 searches the charset list at 004CA9F4. Its reference count at +20 is distinct from the slot count. 001D0660 reads tokenized metrics and resolves embedded or ordinary textures. Slots can detach and reacquire a charset. Trace section release separately from the lifetime of the copied data and texture objects.
* The other inspected payloads are LoadingScreenTGA and LoadingScreenIco, six standalone texture members of sysinit and 27 entries in saveloadmenu, mapgrid and variouspermanent. The two embedded loading images are PTTP 4100h at 512 by 64 and 256 by 64. The inventory establishes availability. A binding trace must identify actual selection and aliasing.

### Stored metrics and kerning

The charset holds glyphs at +08, pairs at +0C, page wrappers from +10, line height +24, page count +28, inverse metric scale +2C, baseline +30 and UV factors +34/+38. The font instance points to the charset at +08 and copies its inverse metric scale to +30.

| Glyph offset | Field | Use |
| --- | --- | --- |
| +00 through +03 | Four unsigned bytes | Atlas x, y, width, height |
| +04 / +06 | Signed 16-bit | Bearing offsets multiplied by inverse metric scale |
| +08 | Float | Advance before normalized horizontal scaling |
| +0C | Byte | Page index |
| +0D / +0E | Unsigned byte and unsigned 16-bit | Number of kerning entries and first index |

All ten fonts have 256 glyph records of 10h bytes. All rectangles fit page zero. There are 1,092 nonzero widths. Spaces can advance without geometry. 001CF560 copies the advance of zero to digit rows and clears their counts while retaining the original offsets. The CSV reflects disk values before normalization. Each kerning entry takes four bytes in memory with current byte at +00 and signed delta at +02.

The sum of counts matches each table length. **Five ranges still extend beyond the table.** The next three cases end exactly at its boundary. Rows below use decimal indices, with a half-open declared interval.

| Font | Previous byte | First | Count | Table length | Observation |
| --- | ---: | ---: | ---: | ---: | --- |
| bigBubba and bigBubba_xtra | 220 | 206 | 4 | 208 | Exceeds by 2, both glyphs have nonzero width |
| immi505 | 248 | 738 | 6 | 739 | Exceeds by 5 |
| immi505_xtra | 248 | 1010 | 8 | 1011 | Exceeds by 7 |
| trumpMediaeval_xtra | 146 | 106 | 3 | 107 | Exceeds by 2 |
| bigBubba and bigBubba_xtra | 221 | 207 | 1 | 208 | Extra probe at end |
| trumpMediaeval | 146 | 89 | 1 | 90 | Extra probe at end |

001CF630 requires flag 100h, a nonzero previous byte and a loaded glyph table. It zero-extends the count and tests for a negative value before the first comparison. On each miss 001CF677 decrements the counter and 001CF67D loops while nonnegative. That allows **count plus one** comparisons, even one for a zero count. A match returns early. The inspection tool checks only valid table indices. Actual reads during play remain unverified.

Two in-range probes distinguish inclusive search from a count-bounded implementation. In trumpMediaeval, B has zero count and index 0, where T has delta -3. In immi505, G has one entry starting at 161 and index 162 matches O with delta -1. Check `BT` and `GO` against the loaded table and pen position before deciding which spacing a replacement should preserve. The 1,408 extra candidates in the CSV include missing glyphs and control bytes. They are potential comparisons only.

## Text layout and inline packets

001C0590 defaults zero flags to 300h. The styled command contains XY at +0C, requested scales +14/+18, color +1C, line spacing +20, font +24, string +28 and packed control bits +2C. 001BE4C0 takes the lower three horizontal bits and the vertical bits from the next byte, then packs the style controls above them. 001BEA40 applies the captured state, draws, enables inline color again, resets scale to unit requests and restores alignment, base color and line spacing. Direct 000718B0 has different restoration behavior.

* 00070240 queues shadow then foreground, setting 004BC2A8 for the shadow. The offsets here are 2/W and 4/H. 001C0850 shares one string across three world-text commands and reads the outline offsets at enqueue. Check which replay last refreshed them. 001C1EC0 also registers Text2D, Text3D and Line3D.
* 001CFCE0 multiplies requested and base scales. Font flag 400h selects fixed divisors 320 and 240 for normalized scale +14/+18. Otherwise the divisors come from the actual half dimensions. With the flag set, UV padding per axis is `clamp(combinedScale - 1, 0, 1) / 512`. 001CFF50 also adds 1/512 to the lower V endpoint under the zero-padding unit-scale or nonfixed path. 001D1090 requests point filtering when the flag is clear or either scale is one, linear otherwise.
* 001D0370 calls 001CFFD0 for first-line width, maximum extent, height and count. Horizontal values 1 and 2 select right and center. Vertical 2, 4 and 5 select center, bottom and baseline. Measurement resolves zero-width non-space glyphs through 001CF450 before kerning. Drawing calls 001CF630 with the raw bytes at 001D1342, then applies fallback in 001CFDF0. Compare both decisions for accented text. The substitution table starts at 00358328 and case changes can follow.
* The page bind at 001D11A1 uses the first byte's page. A new multi-page asset needs explicit validation of rebinding. At 001D11B2 the requested count is four times the measured count. Each visible glyph writes four XY/UV/color vertices in top-left, top-right, bottom-right, bottom-left order.
* 001C1FC0 builds 32 layouts. Bit 1h selects 16 position bytes, otherwise 10h selects 8 and the default is 12. Bits 2h, 4h and 8h add 12, 8 and 4 bytes respectively. Layout 1Ch is five words per vertex. The 7FAh-word budget permits 408 vertices or 102 quads. 001C2389 rounds a capped reservation down to a multiple of four. 001C25C0 checks for a restart before a glyph. 001C24E0 uses actual cursor progress to form the non-incrementing 1818h packet and ends with method 17FCh and zero. See [push buffers](PUSH_BUFFERS.md).

### Tags and button icons

Literal CR and LF reset the pen and previous byte. `<<` escapes a less-than sign. Inline `<c RRGGBB>` and `<b>` select RGB or gold D8A856h. Closing tags restore base color. 001CF520 keeps base alpha, with RGB changes gated by flag 200h. A named prompt such as `<p Confirm>` is measured and drawn through separate parser paths.

| Names at 00380618 | ID at 00358298 | Texture | Logical size |
| --- | ---: | --- | --- |
| Confirm, Down | 0 | xbox_talk_0.tga | 16 by 16 |
| Cancel, Right | 1 | xbox_talk_1.tga | 16 by 16 |
| Menu, Up | 2 | xbox_talk_2.tga | 16 by 16 |
| Info, Left | 3 | xbox_talk_3.tga | 16 by 16 |
| SkillPoint | 4 | skillpoint.tga | 14 by 20 |

001CF5C0 compares only three bytes case-insensitively. Measurement passes a pointer into the source at 001D0088, while draw uses a terminated tag copy at 001D12AD. For the two-letter Up, check the third byte and lookup result on both paths. A failed lookup can still reserve space in measurement. Width lookup at 001CFC80 returns 16 on an invalid ID or absent wrapper, zero on a wrapper without a texture record.

Prompt advance is `2 * (logicalWidth + spacing) * normalizedScaleX`. Black base RGB suppresses staging while retaining the advance. 001D0530 forces white RGB with the base alpha. Up to 16 records of 18h bytes at 004CAA00 are flushed after the glyph batch. 001CFA60 snaps each origin to screen increments and uses a fixed quad extent equivalent to 34 by 34 at unit scale on 640 by 480. The skill-point texture has 512 bytes for a rounded 16 by 32 allocation. Keep storage, logical advance and displayed size separate.

## Paths outside ordinary replay

| Path | Static evidence |
| --- | --- |
| Console windows | 00182070 calls 001E0240. Page zero is bound from font 00481CE8. 001DEF60 walks circular rows of two-byte color and character cells. It expands two bits per RGB channel, draws a panel when enabled and submits separate batches for visible glyphs and the blinking cursor. This bypasses the string parser. |
| Loading | 00193500 gates on 0049C2E8 and a 32-unit interval or a force argument. The timed path jumps to present at 0019358E. 00193200 clears, draws a black background, renders three slot 7 text passes, emits a rotating textured quad and may call 0049C2F0. 0002FB00 separately draws a loading tip portrait and two slot 2 strings. |
| Disc error | 001AE795 during a read wait and 001CD4C6 after present call 001FA810. If object +148 is set, the loop presents, clears, acquires slot 2, draws two white lines directly and replays the queue. No exit appears on this branch. Leave this as static evidence unless an isolated trace already exists. |
| Diagnostic code | 001CDC80 draws colored bars and line geometry with layout 18h and a numeric label. 001D1460 formats a string and calls 001D1090. No direct callers were found for these two starts. Reachability is open. |

## Port comparison and next boundary

[game_resolution.cpp](../src/game_resolution.cpp) bypasses rectangle caches and patches specific resolution reads for credits, menu shadows, world outlines, loading bevels and a test banner. Five talk-box callers temporarily use 640 by 480. Letterbox handling resolves temporal antialiasing and widens edges to +/-1.02. Movie quad scaling also changes. Capture effective dimensions and states on both sides of these changes.

[text_buffers.cpp](../src/text_buffers.cpp) redirects eight formatting producers and replaces 001C0590 and 000718B0. It uses 16 KiB formatting buffers and a 64 KiB frame text area. The separate command capacity remains significant. The direct path restores scale and alignment but leaves the assigned base color. Log entry and exit state, including PC replacements that bypass original addresses.

For individual upgrades, preserve source package, page and slot identity, logical extents, bearings, advance, baseline, kerning and prompt mappings independently of pixel density. First compare unmodified assets and command order. Correlate UI12 with MV01 through MV12 in the [runtime test register](RUNTIME_TESTS.md) to verify playback order and state restoration before captions.
