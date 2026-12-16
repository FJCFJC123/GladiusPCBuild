# Actor appearance from outfit selection to draw

**Changing outfits can change the texture bytes, tint defaults, both or neither.** Actor previews cache the outfit number separately from the actor pointer. A second cache holds PTX files by name hash. A third cache can reuse a texture record by name across files with different data. Each layer can change what a repeated load does.

This is static analysis of the [retail Xbox build](GRAPHICS_AUDIT.md) and the [surveyed archive](TEXTURE_UPLOAD.md). The results describe candidate paths and data differences. The game was not run. Addresses, keys, offsets, opcodes and masks below are hexadecimal. Counts, indices, sizes and dimensions are decimal. The raw reports stay local.

## Which outfit the actor requests

1. **Selection.** 0005D1A0 returns zero in AL if the record at actor +20 has mask 8000h set at +28. Otherwise the nonzero byte at +9E wins over the original at +9D. Only AL is meaningful. 00050DE0 separately tests the definition passed to it and can suppress variants before making this call. The actor object it prepares holds the actor data at +2C and the definition at +30.
2. **Naming.** When 00395140 is set, 00050E98 probes `$c\%sCinematic\%sCinematic.pax`. A successful probe appends Cinematic to the stem used in both directory and file name. Zero variant sends a null PTX input with the PAX path at 000510CB. A nonzero variant sends the PAX plus `$c\%s\%s_var%02d.ptx` at 00051049. This direct branch has no separate existence test for that numbered PTX before handing it to the controller.
3. **Controller.** At actor object +8C, 001A84E0 clears prior resources, forwards both path arguments, and stores its model at controller +28 (actor object +B4). Immediate loading calls 001A22E0 for pose buffers. 000512D0 leaves deferred work at actor object +34 state 2. 00051400 advances it to state 7 when ready.
4. **Request.** 001E4AA0 acquires the PAX and checks its configuration. It assigns model +A8 from the explicit path when non-null, otherwise from the PAX path. The cutscene callback below gets the last opportunity here to change +A8 before immediate or deferred polling. At 001E4814 the poll reads that string. 00179BD5 replaces the final extension with ptx and 00179BE7 requests the file. An already numbered stem survives the extension change.
5. **Temporary overrides.** The paths at 000DA23D and 000DA40F save the old +9E, write a temporary value derived from the first byte through +18, call 000D99A0 and restore +9E at 000DA259 and 000DA424. 000D9A28 enters 000512D0 during that interval. Looking only at the actor after the call can miss the value used to choose the path.

### Menu and preview reuse

00157C40 snapshots the outfit override to menu +114, copies tint entries and probes numbers 1 through 6, checking each file at 00157EA8. 00158970 handles the six Outfit choices and writes +9E. When the selection changes it refreshes the preview embedded at owner +14 and the other preview reached via menu +B4 then +14. The calls at 00158AEF and 00158AFD take different wrapper paths. Input mask 1080h can restore the saved override and repeat the refresh. The 2020h path saves the current byte.

At 0012CAE0 the current entry is at preview +2C, and the list starts at +24. A hit requires the **same actor pointer at entry +08 and the same effective outfit at +18**. Thus a reused actor pointer can lead to a different prepared model. On a miss with at least six entries the code tries to evict one. It prefers an entry with no actor object at +0C, then compares timestamps at +14 for candidates accepted by 0011B810. The no-candidate branch still reaches insertion, so six is an eviction threshold. A new entry can start immediately at 00118820 or wait for the delay at preview +30 to expire. Each wrapper tail-jumps to 00118930, which needs a populated entry before it can apply [tints](TINTS.md).

Reset defaults at 00158862 destroys and recreates the custom tint set at +A4 and clears +9E. If the old override was zero or equal to +9D the code reapplies tints directly. Otherwise it refreshes both previews. This distinction matters when testing a command that already has its tint enable byte set.

## Cutscene callback window

