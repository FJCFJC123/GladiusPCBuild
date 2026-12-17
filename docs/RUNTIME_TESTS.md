# Renderer runtime test register

All rows below are **pending**. This is a capture plan for a later logging campaign. No hooks or logging changes are installed by this pass. Add IDs as further subsystems are mapped. Keep the original-XBE and PC results separate for each ID.

## Evidence shared by every test

Record build hashes, branch revision, instrumentation version, source (original XBE, PC port or derived replay), scene, run ID, frame, thread, monotonic event number, draw ID, caller VA and stage where applicable. Within one run, assign a resource lifetime ID on creation or first sight and increment its generation on reuse or content change. Track source asset identity when available. Raw pointers are local to a run.

Record state changes and skipped commands in order. At each draw link the last effective bindings, shader versions, constants, vertex declaration, targets and dirty flags before and after resolution. Preserve raw words alongside decoded values. Keep a dictionary of repeated definitions and matrices, with full values on first sight and changes. Record lost events, unsupported probes and sequence gaps. Mark affected intervals inconclusive.

For the original, correlate API events with final submitted method words, including computed headers and replay. For PC, capture replacement entry arguments and the actual draw-time resources, samplers, shader IDs and constant buffers. Replaced Xbox routines may never execute on PC. If only PC evidence is available, leave the original side open. Pair captures using scene, pass, asset, geometry and draw order, then check context manually where draws diverge.

## Texture tests

See [texture state](TEXTURE_STATE.md) for field definitions and instruction addresses.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| TX01 | 001EF07A and 001EF0C5 before comparisons, including skipped commands. Record stage cache, candidate, object +74, context +CE4, Data, Format, Size and content generation. | Identify the alternate resource. Find same-pointer content changes and whether the next draw sees them. |
| TX02 | 002AA4C0, 002A8770 and draw. Record old/new objects, references, descriptor +0C, cached +770, dirty word, 1B00/04/0C/10/1C per stage and 1E70. Include null, rebind, switches and codes 2A–31. | Compare effective dimensions and modes with the last full bind. Determine whether SwitchTexture ever needs different Size or stage flags. |
| TX03 | Creation, level query and upload. Keep raw container words, requested level, actual dimensions, pitch, slice, data extent and PC upload strides. Include tiny compressed mips and padded rows. | Compare 002A8F40, 002A8FB0 and 002B32C0 results at the same level. Establish which values reach the upload. |
| TX04 | 002B3540, 002B37C0 and 002B3860. Record face, level, rect or box, flags, base-relative offset, depth, returned pitches and lock/unlock generation. | Check 128-byte face alignment, shrinking depth, partial regions and whether later draws consume updated data. |
| TX05 | 002B60E0. Snapshot slots 0–12 and 28, WRAP, device +964, cached control and emitted 1B08/0C/14. Include negative bias, anisotropy, bump and disabled stages. | Reconcile signed quantization, filter lookup and enabled control with the effective PC sampler. |
| TX06 | 002A5B00 or equivalent inline writes. Include selected input, slot 28, device +94C, 1964, 03C0 group, declaration and actual PC coordinate source. | Distinguish supplied and generated coordinates. Check whether a stubbed setter affects a draw. |
| TX07 | 002B64B0 entry and stage loop. Record early-exit fields, slots 21/28, input widths, dispatch key, source matrix, 0420 and 06C0 payloads. Count unexpected keys separately. | Compare all 16 lanes per enabled stage with texture_matrices.csv. Check projected output and whether disabled or skipped paths retain stale state. |

## Geometry buffer tests

See [geometry buffers](GEOMETRY_BUFFERS.md). Capture upload events before the first rendered frame and keep lifetime IDs across scene transitions.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| VB01 | 002199D9 before fixups, 0021948C, 00219494 and copy completion. Record archive hash key, block and entry offsets, sentinel, source hash, count, stride, physical allocation, registered Data and post-copy hash. | Join stored XRND streams to live resources. Distinguish new uploads, reused headers and alternate constructors. |
| VB02 | 001EF5E0, stream zero comparisons near 002111C7 and 0021A8E7, SetStreamSource and reset 002198B0. Track entry chain, old and requested pointers, strides, offsets, generations, skipped calls and dirty bits. | Check same-pointer skips and residual bindings when changing between single and paired streams. |
| VB03 | 002B7230 and effective PC input layout. Capture all declaration words, remap bytes, base vertex, 16 stream tuples, methods 1760 and 1720 series and first/last referenced vertex offsets. | Compare effective per-attribute addresses and formats. Exercise both 28-byte layouts, 24, 32+6 and 36. Record nonzero offsets and bases. |
| VB04 | 001EF36A, 00211215, 0021A91B and final submission. Save primitive, ordered index hash, extrema, count, cursor alignment, 17FC/1800/1808 boundaries, PC cache decision and expanded topology hash. | Reconstruct the original sequence across splits. Compare winding and degenerates after expansion. Include odd tails and large draws. |
| VB05 | 002B73D0 and VB/UP transitions. Record first offset, copy runs, input stride, 1818 payload hash, indexed gather and subsequent 1760 writes. Count hits on 002AD7F0 and 002AD930 separately. | Check packed attributes and restoration of VB state on the next draw. Mark missing paths unseen. |
| VB06 | Lock, wait, fence and 00219BE0 teardown. Track Common, lock flags, timestamps, 1710, wait mode, fence ID, last draw, free and subsequent address reuse. | Verify synchronization and content invalidation across reloads. Distinguish recycled addresses from the same resource. |

## Push buffer and GPU progress tests

See [push buffers](PUSH_BUFFERS.md). For each ring keep a generation number across wraps. Record CPU reservation and commit, channel publication, observed read position and completion as separate events. Keep raw headers, subchannel, method, payload count and increment mode. Join to VB04–VB06 where relevant.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| PB01 | Five fixed writers at 001C25F0 through 001C2C70. Capture caller, layout key, color, declaration, primitive, 1818 count, payload hash and committed size. | Check the 11, 15 and 23 word packets and resulting PC vertex counts and topology. Attribute each writer to a scene or mark unseen. |
| PB02 | Variable begin, end and restart at 001C2340, 001C24E0 and 001C25C0. Record requested count, layout width, remaining counter, header and payload offsets, computed count and draw ID. | Reassemble split batches. Compare payload length to stride and detect skipped, duplicate or incomplete primitives. |
| PB03 | Cursor changes at 002C5670, reserve slow path, wrap and 002ABEE8. Capture configured sizes, bounds, request, selected cursor, channel PUT/GET, direct constant writes and segment history. | Account for submitted intervals across wraps. Separate direct writers from API pairs and recording redirection. |
| PB04 | SetFence and draw exit. Capture time, flags, packet offset, device flags 800/1000, history indices, kick and completed time. | Confirm which active draws defer insertion and whether completion precedes reuse. Correlate with VB06. |
| PB05 | BlockOnTime and 002B4410. Capture target, mode, both distances, callback address and mode, patch words before and after, notification value, event identity, wake and elapsed time. | Separate early return, polling and event wait. Match case 5 to the actual event and count callbacks 6/7. |
| PB06 | Create, begin, end, RunPushBuffer, nested execution and fixup APIs. Capture caller, resource ID, Common, capacity, Size, overflow, HRESULT, replay mode, jump destinations, fixup count and C/D/E events. | Establish reachability independently per API. Check return links, overflow and applied patches before comparing PC stub behavior. |
| PB07 | PC drain and decoder, including early returns. Capture parse range, rewind generation, last fully consumed offset, first unexpected header, remaining count, active program and emitted draw IDs. | Check whether any submitted words are skipped, including after a jump or call header. Compare equivalent draws even when native packet boundaries differ. |

