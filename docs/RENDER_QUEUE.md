# Render queue and transparency order

Static trace of default.xbe build 5558. Addresses, structure offsets and GPU method values are hexadecimal. Counts and type numbers are decimal. See [runtime cases RQ01 through RQ08](RUNTIME_TESTS.md).

## Which geometry waits

The [material audit](MATERIALS.md) calls the two geometry lists A and B. At 001EF50D the low mode bit of Renderer_SubmitTransformedBatch selects A (clear, count +1C) or B (set, count +28). The instance material arrays are +18 and +1C respectively.

001FBF10 can submit both lists for the same model. A nonempty B list with the immediate flag clear goes to 001FC28E. A separate test for A or the immediate flag leads to 001FC320. When the flag equals one and B exists, 001FC3AC submits B immediately too. Bit 0 at [model +1C]+8C can force this flag. The group alone cannot predict final blend state or draw order.

| Queue type | Producer and stored payload | Replay inside 0021A500 |
|---|---|---|
| 0 | 001FC28E with null model +34 stores model and copies world | 0021A9E4 submits model B in mode 1 |
| 1 | Same site with non-null +34 stores controller and copies world | 0021A98F resolves controller +28 to model, uses controller +38 skin data and submits B |
| 2 | 002112FE stores object and identity transform pointer. 00211311 writes B index | Bind stream as needed, execute commands at 0021A907 on pointer change, draw indexed at 0021A91B |

Types 0 and 1 snapshot the world matrix. They fetch the model's current +38 at replay, without the explicit LOD union used at 001FC314 and 001FC39F on the immediate paths. The controller skin pointer is also read late. Type 2 bypasses the transformed batch mask test here. Its command pointer cache resets after a type 0 or 1 draw. Record data lifetimes across the interval, especially when instances share geometry.

## Ordering and state

The active camera reset at 001CD4BC sets queue +0C to 2047 / (far - near), using camera +278 and +274. The key uses Euclidean distance from camera +130 to model +40 for types 0 and 1 or submesh +10 for type 2. This differs from the [LOD calculation](VISIBILITY.md). Types 0 and 1 reject a sphere entirely outside the near/far interval and require fewer than 300 stored worlds. Type 2 has no equivalent sphere test in 001E8890.

For ordinary finite input both producers clamp distance, multiply it directly by the scale and call 00273944. There is no near subtraction in the multiply. They take the low unsigned 16 bits of the conversion and cap at 2047. Capture the actual conversion around bucket boundaries.

At 001CD349 the bucket builder walks entries in insertion order. At 001E8660 each new entry links to the former head. Replay starts at 2047, follows +0C links and decrements through zero at 0021AA05. **Equal keys draw newest first**, including ties across types. For example, inserting A at 20, B at 21 and C at 20 yields B, C, A. A stable distance sort would change this behavior.

| Record offset | Contents in each 24-byte entry |
|---|---|
| +00 | World pointer |
| +04 through +07 | View, projection, scissor and viewport snapshot indices, each count minus one |
| +08, +0A | Unsigned 16-bit key and 16-bit type |
| +0C | Next entry in bucket, built at flush |
| +10, +14 | Payload pointer and type 2 index (ignore final word for other types) |

001CEA42 allocates the queue at 004E1058 via 001E8830. Partition sizes below are inferred from pointer differences in the 0x37DC0-byte allocation. They describe storage. The code checks the world count separately from the total record count.

| Queue pointer | Allocation offset | Capacity × bytes |
|---|---|---:|
| +30 worlds | 0 | 300 × 64 |
| +34 views | 4B00 | 100 × 64 |
| +38 projections | 6400 | 100 × 64 |
| +00 entries | 7D00 | 8,000 × 24 |
| +3C scissors | 36B00 | 100 × 16 |
| +40 viewport constant pairs | 37140 | 100 × 32 |

001BDE30 records dirty view and projection snapshots when mode bits 1 and 4 are clear. Type 2 replay uses mode 6 on matrix changes. Scissor and viewport writers also cap their history at 100. Check that every referenced history has been seeded before enqueue. A zero count encodes FF. Track saturation during normal play.

0021A500 requests blending with factors 302 and 303 and equation 8006, depth testing on, depth writes off and culling disabled. Per-entry state and commands can change the result. The loop compares world pointers and snapshot indices before updating state. Exit reapplies the last recorded scissor and viewport constants if present, disables blending, enables depth writes and clears entry count. The later active-camera reset retains the latest scissor and viewport at slot zero and clears world, view and projection counts.

## Separate quad pass

