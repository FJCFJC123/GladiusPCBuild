# Original Xbox full-motion video

**mw_sfd_start_ex at 0023B4C0 prepares the Sofdec player.** Its three callers supply the player in ESI. On the route used by the game, the file opens after this routine returns. The game converts a picture into a renderer-owned texture later at 001D6B60, while the player still owns the source picture. The game releases that picture before submitting the textured quad. Preserve that ordering when comparing renderers.

This extends the port's [movies and music notes](TECHNICAL.md#7-audio-movies-and-input) and the [UI replay audit](UI_RENDERING.md). The [function index](MOVIE_FUNCTIONS.md) records 78 new names, the preserved mw_sfd_start_ex name and 22 more bookmarks in default.xbe. The executable contains a MWSFD/XBOX Ver.2.24 build string dated September 3, 2002. Addresses, offsets, table slots, formats and masks below are hexadecimal. Dimensions, counts, rates and times are decimal. All playback tests [MV01–MV12](RUNTIME_TESTS.md) await runtime capture.

## Reproduce the static checks

```powershell
python -B tools/audit_movies.py path/to/default.xbe
python -B tools/audit_movies.py path/to/default.xbe --movies path/to/data/movies --bec path/to/gladius.bec
```

[The executable audit](../tools/audit_movies.py) requires the [build 5558 hash](GRAPHICS_AUDIT.md). It checks 259 direct calls, 209 other instructions, 17 player table words, 16 entries in three decoder jump tables, the Sofdec build string, timing constants, variant names and filename patterns. It compares all candidate E8/E9 transfers in .text to 0023B4C0, 001D5FA0, 001D6120 and 001D5D40 with the recorded sites. This byte scan cannot exclude indirect calls or establish execution.

[The optional asset scan](../tools/movie_assets.py) expects this retail sector layout, the movie directory and optionally the English BEC. It writes movie_video.csv and movie_audio.csv under build/graphics-audit. With --bec it also writes movie_subtitles.csv and movie_cues.csv. Use --out for a separate report directory per run. Reports contain identities, hashes, counts and timing estimates. No video, audio or caption text is exported. Field checks cover this set only.

## Objects and startup

| Base | Identity | Fields used here |
| --- | --- | --- |
| `M = 004CAC18` | Game movie object | +00 flags, +04 player, +08 service config, +28 player creation params, +58 last poll, +5C copied descriptor, +E0/+E4 textures, +E8 selector, +EC quad |
| `P = *(M+04)` | Sofdec player slot | +00 vtable, +04 live, +08 status, +40 decoder, +44 file stream, +60 service busy, +72 pause, +78 picture, +7C/+80 counts, +84 skips, +88 conversion context |
| `D = *(P+40)` | Decoder | +3C service flag, +40 current state, +44 request, +48 pause input, +958 outstanding picture flag, +998 settings |
| `X = *(P+88)` | Output context | +08 byte pitch, +0C output height |

0006DF41 calls 00035710 to clear the subtitle table and initialize M through 001D61C0. This sets up the performance clock, quad, DirectSound at M+14C, CRI file services, worker threads and AIX outputs. The service config begins with 59.94, 1, 1, 0. The game sets M+C4 to one and enables six outputs at M+AC through +C0. 001D62A1 registers 001D5D10 through 002116F0. That callback jumps to itself. Its reachability is unresolved.

MovieState_HandleState is reached through the state 5 table at 0033C0F8, slot +1C. 00101D13 calls 00035720, which can stop a previous active movie at 0003579D, builds the `$d\movies\%s` path and requests loading off through 001935F0. On the first state update, the game checks the active bit through 00035360. Input checks include masks 1080 and 2000 and an optional broader check. The finished bit is tested at 00101D77 via 00035350. Two routes lead to the same overlay routine.