## Framebuffer and presentation tests

See [framebuffers and presentation](FRAMEBUFFERS.md) for addresses and device fields.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| FB01 | Boot and mode changes. Log video flags, standard, input options, retries, final parameters and allocated surface descriptors. | Which modes, pitches and sample factors actually occur? |
| FB02 | At both depth header writes, binds and draws, join Data to depth generation, pitch, dimensions and format. Probe 001CD5F0 and its caller. | Which aliases reach a draw and which depth writes do they consume? |
| FB03 | On target switches record old/new color, depth, parent refs, timestamps, cached pitch and methods 0208–0214, 0290, 030C and 032C. | Does detachment preserve color and suppress depth access across restoration? |
| FB04 | For split views, UI and resize record cache hits, Y inversion, constants BF–BD, device viewport, scissor count, exclusivity and final edges. | Where do constant-only transforms and hardware clips diverge? |
| FB05 | Capture clear requests, target formats, viewport, rectangles, flags and packed 1D98/1D8C words. Compare untouched border pixels and stencil. | When does a full-view PC clear differ from Xbox coverage or values? |
| FB06 | Watch writes to 004E2891 from startup. Correlate both reads with 004E22FC, CopyRects, quad inputs, swap, clear and rebind. | Is the optional pass active and which scenes depend on its output? |
| FB07 | At scale changes and Swap record requested/effective factors, bias, flag 4000, flags before/after expansion, triangle vertices, filter, rotated addresses and restored state. | Which frames copy, flip or bypass the copy and what is sampled? |
| FB08 | Join swap counter, callback, parity fences, waits, notification, pending flip, VBlank count and display-start address to the source frame. | Which submitted image reaches scanout and how long is it queued? |

## Resource lifetime tests

See [device and resource lifetime](RESOURCE_LIFETIME.md). Assign separate IDs to headers, allocations and views. Record caller-supplied storage and physical address aliases.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| RL01 | Startup, failed creation if observed, reset and shutdown. Capture device +934, output pointer, ring and record sizes, allocation results, pending flips, tile removal and cleanup order. | Which paths run and which allocations survive each transition? |
| RL02 | Register and accounting modes 0–5. Capture call stack, header, base, original offset, format, requested and actual sizes, tags and counter deltas. Include 002155B0 and 00215490. | Which setup paths run and who owns supplied storage? |
| RL03 | Surface creation, AddRef, Release and internal transitions. Log child and parent Common, timestamps, view range, binding and last draw. | Does a parent survive until the last public and internal uses of every view? |
| RL04 | Texture locks at all five direct sites. Capture flags, mip, rectangle, pitch, returned offset, written range and subsequent upload. | Do nonzero origins or alias flags affect pixels consumed by a draw? |
| RL05 | BlockUntilNotBusy and 002AC390. Record owner, binding state, wait mode, requested and completed times, wait duration and PC drain. | Which locks or frees actually wait and how does unbind order affect them? |
| RL06 | Texture pair, embedded texture and XRND cleanup across reloads. Log reset, wait, accounting, physical free and first reuse in order. Include 00215690. | Are aliases still in use on reuse and do counters balance by allocation generation? |
| RL07 | Destruction at 002AE2B0. Capture type, high bit, private-data callbacks, distinct header/data frees and PC ownership membership. | Which backing allocations are freed by SDK, engine or parent and which headers outlive them? |

## Texture upload tests

See [PTTP texture loading and upload](TEXTURE_UPLOAD.md). Join archive key and entry offset to runtime name, hash, texture record, allocation generation and draw.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| TU01 | Log PFHD entries before relocation, cache lookups and insertion. Track FFFFFFFF offsets and the 28 layout mismatches through repeated scene loads. | Which resident records satisfy these lookups and can a sentinel reach a copy? |
| TU02 | At 001797D3 and 001EC833 capture current owner, hits, header copies, input and transformed rectangles, UVs and sampler addressing. Include all 13 bounds cases. | What does the one-pixel excess mean for sampling and which parent survives reload? |
| TU03 | Capture logical and allocated dimensions, format, levels, computed bytes, lock address, actual destination and per-level checksums after copy. | Do rounded dimensions and padding agree with the submitted texture? |
| TU04 | Compare Xbox level range, sampler LOD, derivatives and PC resource descriptors during distant draws. Include the smallest BC levels. | Are omitted levels selected and does output change at distance? |
| TU05 | Trace 001EC880 and 001EC960 through wildcard lookup, pending flags, raw input, alpha classification and source release. | Which sources bypass the bundle cache and what formats actually reach this path? |
| TU06 | Capture all four XG swizzle helpers with caller, source and destination layouts, pitches, extents and next consumer. | Which D3DX or indirect conversions execute during gameplay? |

## Material assignment tests

See [XRND materials](MATERIALS.md). Preserve archive key, XRND chunk index, geometry, list, submesh, material, pass and program offsets before relocation.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| MA01 | First load, repeated load and two instances of one model. Capture 00219C40 flags, source and instance arrays, command pointers and writes through 001E4430 state records. | Which programs and commands are shared and which can change per instance? |
| MA02 | At 0020B0C0 and 001E42D0 log original names, normalized names, table order, indices before and after remapping, overrides and wrapper identities. Include 06FEE041 and variant swaps. | Which duplicate or variant wins and does table order change the result? |
| MA03 | For NO_TEXTURE include +C, 004CF130 slot zero, wrapper +10, stage cache, context +CE4, actual switch and next draw. Compare PC mesh editor selection. | Does the draw use fallback, a live slot, an override or prior state? |
| MA04 | At 0021983A and 0020E810 log raw key, geometry +60 bytes, cache hit, source hash, declaration, assembly result and later splice. | Which generated variants reach the device and how often are they reused? |
| MA05 | At opcode 09 join original index, resolved pixel record, key, bind suppression and final draw. Exercise indices 3, 7 and 8 with both texture stages. | Which program and sampler combinations are effective? |
| MA06 | Link opcodes 08 and 0C, interpreter return, trailing state, direct draw sites including 00211215 and repeated-program batches. | How many draws occur per assignment and which paths consume streams with no embedded draw? |

## Skeletal pose and skinning tests

See [skeletal pose and palette submission](SKINNING.md). Join skeleton generation, controller, model instance, animation time, selection mask, submesh, palette slot and draw.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| SK01 | At 001A6F60 and first neutral pose capture SKEL order, flags, hierarchy, local rotations, translations, +70 and +30 matrices. | Does bind composition reproduce the original positions and unit normals within measured error? |
| SK02 | Sample single keys, transitions and loops. Log track time, channel descriptor, packed and float keys, interpolation fraction and resulting joint values. | Which decode and blend paths run and how do they handle missing channels and opposite quaternion signs? |
| SK03 | Record selection and culling masks, skipped updates, callbacks +24/+28/+2C, scratch pose and +3C/+38 generations before and after 001A4D20. | Which joints refresh, inherit prior data or bypass parent composition? |
| SK04 | Capture +160 source, alternate 004F89F0 path, palette bytes, cache hits, reservation and submitted 1EA4/0B80 words across consecutive draws. | Do skipped writes preserve the intended joint matrices after palette and batch changes? |
| SK05 | Compare selector, generated declaration, actual streams, raw weights, signed references, chosen constants and transformed positions and normals on Xbox and PC. | Do all three observed influence widths agree at bind pose and during movement? |
| SK06 | During equipment changes follow mount record, resolved joint, +3C and +40, point queries and final attached object transform. Include missing names and mirrored poses. | Which transform and frame drive each attachment and what happens when the named joint is absent? |
| SK07 | Exercise camera changes, distant actors, LOD and visibility changes. Track mpCamera, culljoint, early return and first visible frame after a skip. | Do animation time, pose generation, camera and rendered geometry remain synchronized? |

