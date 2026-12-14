# XRND geometry to NV2A vertex submission

Static findings for the original 5558 XBE and a separate read-only scan of the local Xbox archive. Addresses, offsets and masks use hex. Counts and strides are decimal. See [engine submission](XBE_RENDERER_MAP.md), [vertex programs](VERTEX_PROGRAMS.md) and [pending tests](RUNTIME_TESTS.md).

## Follow the asset through registration

Renderer_ResolveXrndGeometry (00219910) caches block bases before calling 002193A0 at 002199D9. Capture the asset ID and pre-fixup values here. The file reader in tools/xrnd.py interprets offsets relative to the body after the doeg header. The engine code below operates on block pointers already available at this stage. Earlier archive loading and relocation remain separate work.

| Header | Context | Purpose | Use |
| --- | --- | --- | --- |
| +34 | +D0C | Submeshes | +4 selects a vertex entry and +8 an index entry |
| +38 | +D10 | Index entries | +4 points into index bytes, +0C count, +10 primitive |
| +3C | +D14 | Vertex entries | +0 resource header, +4 count, +0C next entry, +10 byte stride |
| +40 | +D18 | Resource headers | 12 bytes with Common, Data and timing field |
| +68 | +D20 | Index data | Offset added at 002195EF path |
| +6C | +D24 | Vertex data | Source before resource registration |

00219680 resolves the two submesh links plus +2C and +34 against the palette and name blocks. 00219700 resolves material programs and walks their command records. The fixups commonly replace FFFFFFFF with zero and add a base for values below it. Interpret each sentinel at its own field.

1. 002193A0 walks header +1C vertex entries of 20 bytes each. It fixes the header pointer and Data field and preserves the source pointer. If Common is FFFFFFFF it requests count × stride bytes from 002154A0 at 0021948C.
2. 002154A0 can accept storage or call XPhysicalAlloc with page alignment 1000 and flags 404. It initializes Common to 1, calls D3DResource_Register at 002154EC and tracks bytes through mode 0 of 0020AA50. Its failure return is not checked before the lock in this caller.
3. 00219494 calls Lock2 with flags zero. The engine copies full words and trailing bytes. For strides of at least 12 it also scans the first three source floats per vertex for extrema. That scan alone cannot establish a vertex declaration.
4. The next stream link uses +D14. Header +20 counts the 20-byte index entries. This loop rebases their +4 fields into +68 without making a separate D3D index buffer. The final part resolves texture references.
5. 00219BE0 calls 002198B0 to clear four stream cache entries, unbind them and switch differing textures to context +CE4. It then waits for each vertex resource, accounts mode 3 and frees Data OR 80000000. This also supplies a concrete use of the alternate texture in TX01. Its visual contents remain unverified.

**Library coverage.** RXDK 5849 comparisons and local disassembly identify likely CreateIndexBuffer2 (002B0D40, header and data together) and CreateVertexBuffer2 (002B0E10, separate allocations). Neither had direct Ghidra references in this pass. They are bookmarked candidates. Monitoring those addresses alone would miss the registration path above.

## Lock, bind and declaration

Lock2 (002B0E60) writes zero to method 1710 when flags & 10 is zero. Independently, flags & A0 equal to zero calls BlockOnNonSurfaceResource (002AC410). With a device present, Common & 780000 selects the device timestamp at +2C and wait mode 2. Otherwise a nonzero resource timestamp at +8 selects mode 10 hex. Lock2 returns Data OR 80000000. The PC replacement in src/d3d_resources.cpp drains, invalidates its vertex cache and returns Data.

At 001EF5E0 the transformed batch path compares the resource pointer to context +82C + 4 × stream. It reads stride for the call at 001EF5F2 only on a pointer change. It follows entry +0C. The fog and scissor paths also cache stream zero at 004E231C before 002111C7 and 0021A8E7. Check same-pointer skips and transitions between multiple and single streams in VB02.

SetStreamSource at 002A7670 increments the new reference by 80000 before dropping the old one and testing 78FFFF. The table at 002C7B00 has 12-byte records. The setter writes stride at +0 and resource at +8, preserving the additional byte offset at +4. Equal stride dirties 40, changed stride dirties 70.

The direct selection path at 002A6D20 copies 256 bytes to 002C7BD4 for a non-null declaration. Each 16-byte slot begins with stream, byte offset and format. The PC VafSlot in src/d3d_program.cpp calls the last word tess. The VB consumer uses device +790, slot base +14 and a remap byte from 0038A29C plus either 0 or 10 hex selected by flag 10. Both initial maps are identity. TexCoordIndex can rewrite the first map beginning at 0038A2A5.