| Route | Transfer | Ordering |
| --- | --- | --- |
| Movie state | 00101D80 → 00035300 → 001D5FA0 | If unfinished, the call precedes the final skip decision at 00101D87. A pending skip can still service a frame. |
| Queued overlay | 001CD3E5 → 001BFA30, callback 001CCBB0 → 001D5FA0 | The callback is appended before replay at 001CD3ED. It tests the current game flags when invoked. |

The two routes need separate event IDs. Static reachability does not establish two updates per presented frame. On exit 00101D89 calls 00035310, which tests mask 3 before stopping and requests loading on. 00101D92 requests the next state using the field at +14.

**Missing-file case.** A failed path check at 001D62E0 sets M flags to exactly 8 at 001D62EC and returns. 001D6710 also sets a five-second timer at 004CAC00. The first test at 001D5FA8 requires mask 1 before 001D5FB0 can test mask 8. The value 8 alone therefore cannot reach the panel and text enqueues at 001D60B8, 001D60D6 and 001D610C. Look for a later flag change before attributing that UI to an ordinary file miss.

## Choosing the movie, sound and subtitles

00035720 sets M+154 to one. For the five identifiers at 0037C5B8 (09S, 34S, 46S, 57S and 59S), it checks the value returned by 000421C0 from +4C. A result other than one selects zero. 00035974 and 001D6483 select the following pairings for a single SFD.

| M+154 | Sound suffix | English BEC lookup under data/config |
| --- | --- | --- |
| 1 | _M.aix | Movie-&lt;id&gt;_ENG.sbt |
| 0 | _F.aix | Movie-&lt;id&gt;_ENG_F.sbt |

M+25C starts from the option at 00394E19 and can be cleared when a file or parse fails. 00035510 clears 64 cue entries. 000355B0 reads the count and timed strings. 00035C15 installs 00035430 at M+260. The call at 00035C1F goes through 001D6710 to 001D62C0.

On a successful file check, the game sets flags to 1 and allocates the texture pair. M+28 starts with (1, 10000000, 640, 480, 3, 1). 00213B80 computes work size M+44. VirtualAlloc supplies M+40 and M+9C. 001D6393 calls 00214490, which installs table 003854E8 at 0021463A. The null-player branch frees work, but the continuation still reaches player calls. Record any observed failure separately.

For enabled AIX, M+A8 holds 3659E4h bytes of work and M+A4 holds the result of AIXP_Create_i(3, 2, …) at 001D6418. The game turns looping off, pauses, starts the selected file at 001D64B1 and requests M+150 times ten for each enabled output, −10000 otherwise. This establishes six output controls. Speaker routing needs capture.

1. Poll AIX through 00211BC0 until exactly 2. 001D6512–001D6533 repeats DirectSound work, a vertical blank wait, ADXM work and the poll. 001D657A disables the player's internal sound via mwPlySetAudioSw(P, 0).
2. 001D6587 calls slot +28 (0023B340) to pause P. 001D6593 calls slot +18 with P and the path. Run ADXM and poll slot +20 at 001D659F. The repeat path at 001D65B0–001D65CC performs sound work, waits for blank, runs ADXM and polls again.
3. Only a result of 2 exits this second loop. There is no local timeout or special exit for 4 at 001D65CC. 001D65D4 resumes P, 001D65ED resumes enabled AIX and 001D65F5 resets the elapsed-time baseline. Record naturally occurring stalls and errors without inducing a blocked run.

## Inside mw_sfd_start_ex

| Source | Player table slot and entry | Call to 0023B4C0 | Evidence |
| --- | --- | --- | --- |
| Filename | +18 at 00385500 → 0023B810 | 0023B5D8 | Validates P and path, calls 0023B5C0 at 0023B84E with P, path, 0, −1. ESI receives P at 0023B5C1. |
| Memory | +40 → 0023B660 | 0023B6BF | ESI receives P at 0023B661. Source setup uses P+EC through +F4. |
| Stream | +3C → 0023B6D0 | 0023B722 | ESI receives P at 0023B6D1. Sets P+C8 and P+DC before shared start. |