## Equipment and visibility tests

See [equipment and visibility](VISIBILITY.md). Join the parent, equipment record, child, controller and model generations to the camera, pass, submesh and draw. Include rejected attempts.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| VI01 | Equip, swap and remove during loading. Record state +15, names, signed +16, map +1C and flags +14. | Identify unresolved mounts, deferred records and independent child draws. |
| VI02 | Rotate and scale a rigid attachment. Record joint pose, mount matrix, instance +08 and published world and scale. | Verify multiply order and flag 4 reuse across frames. |
| VI03 | Swap skinned attachments. Record matched and missing joints, child inverse binds, pose and skin slots before and after, inherited world and palette reads. | Check skipped writes for stale slots that reach a draw. |
| VI04 | Move across each frustum plane. Log center source, radius, six distances, pose and draw flags, +54 around virtual +30 and rigid reject result. | Distinguish pose suppression, callback effects and sphere rejection. |
| VI05 | Sweep in both directions and teleport across several levels. Log set, thresholds, distance, divisor, override, maximum, previous and resulting level. | Check hysteresis, clamping and any state shared across instances. |
| VI06 | Play and reverse events 3 and 4. Record name lookup, target, +58 or +1C, model +38, LOD mask and submesh +30. | Reconstruct exclusions through submission, including rows shared across levels. |
| VI07 | Exercise the four mixed-type assets during face changes and LOD transitions. Capture STYP index, resolved bit, selected geometry and visible output. | Compare original and reader name assignments for all 283 candidate rows. Record actual visual differences separately. |

## Render queue and transparency tests

See [render queue and transparency order](RENDER_QUEUE.md). Assign each flush a sequence number. Join queued entries by flush, insertion index, payload generation, pass and camera. Track rejected and skipped entries separately.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| RQ01 | Visit A-only, B-only and mixed assets. Capture immediate flag, override bit, both counts, controller and call site. | Explain direct, deferred and mixed submissions per object. |
| RQ02 | Move camera across near and far boundaries. Capture both centers, radius, unclamped distance, scale, conversion and final key. | Separate range rejection from clamping and compare key transitions to LOD. |
| RQ03 | Overlap draws with equal keys, including mixed types. Log entry order, head, link, replay index and final draw order. | Verify descending keys and reverse insertion ties, including bucket zero. |
| RQ04 | Reuse models and controllers between enqueue and flush. Record world, skin generation, LOD and dynamic masks at both times. Include CB2C10B1 wing. | Determine which changes reach each replay type and check visible selection. |
| RQ05 | Change cameras, viewport and scissor within a frame. Track all four counts, indices, matrix flags, constants and reset. | Check initialization, saturation, changed-only updates and carryover across frames. |
| RQ06 | Visit dense geometry including AB030581 if available. Record type, accepted and rejected counts, world slots and total entries. | Distinguish per-object and per-index pressure and measure observed high-water marks. |
| RQ07 | Alternate type 2 materials and transformed draws. Capture stream, command pointer, cache resets, blend factors, cull, depth test and write mask. | Verify state at each actual draw and after flush. |
| RQ08 | Follow queued quads after bucket replay. Capture group order, alpha scaling, binding, inline begin result, restarts and cursor cleanup. | Verify pass order, effective blending and any retained work on failed begin. |

## Scene lighting, environment and fog tests

See [lighting and fog](LIGHTING.md). Join each scene load, camera, pass, model generation and queue entry to shader selection, constants and actual draws. Capture the original first where available. Record PC lighting mode, sun relight, specular, rim and effect lights separately.

| ID | Trigger and extra fields | Decision from the trace |
|---|---|---|
| LF01 | Load a standard scene and one with all three directional colors black. Log token values, +154 angle, +15C gate, list order, flags and masks. | Check whether zero-color slots persist and identify list rebuilds. |
| LF02 | Load a known LGM and scene BCEA28C1. Trace requested and resolved paths, hashes, both reader results, count and scene +2C. | Resolve candidate FFBFE69D or establish fallback behavior. |
| LF03 | Move a unit through overlapping volumes and onto boundaries. Log joint index, world XYZ, fallback height, signed tests and first hit. | Compare the actual sample point and selected volume against the file-order test. |
| LF04 | Enter, leave and cross between colored regions, then pause. Record time step, blend state +00 through +14 before and after, switches and descriptor colors. | Identify the previous-hit writer, interpolation rounding and any tint persisting across objects. |
| LF05 | Trigger effects with light overrides. Capture table index, RGB, direction and weight writes, 004E1138 before and after list builds and after teardown. | Establish override lifetime. Compare PC particle lights separately. |
| LF06 | Observe type 2 light records and local-light list traversal if reached. Log node provenance, center, distance, radius, 004E1128 and cursor across objects. | Verify producer reachability and count reset. Keep unseen paths open. |
| LF07 | Compare immediate, replayed controller and indexed draws. Capture descriptor order, packed words, registration table, variant, instruction budget and splice outcome. | Correlate selection with VS01 and VS02. Check standard key 02448901 and ambient-only key 1. |
| LF08 | Compare successive objects with different worlds and equal keys. Capture inverse world, dirty flags, logical c91, c39 through c45 and the write at 001EEEDD. | Verify linked W values and any first-vector overwrite before shading. |
| LF09 | Rotate and scale a mesh using selector E with a reflective texture. Capture source normal and W, c76–c78, c80–c83, generated texture coordinates and selected sampler. | Check environment mapping under scale and the PC normal-based coordinate path. |
| LF10 | Load 021B0209, 664EC0AC, EBFB3CD3 or FD06AD57 and a normal-range control. Log SCALE, COLOR, BACKCOL, range before and after 001BDA90 and slots 92–97. | Verify 1,1 becomes 1,300 and identify later state changes. |
| LF11 | Compare rigid and animated meshes at several depths. Log generated fog expression, input position, clip W, 02A0–02A8, 029C, 09C0, 0288 and final pixel output. | Separate the original coordinate, PC substitution and final combiner contribution. |
| LF12 | Cross time and cloud transitions on the world map, including DuskDawn/Clear. Record parsed tags, row index, +F0 before and after, transition endpoints and applied states. | Determine how COLOR is handled alongside FOGCOLOR and whether prior values carry over. |

## Joint shadows, reflections and off-screen passes

