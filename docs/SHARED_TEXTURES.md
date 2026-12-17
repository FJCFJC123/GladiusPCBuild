# Shared textures and cache lifetime in build 5558

**The Xbox archive supplies every FFFFFFFF reference from one common PTX.** The executable requests that bundle during display setup. The version 3 loader looks up each normalized name before it considers the data offset. A hit retains the existing record. The only explicit comparison of the offset with −1 in this loader is inside version 2.

This is a static audit of the original default.xbe and gladius.bec. A provider is an inline record with an exact source name and matching cache hash. A candidate binding links a PTX slot to an XRND object and stage command. [Runtime cases CT01–CT07](RUNTIME_TESTS.md) cover residency, selection at draw time and lifetime. All remain pending.

## From startup to the model

1. **Common request.** At 001CEB4E display initialization enters 001BDCC0. EBX is zeroed at 001BDCEB. Four pushes of EBX and the string at 00356BAC lead to the call at 001BDE09. The literal is `$t\xbox\common\CommonTextures.ptx`. Path expansion uses `\data\texture` at 00356104. The normalized BEC path `data/texture/xbox/common/commontextures.ptx` hashes to **8A7F1F21**. This call requests immediate loading with no TXTR input or wrapper output. The caller does not retain the return value here.
2. **PTX cache.** 00179BB0 replaces the extension at 00179BD5 and calls 001DCF60 at 00179BE7. 00179C30 provides a parallel request path. The file cache at 004CAEF0 hashes the requested path through 001878D0. The 32 buckets have eight-byte stride. Node +08 holds a copied key, +0C the hash, +10 the file. The first matching hash with a file increments file +0C at 001DCFB9. On a miss, 001DCFF0 constructs the file and 001DD039 inserts the node on success. The BEC path hash is a separate calculation.
3. **Walk gate.** The immediate request calls 00179420 at 00179C0D. The file needs +14 mask 08h or successful finalization via 00179471. With neither output nor TXTR input, file +0C greater than one skips the walk at 00179494. Model preparation supplies the address of model +18 at 001E482E or 001E4891, so even a file hit can build a fresh wrapper table. The deferred path calls 00179420 at 001E489E. The PTX pointer lives at model +08.
4. **Version gate.** On the first version 3 walk, 001795EF rebases PFHD +14 into NMPT. File +14 mask 400h guards relocation on later walks. At 00179647 the version comparison sends version 3 directly to 001796C1. The `cmp eax, -1` at 00179684 belongs to version 2 offset adjustment. All 3,775 standalone PTTP files in this archive are version 3.
5. **Texture cache.** At 001796CD the engine normalizes the basename, uppercases it and removes .TGA. It keeps variant text. 001878D0 folds each byte with DFh during the CRC update. 0017970B selects a bucket at 0041E658 using the low five bits. The first matching node +0C supplies record +10. There is no descriptor, content digest or ready-bit comparison on this hit branch. 00179763 jumps to 00179897, incrementing record +08. A cache hit with a smaller local declaration still reuses the existing record.
6. **Miss.** 001797A8 invokes 001EC600 with flags 100h. The constructor starts +08 at one. For a supported format the unsigned branch at 001EC6AC selects the atlas path only for zero. Other offsets enter entry-relative addressing at 001EC6B2, then the [texture upload](TEXTURE_UPLOAD.md) path. There is no second common-file lookup at this decision. A miss on FFFFFFFF has no valid local payload. Preserve the external reference and report an unresolved dependency if its provider cannot be found. The normal insertion site is 00179842.
7. **Wrapper and material.** The output allocation at 00179533 has room for the PFHD count plus a null terminator. If output exists, 001798DF creates a wrapper, 001798F7 sets +0E to 3 and 001798FD stores the record at +10. The record's 40h flag propagates to wrapper +0A. 00179912 writes the slot in PFHD order. The common preload skips wrapper creation. A later TXTR comparison at 00179A63 can mark +0A mask 1000h and transfer addressing bits to +0B. It does not replace the record here.
8. **Binding.** [Material setup](MATERIALS.md) publishes the instance table at 004CF130. 0020B0C0 uses the variant-aware name comparison during XRND preparation. On a bind at 001EEF6C, 0020A9E0 prefers object +04 when nonzero, else selects current table index +0C. A live wrapper leads to record +10 relative to the wrapper, then header +74 relative to the record. Overrides, table changes and suppressed binds remain possible.