The game call above selects the filename slot. The other two are supported middleware routes with unconfirmed game use. A decompiler signature showing no arguments misses the live ESI input. The existing function name was retained and the register documented in Ghidra.

* **Before entry** 0023B5C0 (mwPlyStartFname) copies P+CC to P+C8 and calls mwSfdStop at 0023B5D3.
* **Reset** With D present, 0023B4CD calls 00213830. 002148F0 clears picture metadata, 00215B40 resets the optional stream at P+AC, 00215AF0 attaches it when applicable and 00215B20 clears counters. Reset and attachment failures report and return at 0023B4E6 or 0023B50D before writing status 1. The outer filename caller has no return-value check here.
* **Request** Clear P+7C and +80. 0023B52C calls 0023AFA0 to write D+44 = 3. 0023B553 calls 002390A0. Setting 2F, read at D+A54 through 00237A10, selects 0023AE90 if equal to one, leaving request 3. Otherwise the valid path writes 4 at 002390E5. Both valid paths set D+3C. Standby and start errors report and fall through.
* **Resume prior settings** 0023B57C reapplies P+72 through mwSfdPause. When P+70 is one, 00249460 requests link setting 31. Clear P+84 and +71 and set P+08 to 1 at 0023B5B6.
* **After return** 0023B5E3 calls 002376B0 to open the stream and saves the result at P+44. Null sets P+08 to 4. Success passes through sector seek 0024FFF0, read setup 0023B3F0, stream start 00237790 and, on success, 00250090.

Existing labels need context. 00212B00, named mwPlySetLimitTime, checks for null and returns P+04 for a non-null handle. 0023B090, named mwPlySfdStart, is called by pause and writes D+48 at 0023B0DC. The actual start request above is at 002390A0. These existing names remain intact.

## Why a poll can change while the game waits

001D62A7 calls 00212800. On first initialization it enables service at 00565E0C and registers callbacks. The supplied config +0C (M+14) is zero, selecting worker group 5 at 002128FD. The alternate at 00212904 would install the player sweep on main group 4. Verify the installed callbacks and thread order in each build.

| SVM group | Route | Work |
| --- | --- | --- |
| 2 | 002115B0 waits at 002A8900, then 002115C0 calls 0022CE00 → 0022CCD0 | 002128E7 registers 002364C0 through 00236220. Increment timing counters and conditionally call 00238320. 002115CC resumes the worker via 005B3C08. 002116A0 is a separate thunk to the same group. |
| 5 | 0021162B calls 0022CE70 → 0022CCD0 | 00236870 guards entry to 00236800. Sweep eight slots from 005B26A0 + 68 with stride 1B0. Check global enable, runtime +24, live P+04 and busy P+60 before 00236841 calls mwPlyExecSvrHndl. |
| 4 | ADXM_ExecMain_i at 00211A10 jumps to 0022CE60 → 0022CCD0 | Main service runs in the preroll and display loops. Keep its events separate from worker activity. |

002366C0 sets busy, requires P+04 = 1, calls 002396A0 at 002366F0 and, for a nonzero P+08, calls 00236660 at 00236714. The decoder and player update in sequence. The render loop can observe different values across a wait.

### Decoder state

002396A0 validates D, sets D+3C and passes D in EAX to 002395A0. The latter accepts initial states 1–4 with D+3C set and clears that flag. States 2–4 run preliminary channel work. Then 00239607 dispatches on D+40 through 00239680 and 0023965E stores the result. D+44 is a separate request.

| Current D+40 | Decision during service |
| --- | --- |
| 1 | Requests 2, 3, 4 or 6 select state 2. |
| 2 | 00239220 waits for 00238410, then calls 00238D00. Request 2 stays in 2, request 3 selects 3. Requests 4 and 6 use 00238D50. Success dispatches channel 7 operation 6 and selects 4. Failure selects 3. |
| 3 | 002392A0 handles requests 2 and 3 directly. Requests 4 and 6 retry 00238D50. Failure stays in 3, success dispatches the same operation and selects 4. |
| 4 | 00239380 checks termination, including channel 7 operation 7. The path through 002393E3 writes state 1 and request 6. If 00239380 returns zero, 00239310 tests phase +95C and can forward a change to 0023AFD0. A zero result from this phase check with request 6 selects state 6. Otherwise the code reloads the current state. |

