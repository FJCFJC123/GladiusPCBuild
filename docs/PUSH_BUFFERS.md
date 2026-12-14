# Push buffers, inline draws and GPU progress

Static analysis of the original 5558 XBE. Addresses, offsets, masks and method numbers are hex. Counts are decimal. See [geometry buffers](GEOMETRY_BUFFERS.md) for the VB and UP paths and [runtime tests](RUNTIME_TESTS.md) for PB01–PB07.

## Three distinct observations

1. An engine writer can fill the CPU command stream directly. The shared cursor and limit at 002C5670 and 002C5674 are device +0 and +4. See [direct constant writes](GRAPHICS_AUDIT.md#push-buffer-writes-outside-the-sdk).
2. EndPush at 002ABE30 stores the supplied cursor. KickOff at 002ABE90 separately publishes a position to the GPU channel. Several draws can precede that publication.
3. GPU progress is observed through the channel read position, markers and completed fence times. Distinguish those from both CPU writes and publication when attributing a stall or deciding when a resource can be reused.

## Engine inline draws

Renderer_SelectInlinePrograms (001C21C0) uses mask 4 to choose a pixel record, caches the layout and uses its low five bits to index records at 004BECF0. A conditional selection passes 0050AF4C to SelectVertexShaderDirect. Several decompiler signatures in this group misidentify a stack argument as a return address around CPUID and RDTSC. The findings use the packet stores and cursor arithmetic. No calling convention changes were made.

Each fixed writer emits one color word at 194C, a primitive at 17FC, a non-incrementing 1818 array and a closing zero at 17FC. Total reservation includes seven words beyond the array. The compiled code swaps the low and third bytes of the color at 004BF10C. The layout selector is 10 for the shorter payloads and 14 for the longer ones.

| Entry | BeginPush call | EndPush call | Primitive | Array words | Total words |
| --- | --- | --- | --- | ---: | ---: |
| 001C25F0 | 001C260C | 001C26A0 | Quad from rectangle corners | 8 | 15 |
| 001C2700 | 001C27DF | 001C28B3 | Rectangle with four words per vertex | 16 | 23 |
| 001C2910 | 001C292C | 001C29D8 | Quad with four XY pairs | 8 | 15 |
| 001C2A40 | 001C2B1F | 001C2C0B | Quad with four words per vertex | 16 | 23 |
| 001C2C70 | 001C2C8C | 001C2D0C | Two-point line strip | 4 | 11 |

The variable batch at 001C2340 selects a per-layout limit and width, reserves at 001C23C2 and can include a color packet. It saves the array header location at 004BECEC and initializes payload start and cursor at 004BEBCC and 004BEBD0. At 001C24E0 the final word count is (cursor − header address) / 4 − 1. The routine fills the 1818 header, closes 17FC and commits at 001C2563. When the signed counter at 004BEBD8 is below four, 001C25C0 ends and reopens a batch using the remaining count and current layout. Separate wrappers at 001C2150, 001C2170 and 001C21A0 also reach the reservation or commit APIs. The last appends a closing pair and tail-jumps.

## Reservation, wrap and submission

Initialization at 001EE1C5 passes 180000 and 8000 to 002AE800, which stores them at 002C7E24 and 002C7E20. This request corresponds to 1.5 MiB and 32 KiB. Capture later overrides and actual ring bounds.

* BeginPush at 002ABE10 prepares VB state with base zero, adds one word to the request and tail-jumps to BeginStateBig. At 002AC320 EAX retains the current cursor if cursor + 4 × words is strictly below limit + 200. Otherwise each of the half-segment and full-segment requests is raised to at least 4 × words + 204. MakeSpace at 002AC310 uses the two segment values directly.
* MakeRequestedSpace at 002AC1D0 handles recording separately. In the main ring, +24 and +28 hold start and end. Near the end it can cap the reservation or, if the minimum no longer fits, save the used span at +40, write a jump to (start AND 0FFFFFFF) + 1 and restart at the base. 002ABA60 samples channel +44 with the CPU alias bit set. Outside the ring it can reuse the cached position at +58 or reconstruct it from the marker shifted right five.
* If the read position overlaps the proposed region the code walks segment history and calls BlockOnTime with mode 8 at 002AC2BE. The new limit is the reservation end minus 204. Device flag 800 during a draw defers a fence by setting 1000 and kicks immediately. Otherwise it calls SetFence(3) then kicks. Draw exit can consume the deferred request via SetFence(1) at 002ADC1C, 002AD7DA or 002AD91C.
* KickOff selects the current cursor or the saved main cursor at +76C while recording. The hardware path executes SFENCE, sets and polls mask 10000 at register base +100410, then writes the low 28 cursor bits to channel +40 at 002ABEE8. Flag 2000 selects separate software bookkeeping.

## Fence records and notifications

SetFence at 002ABFB0 writes eight words. Preserve the entire header when logging. The first header 0004A310 includes subchannel 5 and method 0310. Its payload combines the packet address shifted left five with the low five time bits. Method 1D70 carries the time. Two 1D90 zero pairs reserve patch space.

Device +60 holds 64 time/address pairs indexed by (time >> 1) AND 3F. Flag 1 also records a pair through the segment table at +44 with index +34 and mask +38. The routine clears +3C, advances time at +2C by two and kicks unless flag 2 is set. It returns the previous time.

BlockOnTime at 002AC060 compares unsigned distances from current time to the requested and completed values. The completed value is read through +30. A request for current time can cause SetFence(0). 002ABBD0 takes time in EAX and searches recent or older segment records. 002ABCD0 resolves the read cursor and 002AB820 computes remaining bytes after accounting for wrap.

A distance of at least 2400 can enter the notification path. The callback at device +19EC can alter the decision. The path can patch the reserved words with 0110 zero unless mode 8 is set, plus 0100 value 5. After flushing at 002ABD50 it checks distance again. At least 2000 can lead to an event wait. A shorter distance can restore both pairs as 0100 zero and poll completion. The callback on the polling path receives the mode OR 80000000. Record which branch actually executes.

The method 0100 path at 002B4706 dispatches through 002B4410. The low five bits select one of 14 table entries at 002B4644 after subtracting one and checking bounds. The upper bits supply payload. Case 5 signals an event, 6 and 7 share a callback path, C and E pass a pointer to the fixup routine, and D indexes 20-byte records at 002C58D0. C and D decrement 002C56BC. Event object identity, callback targets and timing remain runtime questions.

## Recorded push buffers and fixups

| Entry | Observed behavior |
| --- | --- |
| 002B01F0 CreatePushBuffer2 | 24-byte header. Inline data follows the header and sets the Common sign bit. External data has its own allocation. Capacity at +10. |
| 002B0280 BeginPushBuffer | Prepare VB state, wait for resource, hold a reference, save main limit and cursor at device +768 and +76C. Set +760 to the resource and +764 to zero. Redirect cursor to Data and limit to Data + capacity − 204. Set recording flag 4. |
| 002AC1DF recording overflow | Accumulate bytes used at +764 and restart at Data. The overflow total matters even if the last partial recording fits. |
| 002B02F0 EndPushBuffer | Prepare VB state, call 002B0380 for conditional zero padding via 0100, include four return bytes in Size at +0C, restore main cursor and limit, clear flags 84 and release the held reference. Nonzero overflow returns 88760829. Success dirties FF7F7F. |
| 002AFF50 RunPushBuffer | Inline mode copies (Size − 4) / 4 words through 002AD390. External mode uses a jump, a return location at Data + Size − 4 and immediate or deferred patching. The recording branch uses notification E. |

BeginFixup at 002B0C90 stores the active fixup in 002C7E1C and snapshots its used offset. StartFixup at 002AFD30 returns a direct destination when inactive. Otherwise it advances used bytes by eight plus payload length, checks capacity and writes byte length and destination offset. EndFixup at 002B0CC0 appends FFFFFFFF if space permits. 002AFBC0 installs the return jump, optionally applies records under mask 20000000, copies trailing bytes and follows linked work records. A processed link becomes FFFFFFFF.

**Reachability remains open.** The wrappers at 00219240, 00219270 and 00219280 reach create, begin and end respectively. The scan found no direct E8/E9 or literal reference to these wrappers or to 002AFF50. The different nested-buffer API at 002B0430 has a literal at 005DF8FC. A literal can be table data. These searches cannot exclude computed calls or prove that an API runs.

## PC comparison and reproduction

In src/d3d_core.cpp the PC capture buffer is 8 MiB. Reservation drains pending words and may rewind. EndPush stores the cursor and drains. The decoder forwards method and count through src/d3d_render.cpp to src/d3d_program.cpp. Inline data accumulates until 17FC zero, then the current declaration determines stride and topology expansion. The decoder returns early for a header with either low bit set, and the outer drain advances its parse cursor to the requested end. Establish whether such a header reaches this path before inferring dropped work. CreatePushBuffer2 exists in src/d3d_resources.cpp. BeginPushBuffer and EndPushBuffer are stubs in src/d3d_stubs.cpp. The port table has no replacement for 002AFF50.

Run `python -B tools/audit_push_buffers.py ..\Protius\default.xbe`. The hash-gated script checks 65 direct calls, three tail jumps, selected constants, every word position and packet boundary in the five fixed writers, and the 14 notification targets. It does not evaluate vertex values or run GPU commands. Reference counts search relative transfers in .text, D3D, D3DX and XGRPH and literal addresses in file-backed sections. Local reports are push_edges.csv, push_draws.csv and push_references.csv under build/graphics-audit. Other branch descriptions are manual instruction findings.