At the end of the walk 001799BD saves the PFHD count to file +24. The code retains DTNT data at +28 if present, and a NAME or NMPT chunk pointer at +2C. At 00179B7F it writes an END. tag after the PFHD region and passes the reduced extent to 00176C80. A cached PTX pointer alone is insufficient evidence that the original inline bytes remain available.

## Shared providers

Slots are zero-based. References count PFHD rows with offset FFFFFFFF. Files count distinct referencing BEC keys for each texture. Differences compare full format and mip words, dimensions and stored length.

| Slot | Original name | Cache hash | Dimensions | Format | References | Files | Differences |
| ---: | --- | --- | --- | --- | ---: | ---: | ---: |
| 0 | `skygold_R.rm.tga` | F798E2EF | 256 × 256 | DXT1 | 880 | 876 | 4 |
| 1 | `teeth.tga` | B1D8DFDD | 64 × 64 | DXT1 | 518 | 518 | 2 |
| 2 | `eye.tga` | 1B9E1C29 | 128 × 128 | DXT1 | 348 | 348 | 22 |
| 3 | `skygold_R.tga` | 5F8C49FA | 256 × 256 | DXT1 | 274 | 274 | 0 |
| 4 | `shieldstraps_shieldstraps_A.ra.tga` | D80C0044 | 128 × 128 | DXT5 | 210 | 210 | 0 |
| 5 | `citizenImpF_eye_var01.tga` | 0D62759F | 64 × 64 | DXT1 | 47 | 47 | 0 |
| 6 | `eyeshine_R.rm.tga` | BD4C9723 | 64 × 64 | DXT1 | 46 | 46 | 0 |
| 7 | `crowdWomanHighImp_skin_var05.tga` | 5C4D356C | 512 × 512 | DXT1 | 35 | 35 | 0 |
| 8 | `skinshine_R.rm.tga` | 33F91F6D | 128 × 128 | DXT1 | 33 | 33 | 0 |
| 9 | `grid512.tga` | 3BF2249A | 512 × 512 | DXT1 | 29 | 29 | 0 |
| 10 | `eye_eyeBlue_alpha.ra.tga` | B397D237 | 128 × 128 | DXT5 | 29 | 29 | 0 |
| 11 | `skyblue_R.rm.tga` | 0A9AAAFB | 256 × 256 | DXT1 | 27 | 27 | 0 |
| 12 | `blank_colors.tga` | 45CCF413 | 128 × 128 | DXT1 | 23 | 23 | 0 |
| 13 | `medal_valens_var01_medal_valensA_var01.ra.tga` | 81CFAACE | 128 × 128 | DXT5 | 21 | 21 | 0 |
| 14 | `eyeBlue.tga` | 24462CC4 | 128 × 128 | DXT1 | 21 | 21 | 0 |
| 15 | `eyeS.tga` | B0CB063E | 64 × 64 | DXT1 | 21 | 21 | 0 |
| 16 | `arrows_var01.tga` | 5C697B40 | 128 × 128 | DXT1 | 11 | 11 | 0 |

