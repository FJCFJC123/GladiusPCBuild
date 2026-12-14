# Gladius renderer migration map

Static analysis of `default.xbe` in Ghidra, x86 little-endian, against GladiusPCBuild `8541760`. Addresses are XBE virtual addresses. Verify the input hash and calling conventions before using them in a build. All eleven labels are descriptive working names for previously unnamed functions (FUN_ plus the address). No runtime change is implied.

The local XBE has SHA-256 `ffa7da6f4a8b9015e6509c29775b08a3f0a70ea4695b7eb12bf9f4dcd8c22064`. From the repository root, run `python tools/check_renderer_calls.py path/to/default.xbe`. This checks 17 submission calls and 26 [shader calls](VERTEX_PROGRAMS.md). It cannot validate virtual dispatch, function signatures or pass semantics.

## Battle unit path

```text
000D4BE0 UnitListDrawMeshes
  001A5990 Renderer_DispatchVisibleObject
    virtual call +0x30
    001FBF10 Renderer_RouteObjectBatches (conditional)
      001E8B00 Renderer_QueueDepthBoundedObject
      001EF3E0 Renderer_SubmitTransformedBatch (001FC320, 001FC3AC)
        001EF330 Renderer_ExecuteDrawCommands (001EF711)
          002AD9D0 D3DDevice_DrawIndexedVertices (001EF36A)
```

Keep the unit loop intact. It handles a script callback, the animation clock at unit +0xC4, attachments and a second pass. Queuing and immediate submission can both occur. The queue at 004E1058 feeds Renderer_DrawDepthBuckets. The meaning of each pass still needs verification.

## Where to observe a model

Start at `001EF3E0`. The port already installs a draw guard here in [pkgdiag.cpp](../src/pkgdiag.cpp). Reuse that path after validation to avoid overwriting the guard or reading expired package memory. Keep `001FBF10` as the upstream observation point for routing decisions. The two calls at `001FC320` and `001FC3AC` pass ECX = `004E1AF0`, the model at object +0x2C, combined flags and a final selector. Distinguish this selector from the flag bits.

[draw_ok](../src/pkgdiag.cpp) reads a geometry header pointer at model +0x10. Its checks provide two layouts.

| Flags bit 0 | Mesh count | Mesh list | Parallel state array |
| --- | --- | --- | --- |
| Clear | header +0x1C | header +0x20 | model +0x18 |
| Set | header +0x28 | header +0x2C | model +0x1C |

The diagnostics describe a skinned draw. Verify coverage of static props separately. The scissored path also calls this function at `0021A98F` and `0021A9E4`. A replacement here needs a pass identifier as well as a model identifier.

[The D3D table](../tools/d3d_table.py) maps `002AD9D0` to the three-argument indexed draw. [The implementation](../src/d3d_program.cpp) consumes primitive type, index count and a 16-bit index pointer. By that stage a source file name is unavailable in the arguments.

## Connecting assets to live draws