Follow the [shadow and reflection audit](SHADOWS.md). Keep capture IDs shared with FB02, FB03, FB06, LF09 and PS01 where the same events supply both answers.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| SH01 | At startup, model changes and console edits, log PAX records in list order, normalized stem, selected attribute, set pointer and pair count. Include both necklace entries, missing values and NoShadow. | Which entry wins in use, and when does an empty set or missing wrapper prevent submission? |
| SH02 | At 001E2F50 record retained names, controller skeleton generation, both raw lookup returns and final four-byte records. Include Valens, Scarab and both Dark Earth variants. | Compare exact hits, deliberate repeated joints, one missing name and two missing names with shadow_pairs.csv. |
| SH03 | Move an actor on slopes, stairs and jumps. Log +116, +1F0 callback input and result, +60, ground, world Z, +5C, both integer conversions and all batch arguments. | Check cached height reuse, plane bias, fade, negative gap and the cutoff at gap 2. |
| SH04 | Load a scene with type 7 objects and props. Correlate PROP mask 2 writes and reads, scene visibility, controller, height query, instance list links and teardown. | Which prop flags reach the scene path and when are instances drawn, skipped or freed? |
| SH05 | Capture the +3C joint matrices and +40 transform, XY endpoints, plane, packed alpha, UVs, inline offsets and submitted vertices for a moving pair and a coincident pair. | Verify the diamond, stretched corners, permutation, vertex count and effects of stale pose data. |
| SH06 | At 001E3A00, 00178DF0, inline end and next draw record texture path, wrapper, fallback, filter, alpha test, blend, depth, cull, shader and state changes. Compare actor and scene cleanup. | Identify effective texture aliases, alpha rejection and state persisting into later draws. |
| SH07 | During program creation and first bind, log manager generation, indices 0 through 10, definition hashes, +4 template addresses, cursor advances, cache decisions and submitted packets. | Check key reuse and the conditional 0288 group. Which generated programs reach a draw? |
| SH08 | For pixel 8 capture both textures and samplers, base alpha, normal, c76/c77, fog and RGB. Trace group A indices 56 in 2DDAC93C, 18 and 24 in 3C68F992, 20 and 27 in 015E15D4, including skipped predecessors. | Are both bindings inherited on those five assignments, and does base alpha suppress reflection as expected? |
| SH09 | Watch command 07, slot 21, 001EE230 and SetTransform indices 2–5. Record projected bit, W, matrix changes, vertex constants, pixel mode 1E70 and later texture reads. | Distinguish projected UV division, normal-derived coordinates and dependent samples. |
| SH10 | Watch 003805C0 and 004E2891 writes from boot, entry to 001CD5F0, 001CD960 and 00209620, color/depth generations, camera matrices, clears, copies and later samples. Compare PC sun shadows and Fresnel options separately. | Identify any live off-screen producers and consumers, verify pass order and test whether the port suppresses the original blob when enabled. |

## Particle systems and visual effects

Use the [effects audit](EFFECTS.md) and local fx_*.csv reports for candidate names and addresses. Assign stable IDs to the catalog entry, source variant, definition, handle, instance, packet, group and node. Link each child to its parent and each draw to the active camera and layer. Share the underlying events with RQ08, PB02 and TU01–TU05.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| FX01 | Cold and repeated catalog loads, late registrations and battle transitions. At 000848E0, 001AD900 and 001E5F50 record active pack generation, requested path, resolved member, cache hit, dictionary generation and text fallback. Sample the four react aliases and the two catalog rings. | Which of the 57 differing files actually use BRF, text or an earlier cached asset? Do the extra puddle packets execute? |
| FX02 | At 00087860 and 00086C60 record alias hash, bucket, returned entry, load flag, references, state, child type, success and time to first fire. Follow missing child candidates and transitions through shutdown. | Distinguish an unloaded alias, pending dependencies, failed lookup, disabled firing and a genuinely empty definition. |
| FX03 | Fire at a fixed position, on a moving actor and through both matrix paths. Record joint name, both lookup returns, parent generation, source pointer, copied values, root +58 and child +44 per update through detach. | Check joint fallback, launch zero copying, retained pointers and movement after parent removal. |
| FX04 | At 001B1820, 001B96A0 and 001B0F90 capture update guard, all three clocks, state, flags, count, delay, accumulator, launches, child validity and destruction. Include pause, low frame rate and count 255. | Test the split clocks, count cap, state 2 versus 3, first update after spawn and cleanup between render passes. |
| FX05 | Capture envelope mode, endpoints, bend, time, scalar collapse, random state 004CA344 and evaluation outputs. At 002015E0 record lifespan, FX_RATE, +88, +6C, group and node allocations and actual births. | Check the two emission budgets independently, including zero lifespan, fractional carry and the sampled 162 versus 324 rate if reached. |
| FX06 | From 00085210 and 00085220 through 001BE004 and 001AF8E0 record FIFO order, callback, camera, viewport, selector, argument, noDraw_fx, handle mask, skipped instances and restoration. | Locate main, back and front layers relative to quad replay, text and menus. Can instances without handles draw more than once? |
| FX07 | For all six walkers record list links, birth sequence, material ID, pointer sort key, family, filter decision, virtual target, return, actual vertex count and batch ID. Include overlapping equal materials and Blank FX. | Compare update and draw order, newest-first ties and mixed return counts against the final draws. |
| FX08 | At 001B0A40 and 001AF580 record draw type, angle, input position and size, camera +270, aspect, depth, W, four corners, color, UVs and begin or restart result. Include 4:3 and wide menus. | Check rejection, shape, rotation, batch boundaries and the alternate camera path. |
| FX09 | At 00202C00, 00202AC0 and 00201050 record atlas fields, start time, UV rectangle, node age, lifetime, lag, both points, clip decisions, widths and color deltas. Check zero speed, short lifetimes and a depth crossing. | Reconstruct streaks and reconcile survivors with emitted quads. If testing a multi-frame sheet in a derived replay, report it separately from retail observations. |
| FX10 | At 002058D0, 002054D0, 00208510 and 00207130 log branch, samples, seam, layout, vertices, primitive and restarts. At 001B6DB3 and 001B6180 log shared mesh timestamp, PAX or PAN identity, matrix, animation and model call. | Verify ring and lightning topology and whether shared mesh assets advance once per clock value across instances. |
| FX11 | Track 00084B90 through texture lookup, 001B2560 and 001B2650. Record path and bundle hash, name, generation, dimensions, first-level hash, previous material, stage wrappers, presets, flags and final blend, alpha, depth and cull state. | Resolve blob1.tga, water.tga and the 11 path misses. Check cache skips after a stage change and the final depth-write override. |
| FX12 | Correlate PB02 packet spans and RQ08 with the PC hooks at 001CD3B3, 000851A9 and 000851EF. Record aspect changes, sun and SSAO passes, in_fx, G-buffer target and t4, soft fade mode, TAA boundary and restored state. | Separate PC postprocessing from Xbox geometry and determine which families and menu layers actually receive depth fading. |

## UI, text and overlay tests