- **Logical entries.** 2,573 of 9,082 PFHD rows point outside their bundle this way. They span 1,308 keys. Sixty-one keys contain only these references, 72 rows in total. All 17 names have a single inline source among the 5,974 payloads. No other inline entry shares any of these 17 hashes.
- **Archive aliases.** Grouping by archive offset, stored length and unpacked length gives 1,032 distinct consumer spans and 1,909 distinct referenced rows by span and PFHD position. Counting BEC keys alone would overstate the number of copies.
- **Storage evidence.** The 17 common payloads total 612,096 bytes. Consumer declarations sum to 74,645,184 bytes by key or 52,651,648 bytes after grouping identical spans. These figures support a space-saving explanation. They measure declared texture lengths. Compression, aliases, packing and the unknown layout of a hypothetical inline build prevent an exact disk-savings estimate.
- **Metadata.** 2,545 rows agree. In 26 keys, 28 rows declare smaller sizes. For `eye.tga`, 18 declare 64 × 64 and four declare 32 × 32 against 128 × 128. Two teeth rows declare 32 × 32 against 64 × 64. Four sky rows declare 16 × 16 against 256 × 256. All 210 strap rows match. Check CT03 before inferring which mip levels were selected.

## Which references can reach a draw?

The audit starts from 1,832 XRND models. It substitutes .ptx and _var01.ptx through _var06.ptx for .pax or .pao in the archive CRC, then compares normalized texture names using the [material audit](MATERIALS.md) rules. This second comparison removes variant spans. BEC path matches indicate possible pairings. A callback, remap or manually assigned PTX can change them.

| Static result | Rows | Interpretation |
| --- | ---: | --- |
| One slot and a matching object with a stage command | 2,530 | Includes 342 eye rows and 206 strap rows. |
| Multiple slots for one object | 8 | Ursula Advanced B1325455, outfits 1 through 4. Both slots 2 and 4 match the same sky object in each outfit. Count each program's binds only once. |
| Model found, no matching object | 13 | Eight skygold_R rows, four strap rows on Ogre A042C0E9 and one skygold_R.rm row on 9DD4F548. |
| No same-stem model candidate | 22 | Ten PTX keys including six ChannelerExp aliases, three shields and staff_kinetic. Its storage is also used by staffcs_kinetic. |

The 2,551 rows with a model candidate span 1,298 PTX keys and 923 models. A missing candidate under this convention leaves runtime routing open. A PFHD entry can participate in a load even when no stage command takes it.

**Valens No Amulet** provides both requested examples in one model. BEC keys 8208A4AE and B5BD42BA correspond to the same stem under `data/characters/valensnoamulet/`. The two other slots contain inline skin and armor. Command counts are static occurrences.

| Texture | XRND object | Model PTX slot | Common slot | Stage 0 | Stage 1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| teeth | 0 | 0 | 1 | 1 | 0 |
| skygold_R.rm | 2 | 1 | 0 | 0 | 5 |
| eye | 4 | 3 | 2 | 1 | 0 |
| shield straps | 5 | 5 | 4 | 1 | 0 |

## Ownership and release

[Atlas ownership](TEXTURE_ATLASES.md) follows zero-offset UI subimages, shared page headers, the file +30 counter and the order of wrapper and bundle teardown.

The PTX file, model wrapper, texture record and graphics allocation have separate lifetimes. Addresses and structure offsets below are hexadecimal.

| Object | Acquire or reuse | Release and retirement |
| --- | --- | --- |
| PTX file | 001DCF60 looks up the path. A live hit increments +0C. | 001DD060 decrements +0C. At zero, remove the path at 001DD07F, OR +14 with 10h and queue on 004CAFF0/004CAFF4. |
| Wrapper | 0017A510 links a fresh wrapper at 0041E64C. A copy at 0017A3B0 retains its record at 0017A40F. | Model release calls 0017A710 at 001E4982. The wrapper drops its record at 0017A72F and unlinks. The model later releases the PTX at 001E49F5. |
| Texture record | PFHD, buffer and path hits increment +08 at 00179897, 001ECCE6 and 001ECE56. Each path uses 0041E658. | 0017A620 decrements +08 when the flag is zero. At zero it normalizes +20, removes the first matching node at 0017A687, handles atlas links, sets +8C mask 10h and queues on 0041E758/0041E75C. |
| Atlas links | Linked wrapper acquisition can increment PTX +30 and set +14 mask 100h. PTX +34 heads a chain through record +98. | 00179D00 uses record +94. It decrements file +30 and either unlinks the record or clears other +94 pointers at zero. Storage ownership still depends on +1C mask 200h. |
| Ready storage | Header at record +74. Check +8C and header Data at +78. | 001EC120 skips failure mask 20h and alias mask 200h in their respective fields. With +8C mask 08h clear it can free pending data +90. For ready storage with +78 different from FFFFFFFF, follow the wait at 001EC16A through reset, tracking and free at 001EC19B. |