00238410 checks settings 5 and 6. An enabled setting requires a nonzero result from at least one of 00248EC0 and 00248F00 for its respective channel 6 or 7. 00238D50 normally allows state 4. When D+9D0 and +9AC are nonzero, +F24 is zero and signed +F40 is below +A4C, the decision depends on 00238710. Record those inputs before assigning timing or buffering units. A direct transition from state 2 to 4 is possible.

### Player state and game flags

00236660 moves P+08 from 1 to 2 when 002379B0 reports D+40 equal to 4 or 6. On a later service of state 2, 002363B0 checks termination, services the additional-info stream at 00215F30 and clears user stream state before writing 3 for decoder state 6. 00236420 checks P+44 and +4C streams and can write 4 on error.

Slot +20 is 00212B80. An invalid player returns 0. A valid P+08 other than 2 passes through. For stored state 2 only, D+40 equal to 4 or 6 returns 2, another nonnegative result returns 1 and a negative result returns 4. 001D6630 polls this slot at 001D66B4 **after** the frame work below.

| Returned status at M+58 | Effect in 001D6630 | Signed draw test at 001D6D44 |
| --- | --- | --- |
| 0 or 1 | Store poll result without replacing game flags | Skip |
| 2 | Set flags to 1 | Enter draw path, even if no new picture arrived |
| 3 | Set flags to 2, release through 001D6120, then store 3 at 001D66E5 | Enter with the texture slots cleared on the normal release path |
| 4 | Set flags to 4 without the immediate release used for 3 | Enter with the current selector and slots |

**End-of-movie edge.** 001D6D48 is a signed less-than branch. After status 3, 001D6E12 can therefore load a null texture, followed by SetTexture and DrawVerticesUP. The release loop clears both pointers. Check the actual final binding, submitted pixels and next presentation before deciding whether this affects visible output. Keep this case separate from an explicit skip and a status 4 error.

## Picture ownership and YUY2 submission

1. **Allocate** 001D6BC0 builds two one-level, 640 by 480 linear format 24h headers at 004CAE80 and 004CAE94. 00215510 calls XGSetTextureHeader, allocates physical memory, registers it and tracks the bytes. The size function at 00215280 uses the 4 at 00565ED0, yielding 640 × 480 × 4 / 2 = 614,400 bytes per texture. Both are locked and filled in 64-byte groups with 80108010h. M+E8 starts at zero.
2. **Acquire** 001D6D30 runs DirectSound work, waits for vertical blank at 001D6D38, then calls 001D6630. After ADXM and optional AIX service, 00215130 calls 00238BE0. Channel 6 operation 0B via 00248E60 acquires a picture. With P+54 zero, the loop can release and reacquire up to P+1C times if 002321D0 returns one. P+84 counts these skips. A null result bypasses conversion, quad rebuild and release, retaining the selector. The player is still polled.
3. **Describe** The accepted picture goes to P+78 and increments P+7C. 00214D40 builds a 40h-byte frame record with picture at +00, format +04, width +08 and height +0C, plus timing and type.
4. **Write** 001D6B60 XORs M+E8 with one **before** the lock, selecting +E4 first on a fresh pair. 001D6B83 calls 002AE0A0 for level zero, whole rectangle, flags zero. 002B37C0 checks resource use and resolves the [lock layout](TEXTURE_STATE.md). 001D6B9A passes the returned byte pitch and decoded height via 002158D0 to 0023DCF0, which writes X+08/+0C. 001D6BA6 passes the frame and locked pBits to 00216080.
5. **Convert** 00215F70 builds an intermediate descriptor despite its ARGB label. 0023F240 tests for special composition through 0023F080. Its ordinary format 3 route reaches 0023EC50. Modes 11h, 101h and 1001h reach 0023E400, which uses nonzero output pitch and height or falls back to descriptor values. Direct packing at 00255700 → 00255580 interleaves plane bytes with MMX in pairs of rows. The table path at 00256110 calls 0025C890, which returns one unconditionally in this build. It takes 00255740 and returns. The alternate 00255C10 call is bypassed. The second caller at 00256160 has the same gate. Actual mode, channel order and edge padding need frame samples.
6. **Release** 001D668E rebuilds the quad. 001D66A3 copies 16 dwords into M+5C. 001D66A5 calls 00214B10. When P+7C exceeds P+80, this releases P+78 through 00238C40 (channel 6 operation 0C), increments +80 and copies it to +7C. Treat the saved descriptor as metadata. Its pointer does not extend the decoder picture's lifetime.