See [UI rendering](UI_RENDERING.md) for the command table, original font assets and byte-level tests. Retain each pass's command offsets and string IDs until presentation. Use derived replays for artificial limits and keep them separate from retail observations.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| UI01 | Menu, dialogue and movie transitions. At 001BFA30, 001C1550, 001C15C5 and 001C15C8 record gate, head, tail, node, next before and after, table, callback, argument, append and reset sequence. Include inlined appends and any existing missing-movie trace. | Reconstruct FIFO order including additions during callbacks. Correlate FX12 and distinguish disabled resets from an empty list. |
| UI02 | Busy HUD and long valid strings. Record requested length including terminator, cursors at 00380008 and 004B42A0, limit 004B42A4, command size and success of each reservation. Model exact fill and one byte either side offline. | Separate formatter limits, text use after command failure and command exhaustion. Compare PC formatting and text area replacements. |
| UI03 | Menu regions, rotated images, additive images and panels. Track wrapper generation, +10 record, origin, logical and allocation dimensions, UVs before and after 001BE76F through 001BE7A9, direct 00070D70 and final vertices. | Detect double remapping, wrong cropping or inherited blend, depth and culling state. Compare matching direct and queued draws. |
| UI04 | Scroll a clipped view, switch cameras and reopen a menu. Track 003ABF24, author transform, actual W/H, integer rectangle from 0006F3E0, immediate and queued copies, caches at 0037FFE4 and 0037FFF4 and final device values. | Reconcile both Y conversions, rounding, zero extents, cache hits and PC bypass with visible edges. |
| UI05 | Dialogue near each corner, credits and entering and leaving a letterboxed scene. Record talk box input, width-scaled height, safe-area mode, clamp, active bars, 001CD417, fade, temporal resolve and edge pixels. | Compare 640 by 480 and widescreen placement and verify whether bar and fade coverage changes at the port hooks. |
| UI06 | Startup, first use and unload. Track embedded section lifetime, sysinit members, slots including 2 and 7, shared charset +20 count, attach and release, digit normalization, page binding and upload generation. | Establish whether slots share modified metrics, when pages survive section release and which package supplies each texture. |
| UI07 | Measure and draw BT in trumpMediaeval and GO in immi505. Record raw and fallback bytes, previous byte, flag 100h, original and loaded index and count, table size, visited indices, delta and pen. For naturally observed boundary rows record attempted indices only, without reading beyond the table. | Compare zero-count and count-plus-one behavior with bounded metrics. Separate raw byte kerning from fallback differences and flag unresolved reads. |
| UI08 | Multiline, centered, accented, shadowed and outlined strings. Record 001BEA40, 000718B0, 001D0370 and 001D1090 state before and after, alignment, baseline, spacing, alpha, offsets, filter, UV padding and last offset refresh. | Match measured bounds to actual vertices, compare direct and queued restoration and isolate PC offset changes. |
| UI09 | Compare all nine named prompts including Up, a black shadow, color tags and mixed text. Record three comparison bytes, ID, width, advance, 004CA9E0 count, staged color and post-glyph draws. Use 15, 16 and 17 icons in derived replay. | Check parser differences, cap, suppression, snap, skill-point dimensions and order relative to glyphs. |
| UI10 | Compare 101, 102 and 103 visible glyphs with spaces and prompts in a derived replay. Track layout, reservation, consumed vertices, restart at 001C25C0, cursor delta, 1818h count and closing 17FCh. Include separate console cells when available. | Reconcile actual payload with measured count, restart boundaries and corner order. Link PB02 and distinguish each console glyph batch. |
| UI11 | Stream assets, change loading tips and return to gameplay. Log 00193500 timing and force flags, 00193200 clear, slot 7 bevel passes, rotating quad, callback, slot 2 tips and 001BD030 present. Identify 001FA890 only in pre-existing error traces. | Separate loading presentations from normal frame replay. Check resets, binding changes and PC loading offsets without triggering a disc error. |
| UI12 | Start, skip and finish a captioned movie. Record 004CAC18 flags, vertical blank, +58, +E0 textures, +E8 selector, dimensions, pitch, YUV, filters, depth, program, four vertices and caption callback. Include the next ordinary sprite. | Correlate video frame selection with presentation and caption ordering. Check state restoration, resolution changes and missing-frame behavior. |

## Movie playback and presentation tests

Expand UI12 with the [Sofdec and YUY2 audit](MOVIES.md). M is the game object, P the player, D the decoder and X the conversion context. Correlate each movie instance with worker events, acquired pictures, texture writes, audio samples, caption ticks and presents. Keep polling samples lightweight and record dropped events.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| MV01 | From 00101D13 through 00035C1F, capture movie ID, 000421C0 result, M+154, resolved paths, M+25C, callback and counts. Exercise both 57S variants and a movie with no English table. | Match SFD, sound and caption selections to the asset reports. Check for stale cues and option changes across opens. |
| MV02 | At 001D6393 capture M+28 params, work size, slot and table. From 001D6593 through 0023B5E3 log receiver, ESI, path, pause, D+A54, D+44, P+08, P+44 and report sites. Tag memory and stream callers if seen. | Establish which source entered mw_sfd_start_ex, which request won and when a stream became available. Separate reset failure from open failure. |
| MV03 | Record 00212800 config, callback registrations, 002115B0 blanks, 002115CC wakeups, groups 2, 4 and 5, P+04/+60 and 002366F0. Include PC event timeouts. | Identify the service thread and ordering that advance each player. Check whether a blank can release both service and display waits. |
| MV04 | Sample each change at 002395A0 and 0023965E, including request, previous state, 00238410, 00238D50 inputs, +95C, channel 7 operations and return values. Correlate 00236660, P+08 and slot +20. | Distinguish direct 2 to 4 transitions, waits in 3, termination and filtered poll results. Explain each change observed in preroll. |
| MV05 | At 001D64B1 through 001D65F5, record AIX status, six volume values, sound switch, pause changes, blanks, status polls, 0022B640 slot activity and first samples. Compare 09S and 59S through natural end. | Measure actual audio and video start and end times, output routing, waits for status 2 and treatment of unequal durations. |
| MV06 | At 00101D80 and 001CCBB0 record flags, caller, skip input, enqueue, replay, 001D601C and the next present. Include requested state and loading transitions. | Count updates per displayed frame and any work after input. Detect a queued callback running after a direct stop. |
| MV07 | At 00215130 log channel 6 operations 0B/0C, P+1C/+54/+78/+7C/+80/+84, D+958, picture type and timestamps, copied descriptor and 00214B10. Include empty and repeated frames. | Balance accepted and discarded picture ownership. Check whether an empty poll reuses the previous texture without a write. |
| MV08 | Link 001D6BC0 allocations to 001D6B83 locks and 001D6BA6 writes. Record pair selector, data, pitch, format, height, X+04/+08/+0C, chosen converter, row checksums and small edge samples. | Compare first slot, alternation, padding, byte order and conversion choice with the PC upload. Check texture reuse after a resolution change. |
| MV09 | At 001D6D44 through 001D6E4F record M+58, 0290, address, filter, depth, programs, stage zero, quad, UV, inline packets and next caption or sprite. Compare PC dirty generation, converted extent and matched pixels. | Check half-pixel placement, borders, color range and state restoration. Separate a requested bind from effective draw state. |
| MV10 | At 001D5FDA, 001D604F and 00035430 record raw and capped delta, cue clock, BString lengths, both indices and font slot 3 draws. Include overlapping 57S cues, skipped pictures and the closing cue. | Determine clock source, interval endpoints, last-match behavior, cue suppression and caption ordering relative to video and sound. |
| MV11 | Compare natural completion and early skip at 001D66E0, 001D67AD and 001D6120. Track busy waits, sound slots, work and both textures through 001D6AF1, 001D6E12 and the next presentation or restart. | Confirm whether a null stage-zero draw follows status 3 and whether it affects a visible frame. Detect duplicate releases or surviving worker references. |
| MV12 | Use existing failure traces or passive observations of 001D62EC, null creation, report calls, status 4, prolonged preroll and 001D5D10. Track flag changes, both 001D5FA0 guards and exit or retry. | Establish whether mask 8 ever coexists with mask 1, whether the message queues and which path recovers or keeps waiting. Mark unseen branches open. |

## Portrait, HUD and queued image callers