**When may a replacement become visible?** [Valens Advanced](APPEARANCE.md) uses hash 588C037C for two different skin payloads. Loading 8CCA6576 while A1209F41 still owns that key predicts another reference to the existing record, even if a new wrapper table is allocated. If the old count reaches zero, the node leaves the lookup table before destruction. A later miss with valid inline data can populate the key while the old record is still queued. The reverse load order predicts the reverse winner. Retained previews, wrapper copies and binding overrides can postpone or obscure a change. Capture OA06 and CT05 together.

**Other entry points.** 001ECC30 can initialize from a supplied buffer on a miss. 001ECDC0 can start a read through 001ECA90. It checks failure mask 20h before insertion. A path wrapper starts at state 2 and 00179D90 can poll it to 3. The constructor and wrapper readiness checks differ from the direct PFHD cache hit. Capture pending and ready states separately.

**Standalone release.** 001DD0C0 uses file +24 as a string count. It starts at the payload of the chunk at file +2C, preferring NAME when present and falling back to NMPT. It normalizes consecutive strings, searches the texture cache and releases hits at 001DD18E before decrementing file +0C. This differs from the model's wrapper-by-wrapper release. The repeated no-output request gate at 00179494 makes the caller's choice of release function important.

**One asymmetric table.** In all 3,630 nonempty PTTP tables the audit compared the name fetched through each PFHD offset with the corresponding consecutive release string. The only differences are common slots 17 and 18. Both 32-byte entries are zero, including the offset into NMPT, so rebasing selects the first name, `skygold_R.rm.tga`. On a successful cold preload the first 17 entries would create records and the last two would hit slot 0, predicting three references to F798E2EF. The sequential walk reads two empty strings after slot 16. No call releasing this specific preload through 001DD0C0 has been established. CT01 and CT06 must verify the counts and release route before drawing a conclusion about retention.

**Queue drains.** At 001CD566 the update enters 001BC4F0. The parallel entry at 001BC500 has the same order. Both visit texture records, PTX files and PAX files. The eligibility test is any bit in 0Ah at record +8C or file +14. A queued pending value of 11h alone fails. The completion code at 001EBF50 and 001D9E80 compares request +08 with +04, clears mask 01h and sets 02h on completion. Values 12h and 18h pass. The texture drain calls 001EC120 and returns the record to the pool at 0041E774. PTX recycling calls 001DA7F0 and 001782A0. [Resource lifetime](RESOURCE_LIFETIME.md) covers the graphics-side waits.

**Process exit.** Initializers at 0029C390 and 0029D640 clear the two 32-bucket tables and register 0029F210 and 0029F850 with _atexit. These routines dispose of keys and cache nodes. No per-node release of the +10 value appears in either cleanup loop. This establishes an independent exit path for cache metadata. It does not establish how long the common records live during gameplay.

**Diagnostic code.** 001FD020 references the strings `dump`, `Show list of textures` and `t:\texturelist.txt`. Its file branch enumerates both caches with callbacks 001FCD30 and 001FCCA0. The latter reads PTX +0C for the reference count. The texture callback reads record +08, both dimension pairs and the name. The format at 00359828 has five integer conversions and no string conversion despite the extra pushed name-derived argument. Registration and reachability are unverified. Log the fields directly for CT04–CT07. The diagnostic text alone would be unreliable.

## Implications for asset research