The existing symbol CutsceneState_InitState at 0010BAE0 is referenced by 0033C0AC. The initializer installs 0010B7D0 into 004CAED8 at 0010BBBC and 0010BA70 into 004CAEDC at 0010BBC6. It calls Scene_LoadSceneFile at 0010BBE9, walks the scene objects, then clears both slots at 0010BC3B and 0010BC41. These are temporary registrations. Model selection and deferred file completion may occur at different times.

- **Scene_TryOverrideOutfitPtx at 0010B7D0.** 001E5590 returns the attribute node. At 001E4AED the loader checks the presence of PTXCallback and then the pointer at 004CAED8. It does not parse the text value as a Boolean here. The call at 001E4AFF supplies the PAX and the address of model +A8. The callback queries ActorName using the PAX path at +0C. It looks through the list at [003EE8B0]+20, comparing actor +1C case-insensitively and following +10. A nonzero effective variant causes it to split directory and stem, cut at the first literal `_var` if present, and append `_var0%d.ptx`. At 0010B982 it tests the candidate. Only a successful probe reaches the assignment at 0010B9AD. The callback and direct format agree for outfits 1 through 6. Their padding rules differ above nine.
- **Scene_TryMergeActorTints at 0010BA70.** The code resolves ActorName and retrieves +A4 if present, else +A0. A non-null set goes to the enabled-only merge at 0010BAC8. A scan of the original .text found only the two writes referencing 004CAEDC directly. The Xbox image also lacks a literal TintCallback string in an ASCII case-insensitive search. The routine exists and is registered. Actual dispatch is unresolved. Keep this distinct from the verified model reapply path through 00118930.

Both callback entry points were code labels in Ghidra. Their instruction paths were checked against the executable. They are listed separately from the named functions below.

### Retail configuration

The archive entry 4F51266B for `data/config/pax.cfg` has eleven PTXCallback records. All eleven also carry TintCallback and ActorName. The checks below use the standard character directory and stem. A missing candidate under that convention does not rule out another directory or a reference supplied by a scene.

| Configured cinematic stem | ActorName | Matching XRND and base PTX | Matching numbered PTX |
| --- | --- | --- | --- |
| ludocinematic, urlancinematic, eijicinematic | Ludo, urlan, eiji | All three | 1–4 each |
| valenscinematic, valenssummercinematic, valensnoamuletcinematic | valens | All three | 1–4 each |
| ursulacinematic, ursulasummercinematic | ursula | Both | 1–4 each |
| valensadvancedcinematic, ursulaadvancedcinematic | valens, ursula | Both | None |
| gwazicinematic | Gwazi | Neither | None |

## Archive survey

The BEC path CRC starts at zero. XOR away the CRC of the old extension including its dot, advance the remaining contribution by the difference in suffix lengths using zero bytes, then XOR the CRC of the replacement suffix. The audit tests .pax and .pao keys and the full 1 through 255 range of the unsigned actor byte, using the direct path format. It checks the result against complete path hashes for all eleven configured stems and the six UI choices. Candidates must exist as PTTP files. The local gcnamehashes.py list supplies a hash-verified model or numbered path for every pair. Rebuilding each full path confirms the model, base PTX and numbered PTX keys. Of 92 stems, 82 use the standard character directory convention, nine are in crowd directories and one is under the helmet directory. Existence alone does not show that a particular actor or menu can request it.

There are **408 numbered candidates for 92 PAX models**. Of those models, 69 have four numbered candidates, six have five, and 17 have six. None exceeded six. Across all 475 bundles with DTNT, 115 match unnumbered models, 354 are numbered candidates and the remaining six resolve to `data/characters/channelerexp/channelerexp` with the base or _var01 through _var05 suffixes. The six keys share BEC offset 408717312 and the same sizes. ClassDefs names channelerExp, but neither the corresponding .pax nor .pao key exists in this archive. PFHD names include channelerImp. A live fallback to that model is unproven.

| Numbered candidate versus its base | Count |
| --- | ---: |
| PTDT payload and DTNT colors both differ | 252 |
| Only PTDT differs of those two checks | 21 |
| Only DTNT differs of those two checks | 6 |
| Neither differs | 129 |