See [atlas callers](ATLAS_CALLERS.md). Join these events to AT01–AT09 using the same wrapper, record and page generations.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| AC01 | Start a new game. Record bundle preload results, active pack, token file source, class name, HEADICON, 003A894C, final path and class +2C at 000614FB. Include Boss, Orin, an override with .tga and the final class. | Check the NONE skips, default and override routing, coalesced names, cache hits and the actual first consumer of each class wrapper. |
| AC02 | Visit town and wilderness screens. Capture current town +1C, arena +20, formatted paths, results at 0009D12E and 000B1554 and wrapper +10. Include one location lacking a named image and record the fallback lookup. | Distinguish a requested default, an archive hit, a cache hit and an empty or substituted image. In particular resolve shopkeeper_default. |
| AC03 | Run pedbeachwalker, pedofferingplate and scene53s_x. Log SCB key, code offset, receiver, final string popped, callback, path test at 000C03AF and wrapper +3C through 000C0B04. Include a computed argument and an unmatched name if reached. | Verify script variable assignments, subtitle routing, actual filenames and missing portrait behavior. Separate calls that never dispatched. |
| AC04 | Open talk boxes across all four regions. Record frame array index +1D8, any class mask override, top, middle, bottom and border pointers, portrait and alpha. Trace both replacement at 000C02BD and teardown at 000C13D0. | Determine when region and class choices diverge and which queued draws outlive a changed portrait. |
| AC05 | Page through school details, switch entries in both directions and exit. At 0014D320 record entry +08, +0C, +10, old and new panel +18, draw branch, pool movements and teardown at 0014D285. Include an empty entry. | Determine whether a portrait survives a skipped load, when an overwritten wrapper retires and whether another owner releases it. |
| AC06 | Trace common images, HUD setup, battle exit and reentry. Compare 004184D4 and 004184D8 with the B and X slots, guard 00418814, both meterDef wrappers, cursor flags and 003D387C before release, after release and at next read. | Distinguish pointer aliases from independent wrappers sharing a record. Check whether any uncleared slot is read before replacement. |
| AC07 | Exercise normal, weak, critical and status swing segments. Record source range, +18 path, list order, generated span, image +1C and record at 000124C7 and draw. Compare with 00065570 and 001685A0. | Establish when the segmented path is used, which images are shared and when each set retires. |
| AC08 | Queue full images, explicit UV regions and textured quads before switching menus. At enqueue, dispatch, inline bind and emission record command address, wrapper generation, +10 record, +74 header, +78 Data, logical rectangle, UVs, 0041E640 and 0041E648. Log free list reuse, replay gate, tail additions and resets including suppressed replay. | Classify unchanged, released, reused, rebound and discarded commands. Establish whether an old draw can see a new image before choosing a lifetime policy. |

## Atlas pages, aliases and interface changes

See [atlas ownership](TEXTURE_ATLASES.md). Join AT01–AT09 to TU02 and CT04–CT07. Track a generation for each wrapper, record, page allocation and bundle. Keep cache hits and successful draw submissions as separate events.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| AT01 | During startup and first use of each of the 11 bundles, log PFHD index, +10, 0041E644 before and after, file +30/+34, record +94/+98, +1C, five +74 words and cache hit. Include a second page and a repeated request. | Which page supplies each alias and which records actually enter the file list? Can an owner hit precede a new alias miss? |
| AT02 | Enter and leave Shop twice. Capture 0041890C through 0041891C, four calls from 0015DCFA to 0015DD73, queue mode, record +08, PTX +30, final detach and subsequent drain. | Do wrapper slots select PFHD 2, 3, 1, 5? Which headers share Data and when does the second page leave the list? |
| AT03 | Open School with the battle HUD atlas already loaded if possible. Track hud2_SP_lg_blue.tga in 1B2C9B41 slot 90, A60AB03C slot 30 and D446143E. Record +94, page, corrected UVs, count changes and the post-exit HUD bind. | Does School reuse the HUD record? Does this affect release of either page or ownership accounting? |
| AT04 | Switch regional menus, enter School with each campaign lead, then return. Capture +4C/+50 at 00394DD8, 0041864C, 0037E57C, 00418478, background pair, regional slots, the drain at 0012057A and any outstanding UI commands. | Which regional set is active before and after School? Can a queued command retain a released or reused wrapper? |
| AT05 | In Nordagh League inspect 7FF76CCB slots 60–62. Join 00418878/7C/80 to 0014060D and 00139197. Capture +0E as raw bits, local and transformed UVs, sampler addressing, filtering, header and sampled boundary rows. | Is FFFFh consumed as 65535 on a live draw? Is the expected top edge sampled or is an alternate record used? |
| AT06 | Compare the ten right-edge exceptions with in-bounds neighbors on the same page. Log source X, width, normalized endpoints, final vertices, clipping, wrap or clamp and the last two sampled columns. | Does the last logical column depend on sampler behavior or a different representation? |
| AT07 | Follow Steppes scroll bars and gutters between 0266756B and CD3033C7. Include a cold path if observed. Capture name hash, active pack, expanded file path, source format, wrapper +0A, +94 and header Data. | Which of atlas, standalone or Main Menu records wins, and when can a later request select a different source? |
| AT08 | Observe unload with unrequested aliases, multiple wrappers for one name or a surviving alias. Track final +08, +30 before and after 00179D0B, +94 clears, file +0C, queue flags, last GPU use and storage return. | Can +30 diverge from live wrappers? Is storage reclaimed while still referenced? Record ordering before classifying a defect. |
| AT09 | During League setup log current town at 00410D90, +1C/+20, path and existence at 0013A3B3, wrapper 00418870 and release. Capture the comparison at 00142680, office +2A mask 2 and subsequent draw, including the 0.4 factor. Include an absent path only if reached naturally. | Which of the 44 arena keys actually enter this menu? Distinguish lock artwork, arena icon, faded draw and an absent wrapper. Check for reuse after a town change. |

## Shared texture loading and release

See [shared textures](SHARED_TEXTURES.md). Record a generation for each file, wrapper, record and allocation so reuse of a pool address cannot join unrelated lifetimes. Collect naturally occurring requests. Keep the original load order.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| CT01 | Start before 001BDE09. Track the resolved common path, BEC key 8A7F1F21, file +0C/+14, output arguments and every PFHD slot through 00179763. Include slots 0, 17 and 18 and any earlier cache owners. | Does startup install the 17 shared records before first use? Do the two zero rows add references to F798E2EF? |
| CT02 | Load Valens No Amulet if present. Join 8208A4AE and B5BD42BA to slots 3 and 5, hashes 1B9E1C29 and D80C0044, wrapper +10, record +74, XRND object +04/+0C, stage, header and first draw. Include 001797A8 on any FFFFFFFF miss. | Do the eye and straps reach the shared storage? Distinguish a cache hit, a binding override, a skipped draw and any unexpected constructor entry. |
| CT03 | Compare an Orin A2AA8445 eye, a 39D8C22B eye and D2B40AD5 teeth with ordinary matches. Include the 16-wide skygold case 368801EC. Log PFHD dimensions and levels, record dimensions, header, UVs, sampling state and actual mip data source. | Which metadata governs sampling for the 28 mismatches? Does any consumer adjust the binding for a smaller declaration? |
| CT04 | Reuse a PTX with and without output tables. Record file hit at 001DCFB9, 00179494 branch, +14 mask 400h, model +08/+18, wrapper creation/copy/release and texture +08. Include immediate and deferred polling. | Is a new table built on model reuse? Which requests skip the walk, and does a retained wrapper keep the record live? |
| CT05 | Pair OA06 with 0017A620, 0017A580 and 001ECBA0. Trace hash 588C037C in both load orders, including overlapping previews, last reference, removal, next insertion, queued destruction and first bound digest. | Can a different payload win before the old allocation is freed? Identify the earliest change in record identity and the first draw using it. |
| CT06 | Observe standalone 001DD0C0 releases and model 001E48E0 separately. Capture file path, +24, +2C tag, each walked name and hit, PFHD names, pre/post counts and any common file release through transitions and shutdown. | Are individual releases balanced, including repeated no-output requests and empty names? How long does the preload remain resident? |
| CT07 | At 001CD566 and other drains log queue entry/time, flags, async completion, atlas +30/+34, record +94/+98, +1C mask 200h, +8C, header +78, GPU wait and storage return. Include unload while pending if observed. | What defers cleanup and who frees the backing storage when atlas aliases outlive an owner? Distinguish storage return from unlink and pool reuse. |