The level editor already relates file identity to live geometry. [open_model in mesh_edit.cpp](../src/mesh_edit.cpp#L855) retains file, model and instance metadata, obtains the package at object +0x1C, the doeg header at package +0x4C and geometry at object +0x28. Skinned models are explicitly excluded from this editor path.

Both the editor and draw guard use the mesh count and list offsets above. The editor also reads material arrays at geometry +0x24 and +0x30. Test whether the object at `001FBF10` obeys this relationship on a live prop before using it for replacement.

```text
object +0x28 -> geometry
object +0x2C -> draw model +0x10 -> same geometry?
```

The editor interprets record +4 and +8 as vertex and index entries. Some diagnostic comments describe those fields as materials. Resolve that discrepancy per asset class by comparing live pointers with doeg blocks +0x3C and +0x38. Read the actual stride from the vertex entry at +0x10. Never persist memory addresses as asset identifiers.

### Import coverage

| Asset | Local converter reference | Reuse and checks |
| --- | --- | --- |
| Arena | `Converter-Arena-Map.py` | Detect PAO display lists and XRND/doeg separately. Compare strip winding, vertex colors and texture slots. Keep the editor's OBBT culling bounds in sync if geometry grows. |
| Static prop | `Converter_Simple.py` | Check 24, 28 and 36 byte layouts, PTX header variants and swizzled textures. Compare with [xrnd.py](../tools/xrnd.py) and the editor's live buffer descriptors. |
| Character | `Converter_Character.py` | Use [xchar.py](../tools/xchar.py) for GLB export. Preserve both streams, bone palettes, weights and selection sets. A 28-byte stride alone cannot identify skinning. A selection mask can describe facial parts as well as LOD. |

The three external scripts are local references only. Compare their decoded data before repacking into PC formats. Preserve the original material slot and texture name alongside each decoded primitive. For the first override, key the asset by package path and model name, then distinguish mesh list, submesh and selection set within it. Check for name collisions across packages. Keep collision and battle grids independent of the visual override.

## Function inventory

### 001A5990 `Renderer_DispatchVisibleObject`

Called from UnitListDrawMeshes. Gate on object flags and checks, prepare state, store result at +0x54 and dispatch virtual slot +0x30 on the accepted path. Preserve caller script, animation time and attachment work. Object type remains unverified.

### 001E8B00 `Renderer_QueueDepthBoundedObject`

Test distance plus or minus radius against camera +0x274 and +0x278. Clamp distance, populate a 24-byte entry, copy a 64-byte transform and update bounds and counts. Transform count must be below 300. Preserve queue order during migration.

### 001EEF10 `Renderer_ApplyStateCommands`

Apply material, render state, shader constants and transform records. Advance by byte 1 of each record. Return the cursor at 0x00, 0x08 or 0x0C, or null on an unknown opcode. Includes direct push-buffer writes.

### 001EF330 `Renderer_ExecuteDrawCommands`

Walk length-prefixed records. Opcode 0x08 draws indexed geometry using descriptor offsets +0x10, +0x0C and +0x04. 0x0C returns the next record, 0x0D calls the context callback at +0x24, 0x0E resumes state processing. Preserve callbacks and cursor semantics.

### 001EF3E0 `Renderer_SubmitTransformedBatch`

Copy 16 32-bit values from input +0x20 to context +0x100, derive matrices, iterate batch entries, execute indexed draw commands and apply trailing state. Updates counters at context +0xDB4 or +0xDBC. Candidate for tracing geometry identity before submission.

### 001FBF10 `Renderer_RouteObjectBatches`

Called after virtual dispatch from Renderer_DispatchVisibleObject when the result at +0x54 differs from 1. Can queue work at 0x001E8B00 and submit the batch at this+0x2C with combined flags, optionally in two modes. Trace both paths before suppressing legacy draws.

### 00210F10 `Renderer_DrawIndexedBatchesWithFog`

Configures fog, culling and depth, binds stream 0 and uses both draw records and direct indexed draws. Direct draw site 0x00211215. Trace separately for coverage.

### 0021A500 `Renderer_DrawScissoredBatches`

Sets scissor rectangles and shader constants. Can submit transformed batches, execute command records or draw indexed geometry directly at 0x0021A91B. Preserve clipping and state restoration.

### 001E8610 `Renderer_DrawDepthBuckets`

sys_Update at 0x001CD349 passes queue 0x004E1058. Build 2048 heads from 24-byte records using the key at +8. Prepend via link +0x0C and call Renderer_DrawScissoredBatches. Return zero for an empty queue.

### 001E8560 `Renderer_ResetDepthQueue`

sys_Update at 0x001CD4BC resets queue 0x004E1058 when a camera is active. Refresh depth scale, clear entry and transform counts and retain the last records from the +0x3C and +0x40 arrays when present.

### 001E8890 `Renderer_QueueDepthEntry`

Append a 24-byte record with camera-clamped distance, bucket index capped at 2047 and current state indices. Renderer_DrawIndexedBatchesWithFog uses type 2 and writes the final word after insertion.

## Coverage test

The fog path calls the interpreter at 002111FD and the scissored path at 0021A907. Both also issue direct draws. The three direct call sites listed above cover static call references to this particular API only. Check UP draws, other submission APIs and inline push buffers separately.

Start with observation only. Record the object, batch, transform, flags, pass and indexed descriptor for one visible unit and a static prop. Link these to a stable source asset name at load time. Check identity after a reload and across two instances of one asset. Treat pointers as temporary. Compare a frame with replacements disabled against the baseline, including shadows, attachments, HUD and animation. Suppress a legacy batch only after its replacement succeeds and all state side effects are accounted for.