CDevice_SetStateVB (002B7230) snapshots the dirty word, clears 50 and dispatches other pending state. With bit 40000000 clear, bit 40 or a changed base vertex causes stream work. Bit 10 triggers a 16-word format packet at 1760, each format plus stride shifted by eight. For format other than 2 and a non-null stream, method 1720 + 4 × attribute receives

```text
resource.Data + stream.byteOffset + attribute.byteOffset + baseVertex * stride
```

DrawIndexedVertices uses device +1C as the requested base. The cached previous base is at +20. The PC replacement reads Data and stride for each bound stream. Test actual offset and base use before deciding if any adjustment is needed.

## Draw paths

| Entry | Evidence |
| --- | --- |
| 002AD9D0 DrawIndexedVertices | Direct calls at 001EF36A, 00211215 and 0021A91B. Primitive, count and pointer come from index entry +10, +0C and +4. |
| 002AD930 DrawVertices candidate | Calls SetStateVB with base zero. Non-incrementing 1810 packs up to 256 vertices per word, with count minus one in the high byte. Reachability pending. |
| 002AD680 DrawVerticesUP | Calls at 001D6E2D and 0020A6D3. Sends inline data via 1818. |
| 002AD7F0 DrawIndexedVerticesUP | Reads unsigned 16-bit indices and gathers vertex bytes by stride into 1818. No direct caller seen. |

The indexed VB path brackets emission with 17FC primitive and zero. Non-incrementing 1800 sends pairs of 16-bit indices. The large-copy threshold is 62 indices plus twice the word distance to a 32-byte boundary after the begin packet. The path can issue an alignment prefix, then a partial or full packet and repeated groups of 511 words (1,022 indices). The remaining pairs use 1800 and an odd final index uses 1808, zero extended. At exit it clears flags 1800 and calls SetFence(1) if the prior flags contained 1000. Count alone cannot predict packet boundaries.

CDevice_SetStateUP (002B73D0) consumes bit 20 and sets 50 for subsequent VB restoration. It emits 16 raw formats at 1760, skips disabled format 2, computes word widths from tables at 002BA5F0 and 002BA5F8, and coalesces adjacent fields into copy runs. Device +BB8 holds total words, +BBC the first byte offset and +C44 the run count.

The PC index cache in src/d3d_program.cpp uses pointer and count, checks content hash and primitive, expands topology and computes max index. Compare the expanded geometry with the original ordered strip, including degenerate triangles and odd tails. Matching packet counts across APIs is unnecessary.

## Local corpus check

The archive SHA-256 was `808142dcc2c65cf5e30b57f804a05e6f5c58044b8fc675a00952979eb613a500`. The audit reads directly indexed VERS entries containing XRND. It does not recursively unpack nested archives. These are stored records, not runtime draw frequencies.

| Stream strides in bytes, in chain order | Submeshes |
| --- | ---: |
| 24 | 1,553 |
| 28 | 49,735 |
| 28 + 6 | 7,763 |
| 32 + 6 | 3,728 |
| 36 | 20,501 |

Across 1,832 XRND blocks, all 2,273 vertex entries referenced sentinel headers and 439 linked to another entry. All 83,280 index entries used primitive 6 (triangle strip), with 9,525,780 indices total. There were 47,736 odd counts and 1,008 counts of at least 1,022. All vertex and index spans fit. All 94,771 submesh-to-stream comparisons placed the largest raw index below the corresponding vertex count.

**Asset implication.** A stride of 28 occurs both alone and with a second stream. Preserve the links, declaration, selection mask and palette identity when identifying replacement geometry. The character reader in tools/xchar.py interprets a six-byte secondary stream as three signed bone references. The scan validates byte ranges and links only. Confirm attributes against active declarations before generalizing that interpretation.

## Reproduce

```powershell
python -B tools/audit_geometry_buffers.py ..\Protius\default.xbe --bec ..\Protius\gladius.bec
```

Without --bec the script checks 36 selected direct calls and two initial maps on the pinned XBE. With the archive it also validates stored ranges, link termination and raw index bounds. Local reports are buffer_calls.csv, xrnd_counts.csv and xrnd_streams.csv under build/graphics-audit. The packet and branch descriptions come from manual instruction review. VB01–VB06 in the runtime register remain open.
