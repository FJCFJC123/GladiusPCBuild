# From Xbox XRND to the Protius PC mesh

The Xbox and Protius engines share a version 14 PAX container and a selection-mask convention. Their geometry paths diverge inside the loader. The named Protius functions give us a way to check the purpose of fields on Xbox. The memory layouts, draw commands and graphics APIs differ.

**Implication for replacement assets.** Retain the original submesh ordinal, named selection memberships, material program, vertex streams and index ranges before conversion. The existing PC writers can produce structurally valid draws while losing individual rendering choices. In a local comparison, 77 of 439 SKEL models had at least one selection difference under the character writer's defaults.

## One mesh through both engines

The retail key for `data/mesh/misc/rocks/rock_gen_01.pax` is A30FFE34. The source contains VERS, CPRT, SELS, TXTR, XRND and END. There is no top-level GEOD chunk in this example. The literal four bytes at the internal header are `doeg`. Offsets and addresses below are hexadecimal. Counts and strides are decimal.

| Stage | Xbox original | In-memory Protius conversion |
| --- | --- | --- |
| Geometry | XRND v1, prefix count 1 and word 0, then a 7C-byte doeg header | MESH, ELEM, VFLG, VERT and INDX |
| Material | XRND program, texture slot and embedded commands | One A4-byte SHDR, texture 0 and FF for the unused second slot |
| Vertex payload | 134 vertices at stride 24, position, packed normal, UV | 134 vertices at stride 24, position, UV, white color |
| Topology | Strip with 281 indices including degenerates | 480 unsigned short indices, 160 triangles, ELEM 0001E004 |
| Draw | Indexed path through 001EF330 to 002AD9D0 | Conditional material pass through 0060D370 to 0060DBD0 and glDrawElements |

The simple converter's output matched the independently expanded strip and all 134 position and UV byte sequences. The two buffers are both 3,216 bytes. The normal at Xbox vertex +0C is gone and the PC UV begins at that offset. A size-only validator would miss the change. The simple and arena writers also omit the second UV from 36-byte input. The triangle comparison checks the converter's winding convention. Final front-face orientation still depends on transforms and culling.

## Xbox loader and callback

| Entry | Verified behavior |
| --- | --- |
| 001DC240 `Pax_LoadFromMem` | Parse VERS 14 package chunks. Retain MESH and ELEM at +30 and +34, skip INDX, VERT and VFLG here, and dispatch custom chunks at 001DC5DE. Compare the separate Protius loader at 005FB510. |
| 001DB340 `Pax_DispatchChunkHandler` | Walk the chain at 004CB100 and compare the byte-reordered tag with entry +08. Tail jump through +0C at 001DB38A. The XRND registration pairs 444E5258 with 001BC580. |
| 001DB390 `Pax_RegisterChunkHandler` | Initialize tag +08 and handler +0C and append the node to the list at 004CB100 and 004CB104. XRND is registered at 001BDDDB. |
| 001BC580 | Callback address from the registration. No defined Ghidra function at this address in the survey. Reads the chunk and file arguments, writes file +4C and advances by 4 + 4 times the prefix count for version 1. |

The pushes at 001BDDCF and 001BDDD4 pair 001BC580 with the XRND bytes. The call at 001BDDDB registers them. At 001DC5DE the parser forwards the tag, chunk header and file. The jump at 001DB38A therefore has a concrete candidate for an XRND input. This is an engine callback in .text, outside the earlier D3D, D3DX and XGRPH indirect-site inventory.

MESH and ELEM store pointers at 001DC43C and 001DC400. INDX, VERT and VFLG take the continuation at 001DC60F without populating PC-style array lists. Model preparation tests file +4C at 001E4587. The null case clears model +28 and returns. The other branch calls 00219C40 at 001E45D9 to resolve the [geometry blocks](GEOMETRY_BUFFERS.md). A PC-only PAX with VERT and INDX therefore cannot supply this particular Xbox geometry path.

## Protius loader and OpenGL draw

The PC executable matched the copy referenced by the Ghidra project. Its debug names identify the following paths. The current Xbox-based PC port is a third build and does not use these addresses.