120 of the 129 unchanged pairs share the same storage tuple. PTDT compares the entire chunk payload, including any padding. DTNT compares packed colors by name. For E525FDFB, darkgodcat, variants 1–3 change the Skin default with identical PTDT. For 8208A4AE, valensnoamulet, variant 1 shares storage with the base. Variants 2–4 change PTDT and four cloth and armor defaults. A changed default affects a draw only if a selection bit matches and the draw uses that value.

### Texture identity and table order

The audit compares each non-placeholder XRND object against the alternate PFHD table using the [existing name comparison](MATERIALS.md). All 2,159 object and variant combinations have at least one local stage command referencing the object. These are repeated comparisons of objects across candidate outfits. They do not count draws.

| Result | Comparisons | Example |
| --- | ---: | --- |
| Unique and still at the same index | 2,073 | Valens Advanced skin retains index 3 even when its stored bytes change. |
| Unique at a different index | 70 | Wolf BD30EAAC exchanges the front and back hair slots between 0 and 1. The 70 changes span 25 variants of six models. |
| Missing | 12 | Each of four Orin 6AE9925D variants lacks matches for the combined armor name and skygold_R.rm. The four 9C3D7147 helmet variants have zero PFHD entries. |
| Multiple | 4 | Each Ursula Advanced B1325455 variant has skygold_R.rm.tga at indices 2 and 4. Its armor and strap slots move one place. |

The helmet case is an archive pairing only. The two common attachment constructors below do not request a numbered file on their own. For all three exceptional models, observe whether the candidates are ever used before classifying the absent or duplicate entries as a problem.

### Same cache name, different content

The [PTTP loader](TEXTURE_UPLOAD.md) normalizes a record name at 001796CD. This step takes the filename, uppercases it and removes .TGA. It keeps variant text. The XRND name comparison can subsequently strip variant text. Using the same normalization for both steps would conflate distinct keys.

001878D0 starts at zero, clears bit 5 of each byte with DFh and applies the reflected CRC table update. This transforms punctuation and digits too. At 00187640 the table entry is the XOR of two 16-entry tables. The audit reconstructs all 256 values from the Xbox instructions. The PTX file cache at 004CAEF0 uses this function on the requested path. The texture cache at 0041E658 uses it on the normalized texture name. The separate BEC path CRC lowercases names and normalizes separators.

At 00179718 the loader compares the hash with cache node +0C. It takes the record from +10 and a live hit reaches the reference increment at 00179897, bypassing construction at 001797A8. Among 9,082 PFHD entries there are 4,245 distinct computed hashes. No hash in this sample combined different normalized tokens. **108 tokens have multiple distinct inline payloads** across 436 entries. Sixty of these groups also differ in dimensions. The content check hashes the entry-relative stored span. Zero offsets and FFFFFFFF references contribute no inline digest.

**A reproducible comparison for capture OA06** uses Valens Advanced 96957955. The skin token VALENSADVANCED_SKIN gives hash 588C037C, bucket 28. It is referenced by 38 stage-zero commands on this model. Both 512 by 512 DXT1 chains contain ten mip levels and 174,784 stored bytes. The first differing byte is at offset 76,978 decimal, within the first mip. The two ranges differ at 10,660 bytes. All four numbered keys point to one stored bundle. The standard cinematic PTX shares the base skin content.

| Bundle key | PFHD index | Inline SHA-256 prefix |
| --- | ---: | --- |
| A1209F41, base | 3 | 011ffdc72d68 |
| 5CFAC8CA, cinematic | 2 | 011ffdc72d68 |
| 8CCA6576, CB6A1FA6, F60A3616, 442AEA06 | 3 | 7e99918f46d8 |

Load order could matter if both resources share a live cache entry. Verify reference counts, eviction, wrapper remapping and the bound header. For an upgraded asset database, keep the PTX key, PFHD index and content identity available alongside the original name. A name alone cannot distinguish these payloads.

## Equipment also changes the parent mesh