Keep the consumer's name, PFHD index, declared metadata and provider key separate. The same external payload can serve multiple logical sizes and multiple material roles. A replacement of the shared eye would have 348 potential consumer rows. A per-model eye upgrade needs a distinct selection rule to avoid changing every user of the shared name. The 108 ambiguous inline hash groups in [actor appearance](APPEARANCE.md) also show why the original cache hash by itself cannot identify replacement content. These are constraints for future experiments. No converter, game data or renderer was changed.

## Reproduce

From the research branch with the local reference files and Python dependencies used by [the graphics audit](GRAPHICS_AUDIT.md), run the following command. The optional names dictionary is read as text. Candidate paths must hash back to their keys.

```powershell
python -B tools/audit_shared_textures.py ../Protius/default.xbe --bec ../Protius/gladius.bec --names ../Protius/gcnamehashes.py
```

[The audit](../tools/audit_shared_textures.py) checks the original Xbox image digest, 95 direct calls, 132 other instructions, the startup path, the archive and the candidate bindings. Reports stay local in `build/graphics-audit/shared-textures/`.

| File | Contents |
| --- | --- |
| providers.csv | Common slot, name, cache hash, format and mip words, dimensions, stored size, reference and key counts, mismatches, predicted cold count and inline SHA-256. |
| references.csv | One row per FFFFFFFF slot, BEC storage tuple, consumer and provider metadata, optional path and binding status. Filter same_metadata to 0 for CT03. |
| model_candidates.csv | Candidate model, extension, outfit, matching PFHD slots, XRND objects and command counts by stage. Join on ptx and slot. |

## Ghidra function index

The 31 names and function comments below were read back from default.xbe. The 12 additional audit bookmarks mark decisions, code without defined function starts and call sites. The two diagnostic callbacks and two completion addresses above remain code locations.