### Quad and downstream state

001D5D40 uses the supplied dimensions to center the origin in 640 by 480. The XY span and texel UV span remain 640 by 480. Each XY position gets a −0.5 bias. 001D6D30 consumes four 18h-byte vertices at M+EC. A different source size therefore needs separate checks of source crop, allocated extent, UV span and display position.

| Site | Original request and downstream evidence |
| --- | --- |
| 001D6D71 | Cached YUV enable at 004E25BC. 002A67C0 writes 002C5650 and calls 002A6060. Method 0290 includes the 10000000h bit when enabled. Compare the other control bits separately. |
| 001D6D97–001D6DDE | Request 3 in stage-zero address slots 002C51D0 and 002C51D4, dirty bit 1 at 002C51C8, and depth off. Cache checks can suppress writes. Inspect effective sampler state at draw. |
| 001D6DE8–001D6E1B | Vertex shader 104h, pixel program from [005247B0] + 18h, stage zero from M+E0 + 4 × selector. 002AA4C0 handles linear methods 1B10 and 1B1C. Its null path includes a 1B0C zero and dirty mask 4800h. |
| 001D6E2D | DrawVerticesUP(6, 4, M+EC, 18h) through 002AD680. Follow deferred state and the 17FC, inline 1818, 17FC sequence in the [push buffer audit](PUSH_BUFFERS.md). |
| 001D6E49–001D6E4F | Request YUV off, then 001BD500(1) rebinds 004E27D4 for stage zero and resets wrapper tracking. Compare the next caption and sprite to establish remaining state. |

## Caption clock and teardown

001D5FA0 samples 0018E8D0 and converts elapsed ticks through 0018EBA0 **before** 001D601C calls the video routine. It caps the delta at 0.66 seconds. After the video call, enabled captions with a callback use that delta at 001D604F. Capture this clock separately from decoded timestamps, audio samples, display blanks and actual presents.

00035430 adds the delta to 003945EC. The count is at 003945E8. Each entry at 003945F0 + 8 × index contains a start time and a BString pointer. The routine scans from max(0037C5E8 value, 0) to the end. A cue is active from its start inclusive to start + max(2 seconds, 0.12 seconds × length) exclusive, using the 16-bit length at BString +0A. Each match replaces the previous candidate. 0037C5E4 receives the last match or −1 and 0037C5E8 only advances. In an overlap, an older cue can be skipped permanently once the newer one wins.

A returned string goes through 001D5CB0 with scale 1. M+158 holds the scale and M+15C is the 256-byte caption area. 001D5F00 uses font slot 3, drawing black at (0.01, 0.71) through 001D5F74 and white at (0, 0.70) through 001D5F8C. Compare effective font state with the [UI text path](UI_RENDERING.md).