0004F880 runs from the immediate path at 00051338 and the deferred path at 0005147F. The actor object's +37 gates mount creation. Slots +5C, +60 and +58 on the actor data receive scales from definition +68, +64 and +6C. For each eligible item, 00078A40 reads up to six consecutive name pointers at descriptor +14 through +28, stopping at null or empty. It prepends `set_`, requests type 1 on the **parent** PAX and stores the union at item +14. A missing parent model or PAX clears the mask. With +37 clear, the builder zeros those masks for present items. The +68 slot receives a mount request with unit scale and no mask computation here.

For a child controller 00053F0D passes a null texture path. The rigid branch builds a separate PTX name, but at 001E6C0E and 001E6C0F the rigid constructor pushes the **same PAX path twice**. The later extension replacement still derives a same-stem PTX. A new authoring tool should distinguish a changed attachment from a changed exclusion on the parent.

### Applying the masks in order

Calls at 00051B30 and 00051BEC reach 0004F120. With actor data present the destination is actor object +E4, also controller +58 because the controller begins at +8C.

1. Start with +64. Process Alive, Wounded and Dead from +70, +74 and +78 in order. For state +36 equal to 0, 1 or 2 respectively, clear the corresponding exclusion. OR in each other exclusion.
2. OR the shield strap union at +68. Include slot +5C's item mask only when its slot test succeeds, actor +104 exists and the intersection of actor +1B8 with the pointed-to record's +6C is zero.
3. OR the helmet tassle mask at +6C. On an eligible +60 item, descriptor byte +04 mask 2 first clears this exclusion. Then OR in the item mask. An eligible +58 item contributes its mask last. The three slot tests each require a non-null item and zero in the low two bits of item +08.
4. 001A5A4B copies the controller word to model +38. 001FC314 combines it with the active LOD mask and 001EF5BA intersects the result with submesh +30. [Visibility](VISIBILITY.md) describes other writers and the independent child draw.

In the surveyed type-1 records, set_shieldStrap occurs on 49 models and covers 61 submeshes. The plural set_shieldStraps adds one model and one submesh. No exact set_helmetTassle occurs. Only two models have the exact Alive, Wounded and Dead names. Prop barrel 187E6E40 assigns bits 01, 02, 04 in that order. Prop tombstone F017EB6D assigns 01, 04, 02. Test each with its own name map.

## Material constants and the previous draw

- Device creation clears context +D00 at 001EEBA5. 001EECA0 stores the zero-extended flag byte passed to Renderer_ApplyShaderRecord. The three identified direct calls supply command 09 byte +02 at 001EEF54, 4 at 0020A3A6 and 5 at 002268F7.
- Across 8,378 programs and 83,280 assignments, every serialized 09 uses 05. Whenever 02 is present, it precedes 09. Thus 001EF14A reads **incoming** +D00 mask 2. The known initial value and these flags all leave it clear, favoring the programmable material route. Runtime-generated commands, other entry points and indirect writes remain open.
- At 0020B059 the fallback starts with white RGBA at 0050AEF8 and a 16-word upload beginning at A4. At 0001CA38 the actor draw sets global RGBA 0037FDC4 to white, then stores zero to 004B2C84 at 0001CA65 after the shadow and before controller dispatch. The only four direct address literals for 004B2C84 in .text correspond to that store and three reads. A nonzero direct writer was not identified.
- Let M mean the enabled command color or the fallback, G the vector at 0037FDC4 and t the float at 004B2C84. For finite t equal to zero the material path writes M to A4 and A5. For nonzero finite t, the packed arithmetic at 001EF1FD through 001EF215 writes **all four lanes** of `M + t * (0.7 * G - M)` to A5. It then joins the common path and writes M to A5 again at 001EF269. That branch skips the A4 packet here. The last value seen at a draw requires the subsequent shader and device trace.
- Shader application independently checks t against 1 at 001EEE07. For other finite values it interpolates context RGB at +324 through +32C toward half the global RGB and uses context +330 for the fourth uploaded component. It calls 002A71E0 at 001EEEDD with the program's +110 value plus 60h. At zero the interpolated RGB equals the original context RGB. Keep this write separate from the material A4/A5 sequence.