## Outfit selection, equipment and material inputs

See [actor appearance](APPEARANCE.md) and join these cases to TI01–TI06. Record both the requested name and the eventual draw. Record a cache hit separately at the preview, file and texture levels.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| OA01 | Change outfits, cancel, confirm and reset. Log +9D/+9E, record +28 mask 8000h, UI +114, both preview owners, entry +08/+0C/+18, delayed creation and +A0/+A4 tint writes. Repeat a prior outfit and a seventh distinct preview key if observed. | Distinguish reselection, reuse, eviction and a tint-only refresh. Check whether either preview retains stale commands. |
| OA02 | Follow 00050DE0 through 001E4AFF and 001E483C on immediate and deferred loads. Include 00395140, cinematic existence, resolved stem, PTX input, +A8 before and after, final file key and missing bundle behavior. Include the temporary +9E writes at 000DA23D and 000DA40F. | Which path was fixed before the override was restored? Does a missing direct variant retain geometry, retry or use a different PTX? |
| OA03 | During a cutscene, bracket 0010BBBC to 0010BC41. Track 004CAED8/DC, ActorName lookup, both callback entries, candidate existence, path assignment and any tint merge. Compare a numbered cinematic with an advanced cinematic. | Which requests occur inside the callback window? Does anything dispatch through 004CAEDC, including indirectly, and which tint set is used? |
| OA04 | At 0004F880 and 00078A40 log actor +37, equipment slot, mount type, descriptor names, item +14, parent PAX and child model. Compare 00053F0D with 00053F8B and the two pushes at 001E6C0E. | Check independent parent exclusions and child texture choice. Does a supplied rigid PTX path ever replace the derived name? |
| OA05 | Capture 0004F120 at both update exits. Record +36, +64 through +78, slot flags, +104/+1B8 gate, item masks, resulting +E4, animation mutations, model +38, LOD mask and submesh +30. Include 187E6E40 and F017EB6D. | Check which named sets survive pose and equipment changes, especially when Wounded and Dead exchange bit positions. |
| OA06 | Compare 96957955 base then numbered, reverse order and a cold reload. Capture PTX and PFHD names, hash 588C037C, cache +0C/+10, record refs +08, release, first mip digest, wrapper and final draw. Include a shared key with differing dimensions from appearance_cache.csv. | Does a live record override the later bundle payload? Identify the lifetime of any disagreement before calling it a rendering defect. |
| OA07 | If selected, capture BD30EAAC reordered slots, B1325455 duplicate ramp, 6AE9925D missing names and 9C3D7147 empty PFHD. Record normalized names, candidate order, cache hit, instance remap, fallback, overrides and actual stage headers. | Which ambiguous or absent candidates reach a draw? Mark unused bundles unseen. |
| OA08 | Capture +D00 before 02 and after 09, the last writer and flags, +CE4, 004B2C84, 0037FDC4, 0050AEF8, command +02, all A4/A5 writes and shader constant at program +110 plus 60h. Include shadow to actor, overlay to actor and repeated draws. | Can incoming mask 2 or a nonzero blend factor occur? Compare the last effective vector with the selected material, including both alpha lanes. |
| OA09 | Compare equal PTDT with different defaults at E525FDFB, and changed inline data with the same defaults at 96957955. Record PTX choice, DTNT, command edits, active texture digest and final constants. | Can tint changes be distinguished from texture changes when the selected model is reused? |

## Material tint and inherited draw state

Use the [tint and inherited state audit](TINTS.md) with the source submesh ordinal. Track the model pointer separately from the geometry instance at model +2C. A PTX key from the suffix calculation is a candidate until the load path confirms it.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| TI01 | Load 8208A4AE with default and alternate skins. Record PAX and PTX path and key, PTXCallback, PFHD order, TXTR +90, cached record name, flags +0A, XRND +04/+0C, model +18 remap and actual header. Include 06FEE041 slots 18 through 21 and a NO_TEXTURE case. | Which bundle and wrapper win when names, order or variants disagree? Check the first and repeated loads separately. |
| TI02 | At 001E464E, 00219118, 002191D3 and 001E4430 log source and destination program and command pointers for two instances of one asset, including a repeated program. Apply a tint to one model. | Check sharing within each copy and whether distinct game objects also share the same prepared model. |
| TI03 | At 001E40D0, 00118930, 001C4B30 and 001B2790 record DTNT and custom names, enabled bytes, type-8 bit, record +40/+48, original and resulting RGBA. Include disabled and black custom entries, removal of a prior override, and type 9 in 2DDAC93C. | Determine precedence and persistence. Check whether the original case of the name matters to the second lookup. |
| TI04 | For the tinted and untinted paths log command +02 and both RGBA vectors, context +D00, 004B2C84, 0050AEF8, indices A4/A5, shader and constant words at draw. In Protius record +16, +30 through +3C and color and alpha overrides at 00629A90. | Which values reach the draw after any later constant writes? Compare alpha handling on both engines. |
| TI05 | Trace A6A7C07C ordinals 2–4, D4FD8C99 ordinals 15–17 and 94F02A25 ordinals 2–3. Record exclusion, interpreter entry and return, trailing commands at 001EF749, slots 60 and 147, actual device state, material constant and stage bindings before each draw. | Test inherited state across skin influence changes. Does ordinal 17 reuse the program after ordinal 16 has requested clockwise culling? |
| TI06 | For the eight differences in tint_converted.csv, start with 272BDB17 ordinal 8 and BF814D45 ordinal 14. Compare prior visible Xbox writer, local and inherited bindings, original converted SHDR choices, actual PC PTX lookup and final draw. | Separate a missing local binding from a deliberate new one. Check whether the in-memory slot trial predicts the intended appearance. |

## Material construction and shader inputs