| Step | Protius addresses and record ownership |
| --- | --- |
| Synchronous load | 006032A0 gfx_MeshData::Load calls 005FB140 pax_File::Load. On a cache miss, 005FAE50 constructs the file. 005FB125 calls 005FB510 pax_File::LoadFromMem. The mesh data loader at 006033A0 is called separately at 0060332B. |
| File fields | VERS payload +04 must be 14. SHDR goes to file +18, SHD2 to +1C, TXTR to +24, MESH to +30, ELEM to +34 and STYP to +38. File +4C here is a vertex array list. The index array list is at +54. |
| Index fixup | 005FBF95 chooses the index route. With multiple INDX chunks, 005FBFEB gets list entry i for element i. With one, 005FC075 installs base plus two times the cumulative index count. ELEM +04 becomes a live pointer in both cases. |
| Vertex fixup | 005FBC86 through 005FBC9B store data, 16-bit count and VFLG in the vertex record. The mesh builder interprets zero count as 65,536. 00687C00 builds size tables from 12, 12, 8, 8 and 4 bytes. Flags 15h give stride 24 and 17h give stride 36. |
| Material | 0060388B calls 005F9FF0 for SHDR. 005FA072 constructs Material at 005F9BA0 from records spaced A4 bytes apart. Reads include +84 flags, +8C texture indices, +94 blend and +9C coordinate choices. SHD2 has a different route at 006038C3. |
| Assembly | 006033A0 constructs 24h-byte live meshes. Each on-disk MESH is 18h bytes. +08 selects a material at 00603B68, +10 selects a vertex array at 00603B96 and +14 supplies the mask at 00603BE0. Runtime +00, +04, +08 and +20 hold the array, ELEM pointer, material and mask respectively. |
| Submission | 00602440 selects the LOD and visits either the visible set or all meshes. 006027A0 can call 0060D370. The latter activates material passes and vertex arrays before calling 0060DBD0 at 0060D4B8. |
| Draw arguments | 00604D20 returns the ELEM low byte and 00604D50 shifts the word right eight for the index count. 0060DBF6 supplies 1403h for unsigned short indices. 0060DC0D calls the imported glDrawElements through 00A760B8. |

These are static paths through the executables. No trace has established that either game drew a particular converted asset.

## What the XRND prefix represents