## Reproducing the checks

From the repository root with the [audit dependencies](PROTIUS_MESH.md), run the [appearance audit](../tools/audit_appearance.py) with local inputs.

```powershell
python -B tools/audit_appearance.py ../Protius/default.xbe --bec ../Protius/gladius.bec
```

The binary check verifies the Xbox hash, 105 direct calls, 129 other instructions, the CRC tables, constants, selected address literals and naming strings. The BEC option adds the archive survey. In `build/graphics-audit/appearance` use the following local files.

| Report | Interpretation |
| --- | --- |
| appearance_callbacks.csv | Configured stems, ActorName, callback attributes and conventional path probes |
| appearance_variants.csv | One row per numbered candidate. The shared_storage field compares archive offset and sizes. The ptdt_changed field compares chunk bytes. |
| appearance_paths.csv | The optional --names input is read as text. The source field identifies which side the name list supplied. All three paths in each populated row are hash-checked. |
| appearance_slots.csv | XRND object and outfit, command counts, base and candidate PFHD indices, names, dimensions and inline data changes. A blank digest comparison means at least one side lacks inline data. |
| appearance_cache.csv | One row per PFHD record. Group by hash and compare nonempty inline SHA-256 values. |
| appearance_aliases.csv | The six unpaired channelerExp names, keys and shared archive range |
| appearance_masks.csv | Selection words and raw submesh membership counts before LOD, animation or equipment filters |

[Runtime cases OA01–OA09](RUNTIME_TESTS.md) are pending. Highest priority is the lifetime of 588C037C across base, numbered and cinematic loads. The next static pass should trace removal from 0041E658, FFFFFFFF references and conditions that replace a wrapper after a file-cache hit.

## Ghidra function index

The two cutscene callback code labels above are separate from these 29 functions in default.xbe. The original CutsceneState_InitState label is retained.