* **Explicit stop** 001D6780 clears caption fields. When mask 8 is clear and P exists, it calls slot +1C (0023B2F0) and then 001D6120. It sets game flags to 2. A natural status 3 calls 001D6120 directly inside the frame pump.
* **Shared release** Destroy enabled AIX at 00212000 and free M+A8. Call P slot +14 (002143B0). The stop path at 0023B270 synchronizes through 002367B0, including up to ten vertical blank waits at 00236620 for busy service. Clear M+04, untrack and free work at M+9C, then jump to 001D6AD0. For the texture pair, 00215650 resets bindings, waits for use and releases physical backing. 001D6AF1 clears each slot.
* **Shutdown** 0006E547 → 000352F0 → 001D5CE0 drops the worker reference through 00211890, calls the platform stub at 001D6AC0 and transfers to 00211410 for file services. Check final joins separately from per-movie stop.

## Local asset evidence

The two local movie directories produced identical reports and hashes for all 45 media files. Treat these as copies of one set. Neither supplies independent disc provenance. The subtitle lookup used one local Xbox BEC.

| Input | Checks and results |
| --- | --- |
| 20 SFD | 2,048-byte packs. Strip packet headers and concatenate E0 payloads before counting picture start codes across boundaries. All 120,731 E0 packets together contain 24,601 pictures (1,682 I, 6,606 P, 16,313 B). Every per-file count matches its CRI tag. All sequences are 640 by 480 with rate code 4 and CRI rate 29970. |
| 25 AIX | One M file per movie plus the five F variants. Each has three stereo tracks at 48,000 Hz. Segment and embedded ADX sample counts agree. The scan checks packet spans, track order within each stream, 60,204 numbered packets and termination. |
| 25 English subtitle lookups | 16 hits, 9 misses, 177 cues, longest 51 bytes. 57S has 16 M cues and 19 F cues. The nine misses are 11U, 13V, 28V, 31U, 43U, 78SA, 78SB, 78SC and goldguy. They are absent at the tested keys. |
| Estimated cue windows | 134 intervals extend past the next cue start using disk byte lengths. This count assumes runtime lengths match disk bytes. Playback also depends on the scan index and elapsed clock. |

For planning only, subtract AIX samples / 48000 from SFD picture count × 1001 / 30000. Seven pairings differ by over 100 ms in magnitude. They are 01S (+0.171 s), both 09S (+1.702 s), 43U (+0.103 s), both 59S (−0.568 s) and 66U (+0.228 s). This compares nominal asset durations. End padding, actual clock drift, skip behavior and visible or audible truncation require observation.

## Compare with the existing PC port

| Source | Comparison needed |
| --- | --- |
| [game_resolution.cpp](../src/game_resolution.cpp) | 001D632B and 001D6332 change M+30/+34 in the player work parameters. The movie texture and fill sizes also change. Both quad callers are redirected to scale XY around the half-pixel bias. UVs keep the original extent. |
| [d3d_resources.cpp](../src/d3d_resources.cpp) | LockRect drains work, derives linear pitch from Size, marks the texture dirty and returns Data plus offset. Compare pitch, written area and content generation at every reuse. |
| [d3d_render.cpp](../src/d3d_render.cpp) | Format 24h reads Y0, U, Y1, V. Conversion uses integer BT.601 coefficients and a luma offset of 16. The PC upload can update in place, estimating the read extent from maximum UV plus two and rounding the width to a pair. Check edge samples and YUV-off state. |
| [d3d_core.cpp](../src/d3d_core.cpp) | A 59.94 Hz timer and 50 ms bounded event wait replace the Xbox blank mechanism. Relate worker wakeups to presents, especially when a picture repeats. |
| [cri_lock.cpp](../src/cri_lock.cpp) | The port wraps the live check and service of each of 16 audio slots at 0022B640 under its CRI lock. Compare skip and teardown ordering across threads. |

For a later individual asset upgrade, keep the movie ID, audio and caption variant, picture dimensions, destination pitch, texture generation, display rectangle and timing evidence together. Compare original assets first. A larger texture alone changes neither the recorded UV span nor the player's selection and caption rules.