Use the [material comparison](MATERIAL_BRIDGE.md) to select source ordinals. Keep original Xbox XRND, converted Protius SHDR and the Xbox-based PC port separate. Record wrapper identity, effective header, texture name and active unit in addition to raw indices.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| MB01 | Load, share and unload a model through 001E4AA0, 001E47C0 and 001E48E0. Log PAX +8A, PTX +0C, model +A4, callback, queue insertion and actual release. Count hits and caller stacks at 001DC0B0, 001DC140 and both constructors across the run. | Which paths use the old material arrays? Distinguish a shared file, queued release and destruction. Record coverage even for zero hits. |
| MB02 | At 0020E810 log key, hit or miss, extra input mask and attributes at +04. At the draw capture strides, stream pointers, actual shader variant and UV outputs. Include BA71411A ordinal 2756 and adjacent single-UV draws, plus a character with one, two and three influences. | Check UV offsets and per-stream stepping, including the 28-byte input span in a 36-byte record. Does a cache hit reuse a different declaration? |
| MB03 | For 99281907 ordinal 0, FF624B79 ordinal 0 and CB412FED ordinal 14 log stage names, coordinate sources, overrides, PC mode, pass count at 0060DB40 and bindings at 00629DC2, 00629E72 and 00629FE3. Compare both passes with the Xbox output. | Separate reuse of UV0 from normal-based coordinates. Does reversing source slots preserve the intended base and generated textures? |
| MB04 | Load 8208A4AE with its original variant textures. Sample ordinals 1, 2 and 19. Capture XRND names, actual wrapper remap, TXTR and PTX names, SHDR indices and wrappers written by PC 005FA7F0. Include a program without opcode 01 such as 2DDAC93C at decimal offset 1408 and record the previous draw. | Does the variant fallback change a visible texture? Which earlier binding, override or default survives a program without a local bind? |
| MB05 | Compare Protius records with input flags 01 and 07. Record wrapper validity, +1A, +1C, material and blend overrides, activation cache hits, alpha comparison, culling and final depth read and write state. Capture the corresponding Xbox command states separately. | Check the predicted PC flag translation and any later overrides before assigning equivalent states in a replacement renderer. |

## Xbox and Protius mesh comparison

Use [the two PAX loaders](PROTIUS_MESH.md) to distinguish the original Xbox game, the earlier Protius PC engine with converted assets, and the current Xbox-based PC port. Use the asset key and source submesh ordinal to join observations. A Protius capture alone cannot prove an Xbox result.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| PA01 | Load A30FFE34. On Xbox record chunk version, handler, PAX +4C before and after 001BC580, model +28 and +2C, program and draw range. In Protius record VFLG, stride, rebased ELEM, material, buffers and 0060DC0D arguments. | Check the 160 triangles, winding, vertex attributes and material on each path. Compare lighting and normals separately. |
| PA02 | Use 4D783347 across distance changes. Capture XRND prefix, STYP bits, named LODs, masks generated at 001DAA50, active level, combined exclusion at 001FC314 and the 001EF5BA decision. | Do the prefix values enter any runtime computation directly? Check both distance directions and keep per-instance exclusions separate. |
| PA03 | Observe 187E6E40 through object state changes, 0575B008 with equipment changes and 1CCC4CC2 with face or equipment changes. Log named selection events, generated masks, surviving source ordinal and actual geometry on both engines. | Which omitted or reassigned sets affect a visible draw? Separate intentionally fixed detail from missing state variants. |
| PA04 | Follow BA71411A and AC8CD09E across the two vertex arrays. Record source groups, submesh ranges, material and render order, second UV, clipping, bounds and effective stream at each draw. | Check local indices, transparency and culling on merged meshes. Preserve each original submesh until equivalence is established. |

## Cross-section coverage tests

Use the [coverage review](RENDERER_COVERAGE.md) to associate each capture with its original entry, incoming site and PC replacement. Preserve the original call context even when many sites share one replacement.

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| CV01 | For render state writes, separate the 420 complex dispatcher sites from the 408 other D3D transfers. Record caller, index, value, dirty bits, cache outcome, emitted words, stub and effective draw state. | Which routes actually change a draw, including deferred and repeated writes? |
| CV02 | At gamma, transform, material, light, light enable and persist calls record values, engine shadow copies, later writes and presented output. Include shader and constant hashes. | Does another path supply the same effective state when a PC stub returns? |
| CV03 | Compare DrawVerticesUP and indexed paths with inline Begin/End sequences. Include 000D0901 and 0010C120 if reached. Record primitive, stride, index range, packet sequence, payload hash and effective PC draw. | Which paths bypass the draw entry points, and do they preserve vertex order and attributes? |
| CV04 | On save and load, check 00272C60 on the original and record the PC patch state. Follow source mip, formats, locks, pitch, swizzle decisions, output hash and writer result. | Does the original save path run and what is lost on PC? Keep an absent original call unresolved. |
| CV05 | At assembly and splice record source hash, flags, compiler, optimizer calls, output size and hash and bound program. Separate normal destruction from observed exception cleanup using action and descriptor addresses. | Which compiler routes feed draws and which cleanup sites occur only during unwinding? Observe failures passively. |
| CV06 | Record indirect site, loaded target, selector, object generation and reference count before and after. Include 002AE656, 002AE6EC, 002AEA9E, 002B3192, VBlank and device callbacks with thread and frame. | Check actual callback roles, selector ranges and lifetimes against the static tables. |
| CV07 | Record actual incoming site and transfer kind at reviewed entries with extra candidates or only table references. Capture tail jumps, object tables and observed callers of 000700B0, 001A5990 and 001EE3C0. | Which candidate edges execute? Distinguish direct transfers, table calls, aliases and still unseen sites. |
| CV08 | Across campaigns join original and PC events by scenario, frame, pass, draw order, resource generation and hashes. Retain unmatched packets, dropped ranges and executed addresses in unclassified spans. | Identify the first reproducible mismatch, revisit code or data classifications and keep unexercised paths open. |

## Shader and submission tests carried forward

| ID | Trigger and extra fields | Decision from the trace |
| --- | --- | --- |
| VS01 | Load, select and draw. Record variant, slot, previous/new hash, selected address and PC shader ID. | Does a changed slot reach a draw without reselection and with an older ID? |
| VS02 | Splice at 0020E609. Record ordered fragment identities, flags, full output hash and selected ID. | Do distinct suffixes with a common first fragment resolve to one effective shader? |
| PS01 | 0020F140, 002AEE50, 002AF290 and 002AF490. Record cache key, definition contents, logical constant ranges, raw floats, rounding mode, packed bytes, mapping words and 181C. | Compare repeated selectors, index zero and indices above seven with values actually consumed on PC. |
| PS02 | Null to bound, bound to bound and bound to null. Include slots 22–27, device +780 through +78C, methods 1B68/1BA8/1BE8, 0288, 1E70 and 1E78. | Verify bump stage reassignment and explicit final input transitions across the next draw. |
| FF01 | Fixed function, point sprites and missing textures. Record slot 118, stage slots 12–20, input availability, operation targets, 1E60, combiner groups and 03B8. | Determine which operations execute and whether missing textures or specular changes alter the effective output. |
| DS01 | Deferred dispatcher and draw. Record dirty word on entry, after combiner return, on exit and at next draw, plus executed consumers. | Reconcile re-dirtied state and packet order with [deferred state](DEFERRED_STATE.md). |

See [vertex programs](VERTEX_PROGRAMS.md) and [pixel state](PIXEL_STATE.md) for the existing hypotheses.

## Campaign coverage and reporting

Exercise startup and menus, character equipment changes, arena loads, a battle with effects, movie playback, scene transitions and a repeated load. Use consistent inputs and save points where possible. Tag observed asset classes and special cases. Do not assume a scene exercises a particular feature.

For each ID and source report trigger count, complete draw correlations, distinct cases, missing fields, dropped intervals, first representative event and first discrepancy. Use **unseen** for zero hits, **partial** for incomplete evidence, **matched** for checked cases and **diverged** for a reproducible difference. A divergence needs visual or downstream evidence before classification as a defect. Keep raw traces local and publish only summarized findings.