| Address | Function | Observed behavior |
| --- | --- | --- |
| 0005D1A0 | `Actor_GetEffectiveOutfitVariant` | Return AL=0 if actor +20 points to a record with +28 mask 8000h. Otherwise prefer the +9E outfit override and fall back to +9D. Used for actor loading, scene PTX selection and preview cache keys. |
| 0005D1C0 | `Actor_GetPreferredTintSet` | Return +A4 when non-null, else +A0. The scene routine at 0010BA70 merges enabled entries from only this set. Compare the two applications in 00118930. |
| 0005D610 | `Actor_NameMatches` | Compare name +1C with the supplied name using case-insensitive 00274545. The scene lookup at 0010B740 tests AL. |
| 0010B740 | `Scene_FindActorByName` | Walk from the head via actor +10. Return the first actor matching the requested name via 0005D610 or null. The callbacks at 0010B7D0 and 0010BA70 use 003EE8B0 then +20. |
| 001E5590 | `PaxConfig_FindModelAttribute` | Look up a model record then search its +08 list by attribute name. Return the node itself. The PTXCallback test at 001E4AED checks presence. |
| 0007A1E0 | `PaxConfig_FindAttributeInList` | Walk the linked list and return the first node whose +08 name matches via 001E4D50. Return null on miss. See 001E55A9 and 001E55D9. |
| 001E4D50 | `PaxConfig_AttributeNameMatches` | Compare node +08 with the supplied name via case-insensitive 00274545. Return one on equality. |
| 001AEA30 | `File_ReplaceExtension` | Copy the input path and replace text after the last dot, adding a dot if absent. Skip one leading dot on the requested extension. Used for ptx at 00179BD5. |
| 001AE8E0 | `File_PathExists` | Expand the path, then test the archive or open and close a file. Used for the cinematic PAX probe, outfit menu and scene PTX callback. |
| 00050DE0 | `Renderer_LoadActorModelVariant` | Choose the actor mesh stem, optionally append Cinematic when present, and pass an explicit numbered PTX at 00051049 or null at 000510CB to the controller at +8C. |
| 000512D0 | `Renderer_BeginActorAppearance` | Store actor and definition at +2C and +30. Start the model load at 00051316 or 00051367. Immediate work includes selections, shadow and mounts. Deferred work leaves +34 at 2. |
| 00051400 | `Renderer_PollActorAppearance` | Advance deferred +34 through selection, shadow and optional equipment work. At 0005147F build mounts and item masks. State 7 is ready. |
| 001A84E0 | `Renderer_LoadControllerModel` | Release prior resources, set path information and pass separate PAX and optional PTX inputs to 001E4B60. Store model +28 and initialize immediate pose buffers at 001A861D. |
| 001A8650 | `Renderer_InitModelController` | Initialize a controller, test for crowd, create the matrix at +40 and load its model with 001A84E0. Equipment caller 00053F0D passes a null PTX argument. |
| 001A7FD0 | `Renderer_ClearControllerModel` | Mark matching entries with status 3, release the +28 model via 001E48E0 and clean up controller resources. Used before replacement and on immediate pose initialization failure. |
| 001E6B50 | `Renderer_InitRigidModelInstance` | Initialize matrix +08, scale +0C through +14, model +18 and exclusions +1C. At 001E6C0E and 001E6C0F push the PAX path twice even when the caller supplied a PTX string. |
| 00157C40 | `UI_BuildAppearanceOptions` | Snapshot the selected actor outfit and tint set. Probe the cinematic PAX where enabled and check numbered PTX candidates 1 through 6 for the Outfit menu. |
| 00158970 | `UI_UpdateOutfitSelection` | Map Outfit 1 through 6 to actor +9E. Refresh both previews on change. Input 1080h can restore saved +114 and 2020h saves the current override. |
| 00158660 | `UI_UpdateAppearanceMenu` | Dispatch skin, hair and outfit options. Reset defaults reconstructs +A4 and clears +9E. Either refresh the models or reapply tints based on the previous override and +9D. |
| 0012CAE0 | `Renderer_SelectCachedActorPreview` | Compare actor pointer +08 and effective outfit +18 in the current entry and the list at +24. A miss can evict at count six. Set current +2C and build immediately or arm a delay. |
| 00118820 | `Renderer_CreateSelectedPreviewActor` | When the delay at +30 has elapsed, allocate a 500-byte actor object at current entry +0C and call 000512D0 using entry +08 and its +20 definition. |
| 0012D300 | `Renderer_RefreshEmbeddedPreview` | If owner +40 exists, refresh the preview at owner +14 from its current entry (+2C relative to the preview). Tail jump at 0012D319 reapplies tints. |
| 0012CDD0 | `Renderer_RefreshCurrentPreview` | If +2C exists, select its actor via 0012CAE0 and reapply tints via 00118930. An outfit change can switch entries even with the same actor. |
| 0004F880 | `Renderer_BuildActorEquipmentAndMasks` | Use actor +37 to gate mounts at +7C. Compute item +14 selection masks for slots +5C, +60 and +58 against parent model +B4. The +68 slot only requests a mount here. |
| 00078A40 | `Renderer_ResolveItemExclusionMask` | Read up to six names at descriptor +14 through +28. Stop at null or empty. Prefix set_ and OR type-1 bits from the parent PAX into item +14. Missing model or PAX clears the mask. |
| 0004F120 | `Renderer_UpdateActorExclusions` | Compose actor +E4, also controller +58, from +64, state +36, strap and tassle bits, and gated item +14 masks. See calls at 00051B30 and 00051BEC. |
| 0001CA10 | `Renderer_DrawActorAndEquipment` | After the shadow, set 0037FDC4 to white RGBA and 004B2C84 to zero before dispatching controller +8C. Separately gate equipment list +7C and optional world labels. |
| 00187640 | `Hash_Crc32TableEntry` | XOR the high and low nibble contributions from two 16-entry tables. All 256 results match the reflected CRC32 table. Called by 001878D0. |
| 001878D0 | `Hash_NameWithBit5Cleared` | Start at zero, mask each non-null byte with DFh and use 00187640 for the reflected CRC update. The PTX and texture caches use this hash. The BEC path hash has different input rules. |