001CD389 follows the bucket pass. A 12-byte group header at 004CF4C0 or the running cursor contains quad count, binding and packed color. 0006FE70 optionally scales the high byte. 001E8960 copies four XYZ triples per quad. 001E89E0 consumes groups in storage order and requests four vertices per quad with primitive 8. 001E8730 supplies unit-square UVs and the shared color. A failed inline begin returns before final cleanup. Capture binding changes and the surrounding state writes separately from the bucket trace.

## Archive evidence

```powershell
python -B tools/audit_render_queue.py ../Protius/default.xbe --bec ../Protius/gladius.bec
```

Omit --bec for the executable checks alone. The script verifies the hash, 45 calls, 27 immediates, 19 operations and scale constant. Its optional local queue_groups.csv joins the material and visibility audits on archive key, chunk and submesh byte offset. Of 1,832 chunks, 1,742 contain only A, 55 contain both and 35 contain only B.

| Group | Entries | With LOD bits | With other visibility bits |
|---|---:|---:|---:|
| A | 80,056 | 10,642 | 3,065 |
| B | 3,224 | 0 | 1 |

The bit columns can overlap. The sole B exception is key CB2C10B1, chunk 5, index 1, byte offset 56 decimal, bit 0 named wing. AB030581 chunk 7 has 400 B entries. A type 2 traversal could queue these individually, while the bounded path queues a whole list under one world. Actual producer choice remains open.

For asset upgrades, preserve group membership, original index order, centers and selection bits. Introducing LOD bits on B would create a case absent from the audited data. Splitting a mesh can change sort keys and ties even when its material stays identical.

## New Ghidra labels

| Entry | Working name | Evidence |
|---|---|---|
| 0006FE70 | Renderer_BeginFadedQuadGroup | When 0037CE00 is below one, scale the color high byte before beginning the group. Preserve the low 24 bits. |
| 0006FEE0 | Renderer_QueueQuadCorners | Forward four position pointers to 001E8960 on the shared queue 004E1058. |
| 001BC990 | Renderer_SetViewMatrix | Copy 64 bytes to 004E1AF0, recompute view times projection at 004E1BB0 and set dirty mask 6. Replay at 0021A7FB. |
| 001BCA10 | Renderer_SetProjectionMatrix | Copy 64 bytes to 004E1B70, recompute view times projection and set dirty bit 8. Replay at 0021A81F. |
| 001BD1E0 | Renderer_EnableAlphaBlend | Cache blend enable at 004E2428 and emit method 0304 with value 1 when required. |
| 001BD260 | Renderer_SetBlendPreset | Enable blending. On preset change select source, destination and equation. Mode 0 uses 302,303,8006. Modes 1 and 2 use 302,1 with 8006 or 800B. |
| 001BD670 | Renderer_DisableCulling | Cache cull mode zero at 004E2588 and conditionally submit it. Called before bucket build and replay. |
| 001BD6D0 | Renderer_EnableDepthTest | Cache 1 at 004E2578 and call SetRenderState_ZEnable when required. |
| 001BD770 | Renderer_DisableDepthWrites | Set cached depth write mask 004E243C to zero via method 035C when needed. Depth testing is separate. |
| 001BDC40 | Renderer_AppendDepthView | Append matrix to queue +34 when count +1C is below 100. Entry byte +4 selects this snapshot. |
| 001BDC80 | Renderer_AppendDepthProjection | Append matrix to queue +38 when count +20 is below 100. Entry byte +5 selects this snapshot. |
| 001BDE30 | Renderer_CommitDirtyTransforms | Capture dirty view and projection when mode bits 1 and 4 are clear. Conditionally upload matrix constants and clear dirty mask B. Type 2 replay uses mode 6. |
| 001CE570 | Renderer_DrawScissorOutlines | Walk recorded scissors at 004E1094 using count 004E107C. Emit rectangle edges as inline line pairs with time-varying color. |
| 001E86B0 | Renderer_BeginQueuedQuadGroup | Start a 12-byte header at 004CF4C0 or the next cursor. Store zero count, binding and color. Increment group count +58. |
| 001E8730 | Renderer_EmitQueuedQuad | Write four 24-byte inline vertices with XYZ, unit-square UVs and shared color. Advance inline cursors and counters. |
| 001E8830 | Renderer_AllocateDepthQueue | Partition 37DC0 bytes for 300 worlds, 100 views, 100 projections, 8000 depth entries, 100 scissors and 100 viewport pairs. Called at 001CEA42. |
| 001E8960 | Renderer_AppendQueuedQuad | Copy four XYZ triples to cursor +4C and advance by 30 hex. Increment header count and total +5C. |
| 001E89E0 | Renderer_FlushQueuedQuads | After depth buckets, walk groups at 004CF4C0 in storage order. Emit inline quads. Failed begin returns before final cursor reset. |