| Address | Function | Observed behavior |
| --- | --- | --- |
| 00178340 | `Renderer_PropagateTextureAlphaFlag` | Propagate record +1C mask 40h from wrapper +10 to wrapper +0A. PFHD formats 42h and 43h set this bit. |
| 00178610 | `Renderer_InitTextureCacheNode` | Copy the key string at +08 and store hash +0C and record +10 in the texture cache node. Called from 00179220. |
| 00179180 | `Renderer_InitTextureWrapperFromBuffer` | Acquire a record from the buffer at 001791DD, store it at wrapper +10 and account for any linked atlas via 001791EA. |
| 00179220 | `Renderer_InsertTextureCacheNode` | Hash the normalized name at 00179243, initialize a node at 00178610 and prepend it in the selected bucket (hash & 1Fh). Texture table at 0041E658. |
| 00179300 | `Renderer_ClearTextureCacheNodes` | Walk 32 buckets, release each node key +08 and free the node. No release of the +10 texture record here. Exit entry 0029F210 supplies table 0041E658. |
| 00179C30 | `Renderer_RequestTextureBundle` | Replace the extension, acquire a PTX at 00179C67 and enter the PTTP record walk at 00179C8D on immediate requests. Parallel entry to 00179BB0. |
| 00179CC0 | `Renderer_CheckTextureRecordReady` | Accept record +8C mask 8 or tail jump to Renderer_FinalizePendingTexture at 00179CCC. |
| 00179CE0 | `Renderer_AddAtlasWrapperReference` | If record +94 points to a PTX, increment its +30 and set file +14 mask 100h. Distinct from the record +08 count. |
| 00179D00 | `Renderer_DetachAtlasTextureRecord` | For record +94 decrement file +30. Unlink from the +34 list via record +98 while references remain. At zero clear +94 on the other listed records. |
| 00179D90 | `Renderer_PollTextureWrapper` | Accept state 3. For state 2 with +10 present check record +8C mask 8 or finalize it, propagate flag 40h and advance to 3 if attached. |
| 0017A440 | `Renderer_InitTextureWrapperFromPath` | Acquire by path at 0017A4BA, attach record at +10, account for its atlas and set state +0E to 2. Poll immediately for a synchronous request with a record. |
| 0017A510 | `Renderer_InitEmptyTextureWrapper` | Link a wrapper at 0041E64C with +10 empty. The PTTP loader calls here at 001798DF before filling wrapper state and record. |
| 0017A580 | `Renderer_RemoveTextureCacheNode` | Hash the name and unlink the first matching +0C node. Release its name and node storage. Texture record destruction runs separately. |
| 0017A620 | `Renderer_ReleaseTextureRecord` | Decrement +08 when the flag argument is zero. At zero references remove the normalized key, detach atlas links, set +8C mask 10h and append to 0041E758/5C. |
| 001BC4F0 | `Renderer_DrainResourceQueuesOnUpdate` | Called at 001CD566. Drain texture records first, PTX files second and tail jump to PAX file recycling. Parallel sequence at 001BC500. |
| 001BC500 | `Renderer_DrainResourceQueues` | Drain texture records, PTX files and PAX files in that order. Same sequence as the update entry at 001BC4F0. |
| 001DA2A0 | `Ptx_InitFileCacheNode` | Copy path at node +08 and store hash +0C and PTX file +10. Called from 001DC740. |
| 001DA7F0 | `Ptx_DestroyFileContents` | Release file buffer +1C when present and drop the managed string at +08. Called at 001DCB0E during PTX recycling. |
| 001DC740 | `Ptx_InsertFileCacheNode` | Hash the PTX path, initialize a file node via 001DA2A0 and prepend it in the bucket selected by hash & 1Fh. File table at 004CAEF0. |
| 001DC940 | `Ptx_ClearFileCacheNodes` | Walk 32 buckets, release each node key +08 and free the node. No release of the +10 PTX file here. Exit entry 0029F850 supplies table 004CAEF0. |
| 001DCAC0 | `Ptx_RecycleQueuedFiles` | Walk 004CAFF0. Unlink files with any +14 mask 0Ah bit set, destroy contents at 001DCB0E and return the object via 001782A0. |
| 001DCCF0 | `Pax_RecycleQueuedFiles` | Scan 004CB0F8 for +14 mask 0Ah. Unlink eligible PAX objects and run their cleanup through 001D9FF0, 001D9B20 and 00176360. |
| 001DCDC0 | `Ptx_RemoveFileCacheNode` | Unlink the first matching +0C path hash from the PTX cache and free its key and node. File recycling is deferred. |
| 001DD0C0 | `Ptx_ReleaseBundleTextureReferences` | Walk file +24 consecutive names starting at [file +2C]+10h. Normalize each and release hits at 001DD18E. Then decrement file +0C and remove and queue the file at zero. |
| 001ECA90 | `Renderer_BeginTextureFileRead` | Initialize +08 to one. For a named path set +8C bit 0 and read into +90 via callback 001EBF50 or synchronously. Set mask 20h on null data. Finalize synchronous success. |
| 001ECC30 | `Renderer_AcquireTextureFromBuffer` | Normalize and search 0041E658. Increment hit +08 at 001ECCE6. On a miss initialize from the buffer at 001ECD43 and insert at 001ECD70. |
| 001ECDC0 | `Renderer_AcquireTextureFromPath` | Normalize and search 0041E658. Increment hit +08 at 001ECE56. Start a read on miss at 001ECEBB. Test failure mask 20h before insertion at 001ECF68. |
| 001FCEC0 | `Renderer_VisitTextureCacheWithContext` | Iterate 32 buckets. Pass node +10 and a caller context to the callback and count nonzero AL returns. The texture listing path at 001FD0D9 supplies 001FCD30. |
| 001FCF20 | `Ptx_VisitFileCacheWithContext` | Iterate 32 buckets. Pass node +10 and a caller context to the callback and count nonzero AL returns. The PTX listing path at 001FD114 supplies 001FCCA0. |
| 0029F210 | `Renderer_ClearTextureCacheAtExit` | Registered with _atexit at 0029C3CB. Pass 0041E658 to the cache node cleanup at 00179300. |
| 0029F850 | `Ptx_ClearFileCacheAtExit` | Registered with _atexit at 0029D67B. Pass 004CAEF0 to the cache node cleanup at 001DC940. |