The [Unity XRND reader](https://github.com/xexuxjy/xexuxjy-xna-games/blob/79fa71cbaaf1d947d1417d24df57f37a546664cd/GladiusUnity2021/ModelImporter/Assets/Scripts/Converter/CommonModelImporter.cs#L4615-L4649) collects the first words as LOD masks. The local Python readers historically called them a relocation list or skipped them. To test the interpretation independently, the survey assigned successive bits only to STYP entries matching type mask 1, looked up each name in SELS, and keyed named levels by the numeric suffix of set_LOD. For each level it XORed that level's bit with the union of all LOD bits. Without any named levels, the expected array is one zero.

**All 1,832 version 1 prefixes matched in length, word values and order.** The sample contains 1,610 one-word lists, 29 four-word lists and 193 five-word lists. Of the one-word cases, 1,607 have no named LOD and three have a single level. The 222 multi-level cases are the discriminating evidence. For key 4D783347 the suffix order in the source is 0, 4, 3, 2, 1 and the prefix in numeric level order is 1E, 0F, 17, 1B, 1D.

The handler skips those words. The [Xbox mask builder](VISIBILITY.md) reconstructs masks from names before geometry setup. The match identifies the data stored in this archive, while a direct runtime consumer of the prefix remains unproved. The existing writer keyword `reloc` is preserved for compatibility.

| Operation | Xbox | Protius |
| --- | --- | --- |
| Resolve selection bit | 001DA8A0 | 005FB460, with 0051AB80 fetching the STYP name index |
| Build LOD exclusions | 001DAA50, slots +7C | 005FCC00, slots +34 |
| Combine per-instance exclusions and level | 001FC304 through 001FC314, +38 OR slot selected by +A0 | 00602508 through 00602514, +30 OR slot selected by +58 |
| Skip on nonzero intersection | 001EF5BA, submesh +30 | 006027CE through 006027D7, live mesh +20 |

## Converter checks and counterexamples

All 439 SKEL entries went through the character writer with its defaults. Two rigid samples went through the simple writer and two large, multi-buffer XRND samples through the arena writer. The latter are structural test inputs chosen by key. Their original filenames were not inferred. No PTX companion or custom LOD option was supplied. Hash stems were used except for the named rock. This does not test filename-specific handling such as the worldmap override.

| Key | Writer | Xbox submeshes | PC meshes | PC vertex counts | PC indices |
| --- | --- | ---: | ---: | --- | ---: |
| A30FFE34 | Simple | 1 | 1 | 134 | 480 |
| 41D160ED | Simple | 3 | 3 | 514 | 1,320 |
| 4D783347 | Character | 10 | 2 | 3,088 | 15,978 |
| AC8CD09E | Arena | 1,985 | 39 | 65,519 and 4,376 | 140,271 |
| BA71411A | Arena | 3,141 | 62 | 65,498 and 12,196 | 166,833 |

The structural checks cover VERS, vertex sizes, material and vertex array bounds, element sizes, index ranges and counts. All 443 passed. Texture-pair merging, dynamic visibility, material fidelity, skin weights and visual equivalence require separate evidence.

For the character comparison the baseline is Xbox level zero with dynamic exclusions set to zero. The audit records the actual source ordinals chosen by the decoder, then resolves each emitted MESH +14 against the **output** STYP and SELS. It compares named non-LOD memberships, allowing bit renumbering. Exclusion of higher detail-level alternatives is counted separately.

| Result | Submeshes | Interpretation |
| --- | ---: | --- |
| Matched | 2,774 | Retained with the same non-LOD membership names |
| Omitted | 343 | Eligible at level zero but absent from the conversion, across 63 models |
| Changed memberships | 78 | Retained but different or undefined visibility bits, across 16 models |
| Other levels | 8,296 | Ineligible at level zero and absent, excluded from the discrepancy count |

Two models have both kinds of difference. The union is 77 models, not a count of confirmed visual defects. The converter chooses a preferred bit from the frequencies of single-bit masks and requires that bit to be present. The Xbox renderer instead excludes intersections with the other LOD bits. It can retain a submesh with no LOD bit at all.

- **187E6E40** has no named distance levels. The three source masks 1, 2 and 4 mean set_Alive, set_Wounded and set_Dead. All three names survive conversion, yet only the first mesh remains.
- **0575B008** has a shield strap at source ordinal 6 with mask 200h. Its level-zero exclusion is 1E0h. The strap passes the static test and is absent from the six output meshes.
- **1CCC4CC2** has mask 05h on source ordinal 7, for level zero and beltSet. The writer produces 02h, which resolves to set_faceTop in the emitted visibility list. Converter_Character.py uses SELS string positions when remapping bits. Type 8 tint entries consume string positions without consuming type 1 visibility bits.

The [Unity Xbox reader](https://github.com/xexuxjy/xexuxjy-xna-games/blob/79fa71cbaaf1d947d1417d24df57f37a546664cd/GladiusUnity2021/ModelImporter/Assets/Scripts/Converter/XboxModelReader.cs#L1016-L1037) independently places the selection mask at submesh +30. Its [stride dispatch](https://github.com/xexuxjy/xexuxjy-xna-games/blob/79fa71cbaaf1d947d1417d24df57f37a546664cd/GladiusUnity2021/ModelImporter/Assets/Scripts/Converter/XboxModelReader.cs#L1452-L1489) separates the two 28-byte cases by skeleton presence. Its [strip expansion](https://github.com/xexuxjy/xexuxjy-xna-games/blob/79fa71cbaaf1d947d1417d24df57f37a546664cd/GladiusUnity2021/ModelImporter/Assets/Scripts/Converter/XboxModelReader.cs#L304-L350) begins with opposite parity to the simple converter. Compare the full coordinate and culling conventions before changing winding. The [GameCube reader](https://github.com/xexuxjy/xexuxjy-xna-games/blob/79fa71cbaaf1d947d1417d24df57f37a546664cd/GladiusUnity2021/ModelImporter/Assets/Scripts/Converter/GCModelReader.cs#L80-L95) describes a separate display-list path. The PAO extension alone cannot identify the layout.

## Replay and open questions

Run from the branch root with Python, Capstone and pefile. The optional converter run also needs NumPy and the three exact local scripts named and hashed in [audit_protius.py](../tools/audit_protius.py). The PC SHA-256 is `849aff9ea2f1057ef17c0b5216dc764f2c4e1d4146a3ea7b2b7b0331e7dfa0f0`. See [the original audit](GRAPHICS_AUDIT.md) for the Xbox hash.

```powershell
python -B tools/audit_protius.py ../Protius/default.xbe --pc ../Gladius/protius.exe
python -B tools/audit_protius.py ../Protius/default.xbe --pc ../Gladius/protius.exe --bec ../Protius/gladius.bec --converters ../Protius
```

The first command checks 37 direct calls, 75 other instructions, the component sizes and the OpenGL import. Adding only `--bec` surveys the prefixes. Adding `--converters` executes the hash-checked local writers in memory and saves CSVs under `build/graphics-audit/protius`. Use `protius_prefix.csv` for each exclusion array, `protius_converted.csv` for output sizes, `protius_sets.csv` for all SKEL ordinals and `protius_differences.csv` for the 421 rows to review. Source indices are zero-based ordinals in the 56-byte Xbox submesh block. Multiply by 56 to join the existing visibility and material reports by byte offset.

[PA01 through PA04](RUNTIME_TESTS.md) cover the remaining questions. The next comparison should track live selection events and the two vertex groups of the largest example. Keep original source membership and ranges available even if a later renderer combines compatible draws.
