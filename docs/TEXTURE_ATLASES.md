# Texture atlas ownership and interface changes

**In the Xbox build, atlas images have separate texture records that can share one allocation.** A wrapper can change on a menu transition while the underlying page stays resident. A named image may also exist as its own PTTP file. Any replacement experiment needs to record which source supplied the live record and which rectangle was bound.

This is static evidence from build 5558 and its Xbox archive. Addresses, offsets, masks and hashes are hexadecimal. Dimensions, counts and zero-based slot indices are decimal. The [runtime cases AT01–AT09](RUNTIME_TESTS.md) remain pending.

## The four objects to follow

| Object | Identity and state | Evidence |
| --- | --- | --- |
| PTX file | Path hash, file +0C references, +14 flags, +30 atlas counter, +34 list head | 001DCF60 and 001D9EB0 |
| Atlas page | PFHD with inline compressed data. A newly constructed page becomes the active source at 0041E644. | 001797CE–001797D3 |
| Alias record | Logical rectangle +0C/+0E and +18/+1A, allocation size +9C/+9E, copied header +74, Data +78, flag +1C mask 200h | 001EC7D8–001EC861 |
| UI wrapper | Pool object with record at +10 and wrapper-specific flags at +0A. UI panels, command queues and current bindings can refer to it. | 0011D710, 0017A440, 00117760 |

**Three meanings of an offset.** Positive inline offsets point into a PTDT span. A zero data offset on an ordinary valid atlas subimage takes the alias branch. The common bundle's two all-zero rows are special cases. FFFFFFFF refers to a [shared texture](SHARED_TEXTURES.md) in the surveyed files. A zero mip word on these atlases yields a single level. Particle sprite grids use a different mechanism described in [effects](EFFECTS.md).

### Constructing a page and its aliases

1. 001794A6 clears 0041E644. For version 3, 001D9EB0 requires at least two entries and checks the second data offset at PFHD chunk +40. On success it sets file +14 mask 80h and resets +30 to zero.
2. 00179763 sends a texture-cache hit to 00179897, which increments record +08. This bypasses the page assignment and list insertion below. On a miss, 001797A8 constructs a record. 001EC621 initially clears record +94.
3. In atlas mode a new nonzero-offset record sets 0041E644. For an alias, the constructor takes dimensions and five 32-bit header words from the current page. There is no separate texture data copy or direct increment of the page's record +08 in that branch. Page ownership inferred by file order assumes successful misses. A warm cache can alter the sequence.
4. 001797E8 installs the **first newly built record** at file +34. Later newly built records store a file pointer at record +94, and the prior record links to the next through +98. This is one file-wide list. The next page also joins it. The +94 field alone cannot identify the correct page.
5. A path request through 0011D710 takes a 20-byte wrapper from 0041E768. 0017A4BA looks up the normalized basename. A hit increments record +08 at 001ECE56. When the record has a +94 back-pointer, 0017A4D3 increments the associated file +30 and 0017A4DC sets its +14 mask 100h. A cached alias can therefore supply an ordinary path ending in .tga.

### Releasing the file and the page

- 0017A710 releases a wrapper's record through 0017A620. A nonzero remaining count at 0017A650 skips atlas detach. At zero the cache node is removed, then 00179D00 handles the file link, then the record enters the deferred queue.
- 001DD0C0 walks consecutive names on bundle release. The consecutive names matched all 552 atlas PFHD entries in this archive. Each hit can release a record, including entries that never had a UI wrapper. The PTX file's own +0C count drops afterwards.
- For a linked record, 00179D0B decrements file +30. With a nonzero result the routine unlinks the record. With zero it walks the remaining chain and clears +94 on other records. **Treat +30 as a separate counter.** Wrapper acquisition can increment it several times for one record. Detach occurs only when that record reaches zero. A second page can also be linked without a path wrapper. No +30 guard appears on the checked PTX +0C release or in the queued storage destructor.
- During [deferred release](SHARED_TEXTURES.md), 001EC137 tests mask 200h at record +1C. The branch at 001EC13B skips freeing shared storage for an alias. An eligible ready page with valid Data can reach the wait at 001EC16A and free at 001EC19B. The attribute that prevents a double free does not establish that every late alias draw is safe. Verify final use, unlink, drain and reuse separately.

### Worked example with two pages

Shop loads 1FC388CE at 0015963D and issues four path requests. During teardown 0015A6B0 releases the four wrappers first, then calls 001DD0C0 for the bundle at 0015A7B3. The UI order differs from file order.

| Name | Global wrapper | PFHD slot | Page slot | Origin after Y conversion | Logical size | Standalone key | Panel call |
| --- | --- | ---: | ---: | --- | --- | --- | --- |
| orn_shop1 | 0041890C | 2 | 0 | 169, 21 | 51 × 235 | 5959E797 | 0015DCFA |
| orn_shop2 | 00418910 | 3 | 0 | 0, 94 | 56 × 25 | 1EF99D47 | 0015DD23 |
| orn_shop3 | 00418914 | 1 | 0 | 0, 128 | 160 × 128 | 2399B4F7 | 0015DD4B |
| orn_shop4 | 00418918 | 5 | 4 | 0, 64 | 54 × 192 | 91B968E7 | 0015DD73 |

**Prediction for CT07 and AT02.** Assume an empty cache, successful creation and only those four wrappers. The six records begin with one reference each. The four aliases gain one more and file +30 reaches four. Releasing the wrappers first should leave each alias at one and +30 at four. During the consecutive bundle walk, page 0 has no back-pointer. Slots 1, 2 and 3 take +30 down to one. The second page at slot 4 can take it to zero and clear the remaining alias link before slot 5 retires. This is a conditional trace. Logging must test whether any other reference, callback or cached record changes it.

## Which assets are alternatives?

The audit examined all 3,775 PTTP files. The 11 atlas bundles contain 19 pages totaling 3,915,776 inline bytes and 533 alias entries with 532 distinct normalized names. Each page has a unique inline source for its key. The table shows page slot followed by the number of aliases associated with it on a cold walk.

| Bundle | BEC key | Page slots and alias counts | Total |
| --- | --- | --- | ---: |
| Classes_Large | 47A1370B | 0 → 120, 121 → 40 | 160 |
| battlehud_interfaceGUI_swingmeter | 1B2C9B41 | 0 → 111 | 111 |
| LeagueState | 7FF76CCB | 0 → 1, 2 → 30, 33 → 30 | 61 |
| SchoolState | A60AB03C | 0 → 30, 31 → 5 | 35 |
| InterfaceModule | F5325729 | 0 → 16, 17 → 7, 25 → 6, 32 → 2 | 31 |
| FormationState | 7C66DECB | 0 → 29 | 29 |
| InterfaceModule_LoadRegional_S | 0266756B | 0 → 27 | 27 |
| InterfaceModule_LoadRegional_E | EDC61749 | 0 → 25 | 25 |
| InterfaceModule_LoadRegional_I | 2836FA48 | 0 → 25 | 25 |
| InterfaceModule_LoadRegional_N | 9A162658 | 0 → 25 | 25 |
| ShopState | 1FC388CE | 0 → 3, 4 → 1 | 4 |

For every alias the audit found one single-entry PTTP file under a .tga archive path with the same case-insensitive basename, texture hash and logical dimensions. All 532 distinct candidate paths hash back to their BEC keys. Of 533 comparisons, 274 match the original spelling exactly. All atlas pages are DXT5. The standalone alternatives for 461 rows are DXT5 and for 72 rows are DXT1. A valid source switch can therefore affect alpha classification even with matching dimensions.

**Two cases where load order matters**

- **HUD and School.** `hud2_SP_lg_blue.tga` hashes to DEAEAB3E. The HUD request is at 0006DD15. The 14 × 20 alias is HUD slot 90 on a 1024 × 512 page at converted origin 901, 332. School has slot 30 on a 512 × 512 page at 65, 255. The standalone key is D446143E. The School wrapper at 0041889C can retain the existing HUD record if it is still cached. A name alone cannot determine the UV origin.
- **Steppes and Main Menu.** Six Steppes scroll gutter and scroll bar names also have inline payloads in Main Menu CD3033C7 slots 26–31. Their Steppes atlas slots are 10–15. Each also has a single-entry file. Capture the first provider and last release across menus.

**Where a cache miss reads bytes.** At 001ECB46 the synchronous path uses 001AE670, which checks the active PAK1 by basename through 001FA620 before submitting a file read. 001FA65D acquires a directory entry and 001FA665 drops its temporary reference. 001AE68A and 001AE692 take the size and data for the copy. 001AE630 submits the callback path through 001AE64E. Both reach 001AE440 for ordinary reads and 001AE465 expands the path. No matching atlas bundle, page or alias basename was present among 3,479 members of the 119 top-level PAK1 packages surveyed. This check covers only this archive and these package directories.

## Pixel and UV checks

For input X, Y, width w, height h and page size W × H, 001EC82F–001EC83C compute `y16 = (H - Y - h) & 0xFFFF`. The observed UI endpoints are `X/W`, `(X+w)/W`, `y16/H` and `(y16+h)/H`. The arithmetic for the high endpoint uses the zero-extended word plus the logical height. The [UI audit](UI_RENDERING.md) describes interpolation within these endpoints.

**Independent check.** Decode BC1 and BC3 in memory. Compare the logical top-left part of each standalone allocation with its page rectangle in RGBA. Average absolute channel error on a 0–255 scale within each alias, then weight each alias equally. For the 520 in-bounds rows the transformed Y gives **2.78** versus **80.31** for the original Y. The transform wins on 513 rows and ties on seven. Only 22 decoded regions match exactly. The standalone copies are useful alignment evidence. They cannot be assumed pixel-identical replacements.

**Thirteen edge cases.** Ten end one column beyond the right edge. The other three have a mathematical Y of −1. For each, compare the same overlapping local pixels under the mathematical transform and under the alternative of moving the full rectangle one pixel inward. The mathematical placement has lower error in all 13. No sample outside a page was read. This does not tell us what the GPU samples at the missing row or column.

| League slot | Nordagh name | Global wrapper | Request | Standalone key |
| ---: | --- | --- | --- | --- |
| 60 | league_tournKey_unlockedN.tga | 00418878 | 0013A115 | FBD9C1AC |
| 61 | talisman_sm_offN.tga | 0041887C | 0013A1F4 | 731D686A |
| 62 | talisman_smN.tga | 00418880 | 0013A2D3 | 53D5D3F3 |

All three use page 33, height 256, input Y 226 and logical height 31. The intermediate result is −1, stored as FFFFh. Zero-extension at 001C2751 and 001C27B4 predicts V endpoints **255.99609375 and 256.1171875** on the full rectangle path. The UV rectangle, quad and region paths also use unsigned reads. This 16-bit coordinate and the 32-bit external-data offset refer to different fields. Capture the actual wrapper, sampler and final vertices. Do not assume a visible defect or silently move the artwork.

## Switching resources while the interface is active

The audit pairs writes of the result of 0011D710 with loads of the same global before 0017A710. It tracks 165 distinct wrapper slots in six groups. Counts below include conditional sites and alternatives across regions. Runtime activity and callers beyond these six groups require separate checks.

| Group | Load | Release | Slots | Fixed or region-specific paths | Paths with an atlas candidate |
| --- | --- | --- | ---: | ---: | ---: |
| Shared interface | 0012BB40 | 00133E00 | 49 | 49 | 48 |
| Regional | 0011E2F0 | 0011FEC0 | 28 | 106 | 106 |
| Formation | 0010D440 | 0010EA80 | 31 | 31 | 31 |
| League | 00139C30 | 0013A4A0 | 26 | 43 | 43 |
| School | 00145150 | 00145E50 | 27 | 37 | 37 |
| Shop | 00159630 | 0015A6B0 | 4 | 4 | 4 |
| Total | | | 165 | 270 | 269 |

All 270 paths resolve to separate single-entry files. The sole path without a matching atlas alias is `data/texture/gui/icon_skill_neutral.tga` at 0041862C, key BD6E179D. The tournament-specific League slot is counted separately below.

### Region changes and the School override

- The current game region lives at +50 of 00394DD8. Values 0–3 map to Expanse, Imperia, Nordagh and Steppes. Their directories are exp, imp, nor and ste. 000422E0 uses case-insensitive names and defaults an unknown name to index 1.
- 00042200 and 000429E0 compare the new region with +50. On change they call 0011FEC0, write the new index and call 0011E2F0. The loader records its input at 0037E57C before checking the active byte 0041864C. The active path selects two existing backgrounds at 004184AC/B0, builds the regional PTX and requests wrappers. Steppes alone takes the two extra frame side requests at 0011F349. The final `empty` class portrait belongs to Classes_Large.
- 0011FEC0 clears the selected backgrounds, releases wrapper slots and then the bundle at 00418478. The active teardown tail jumps to the queue drain at 0012057A. Teardown can complete before the next load even if a pending resource remains in a queue.
- 00153DDF–00153DFF release the current regional interface, load School textures and pass region 1 when campaign field +4C is 1 (Valens), otherwise 2 (Ursula). 00145879 also gates ornaments 7 and 8. 001595ED–00159604 drop the override, release School textures and reload the game region from +50. These calls change the displayed theme without requiring a write to +50.

### Tournament selection

At 0006E01B the game passes `data/config/world.tok` (09EA8D41) to 000C9E30. The keyword table at 0037DED4 and switch at 000CA15C distinguish TOWN and ARENA. The record stores the town name at +1C and the arena name at +20. The current town is at 00410D90. 0013A35D checks for one, then 0013A385 uses +20 to build `$t\gui\tourns\tourn_<arena>.tga`. A successful existence test at 0013A3B3 permits a wrapper at 00418870.

All 44 arena names have a corresponding league file. Eighteen have a tournament image in this BEC, including two in Expanse, six each in Imperia and Nordagh, and four in Steppes. They cover the remaining 18 League aliases after the 43 fixed and regional matches. For example, the town Orin selects arena `orinskeep`, key C7EA4A8A, slot 43 on page 33. For the other 26 arena paths no corresponding BEC key was found. Actual menu eligibility and the existence probe still require a trace.

The draw first uses wrapper 00418868. Below the threshold compared at 0014267C the extra overlay is the lock at 0041886C. Otherwise league office +2A mask 2 selects a normal draw at 001426DB or a faded draw at 0014270A with factor 0.4. Both use 00418870. Trace a skipped request separately from a skipped draw.

### Where the caller survey stops

Counting the tournament matches, these six interface groups account for **288 of 533 alias rows** as potential inputs. This includes both candidate pages for the blue HUD element. The other 245 rows still have verified page and standalone matches. Their callers require further tracing.

| Remaining group | Rows | Full-path string with a possible immediate push |
| --- | ---: | ---: |
| Classes_Large | 149 | 3 |
| Battle HUD | 66 | 63 |
| InterfaceModule | 30 | 16 |

A separate search for complete $t paths in .rdata and possible push-immediate encodings in .text produced 103 byte matches for those 82 rows. It does not establish instruction boundaries, caller behavior or reachability. Dynamic construction is another source. For example, 0014D675 pushes the format at 00352150, `$t\classes\large\%s.tga`, before formatting the class image path. Start the next caller pass there.

### The binding that reaches the renderer

00117760 adds panel offsets and branches on +0C. The queued path calls 0006FAC0, then 001BFE90 and 001BF730. The command stores the wrapper at +1C at 001BF774. Replay at 001BE650 reads it and calls 00178DF0, then 001C2700. The immediate path 00071160 can call the same wrapper and rectangle helpers at 00071253 and 00071286. The raw pointer in the command makes queue ordering relevant during a menu change.

The wrapper check at 00178DF8 and the per-stage header comparison at 001EC1E5 use different identities. Switching from one alias to another can change the header address even if its Data value is identical. Log both addresses and the actual stage update.

The [XRND material route](MATERIALS.md) has a separate selection step. A match at 0020B1A4 writes the slot to object +0C and clears +04. 001FBF40 and three sites in the scissored draw code publish the current instance table at 004CF130. 0020A9E0 prefers a non-null +04, otherwise it reads that table. This pass established live replacement of UI wrappers and selection of instance tables. It did not establish a general in-place rewrite of a live model's GPU texture or identify every writer of +04.

## Reproducing the evidence

Run [the atlas audit](../tools/audit_atlases.py) from the renderer branch. It checks the original XBE digest, 122 direct calls and 129 other instructions, then verifies the archive, paired UI sites, arena paths and decoded comparisons. The pixel checks used Pillow 12.1.1 and NumPy 2.4.2. Decoder rounding can affect exact comparisons. No images are exported.

```powershell
python -B tools/audit_atlases.py ../Protius/default.xbe --bec ../Protius/gladius.bec
```

Reports stay in `build/graphics-audit/atlases/`.

| Report | Contents |
| --- | --- |
| pages.csv | The 19 inline pages, sizes, allocation dimensions and payload SHA-256. |
| aliases.csv | 533 rows with candidate owner, coordinates, UV endpoints, standalone path and overlap errors. Filter edge for right or top. |
| interface.csv | 270 candidate paths plus the tournament template. The final column gives bundle key, PFHD slot and page slot. A vertical bar separates alternatives. |
| remaining.csv | The 245 aliases outside the selected callers, with literal and candidate push addresses for follow-up. |
| arenas.csv | All 44 town and arena pairs, league and tournament path keys, archive presence and candidate page. Join to the tournament template at 00418870. |

For independent upgrades preserve the logical rectangle, original page, standalone alternative, alpha format, wrapper flags and selection scope. An edit to a standalone texture can remain invisible while a same-name atlas record is resident. A page-wide edit can also affect unrelated elements. The next static priority is to identify how the remaining class portraits and HUD names reach their wrappers, followed by pending-command ownership across menu changes.

## Ghidra function index

The following 42 names and function comments were verified in default.xbe. Fourteen additional audit bookmarks mark individual decisions and call sites.

| Address | Function | Observed behavior |
| --- | --- | --- |
| 000421C0 | `GameFlow_GetCampaignLead` | Read +4C. The neighboring name selector maps 1 to Valens and other values to Ursula. School interface setup uses this value independently of region +50. |
| 000421D0 | `GameFlow_GetCampaignLeadName` | Return Valens for +4C equal to one and Ursula otherwise. Used here to interpret the school theme selector. |
| 000421F0 | `GameFlow_SetCampaignLead` | Write the supplied campaign selector to +4C. The school theme code reads it via 000421C0. |
| 00042200 | `GameFlow_SetRegion` | Skip an unchanged +50. Otherwise release the regional interface at 0004220F, store the new index and request its textures at 00042218. |
| 00042230 | `GameFlow_GetRegion` | Return region index +50. Used by interface initialization, league texture resolution and the school exit restore path. |
| 000422E0 | `GameFlow_ParseRegionName` | Compare names ignoring case. Expanse, Imperia, Nordagh and Steppes map to 0, 1, 2 and 3. The arithmetic after 00042331 returns 1 on an unknown name. |
| 000429E0 | `GameFlow_SetRegionByName` | Parse with 000422E0. On a change release the regional wrappers and bundle, update +50 and reload via 00042A03. |
| 00042A10 | `GameFlow_GetRegionName` | Translate +50 to Expanse, Imperia, Nordagh or Steppes. An out-of-range value returns Error. |
| 0006FDF0 | `UI_QueueFadedImage` | Multiply the caller factor by 0037CE00. Below one rescale the high color byte and preserve the low 24 bits. Queue the wrapper at 0006FE61. |
| 000C8860 | `Town_GetCurrent` | Return 00410D90. League interface setup reads the arena string at town +20 after the second call at 0013A380. |
| 000C8BB0 | `Town_NotifyEntered` | Set town +14 to one and send EnterTown with arena string +20 or an empty fallback. Called via 000C901A. |
| 000C8D50 | `Town_SetCurrent` | On a change clear the old league office and shop, take the incoming office +0C and shop +08 if present and publish the town at 00410D90. |
| 000C8E10 | `Town_FindByName` | Scan 00410DA0 following +00. Compare the requested name with town +1C ignoring case. Return the matching record or null. |
| 000C8E50 | `Town_FindByArena` | Scan 00410DA0 following +00. Compare against arena +20 ignoring case. Used after a town name miss at 000C9323. |
| 000C9310 | `Town_SelectByTownOrArena` | Look up town +1C first and arena +20 second. Tail jump to 000C8D50 on a match. Leave the selection unchanged if neither matches. |
| 000C9AE0 | `Town_FindOrAddWorldEntry` | Search by name first. On a miss append a 2Ch-byte entry with town name +1C, numeric field +24 and region string +10. Called for TOWN at 000C9F53. |
| 000C9E30 | `Town_LoadWorldTable` | Read world.tok from 0006E01B. Use the keyword table at 0037DED4. TOWN selects or adds a record. ARENA writes string +20 and numeric field +26. League artwork uses +20. |
| 0010D440 | `Formation_LoadInterfaceTextures` | Request formationstate.ptx at 0010D44D, store its file at 004183FC and populate 31 wrapper slots via 0011D710. Release partner 0010EA80. |
| 0010EA80 | `Formation_ReleaseInterfaceTextures` | Release and clear the 31 formation wrapper slots before releasing the bundle at 0010F1C5 if 004183FC is set. |
| 00117760 | `UI_DrawImageAtPanelOffset` | Add panel +04 and +08 to XY. If byte +0C is set queue the wrapper at 001177A1, else draw immediately at 001177D1. Shop ornament calls start at 0015DCFA. |
| 001177E0 | `UI_DrawFadedImageAtPanelOffset` | Add panel +04 and +08 to XY. Route to the faded queue helper at 00117824 or immediate image at 00117861 based on +0C. League calls with factor 0.4 at 0014270A. |
| 0011D710 | `UI_CreateTextureWrapperFromPath` | Take a 14h-byte wrapper from 0041E768 and initialize from the requested path with arguments 2,0,0 at 0011D760. Callers save EAX as the wrapper. |
| 0011E2F0 | `UI_LoadRegionalInterfaceTextures` | Record the requested region at 0037E57C. When 0041864C is set, choose exp, imp, nor or ste, select the background pair, request the regional bundle at 0011E4A5 and build wrappers. |
| 0011FEC0 | `UI_ReleaseRegionalInterfaceTextures` | When 0041864C is set clear the selected background pair and release regional wrappers. Drop 00418478 via 0012056E if present, then tail jump to drain at 0012057A. |
| 0012BB40 | `UI_InitializeInterfaceResources` | Guard with 0041864C. Register interface resources, set up shared wrapper slots and request the current region at 0012BF69. Teardown entry 00133E00. |
| 00133E00 | `UI_ReleaseInterfaceResources` | Release interface resources and wrapper slots, call regional teardown at 00134A96 before clearing 0041864C, then drain resource queues at 00134AB9. |
| 00139C30 | `League_LoadInterfaceTextures` | Request leaguestate.ptx at 00139C54. Build fixed and region-dependent wrappers. Check the tournament path at 0013A3B3 before creating the optional 00418870 wrapper. |
| 0013A4A0 | `League_ReleaseInterfaceTextures` | Release and clear up to 26 league wrapper slots including optional 00418870. Release 00418884 through 0013AAB8. |
| 00145150 | `School_LoadInterfaceTextures` | Request schoolstate.ptx at 00145174. Choose imp or nor by campaign selector and gate ornaments 7 and 8 at the second selector read. Store the file at 004188FC. |
| 00145E50 | `School_ReleaseInterfaceTextures` | Release and clear up to 27 school wrapper slots before the bundle at 001464A6. The caller can restore regional textures via 00159604. |
| 00159630 | `Shop_LoadInterfaceTextures` | Preload shopstate.ptx into 0041891C. Request orn_shop1 through orn_shop4 in order into 0041890C through 00418918. Their PFHD slots are 2, 3, 1 and 5. |
| 0015A6B0 | `Shop_ReleaseInterfaceTextures` | Release the four shop wrappers at 0015A6C6, 0015A703, 0015A73A and 0015A778 before dropping the bundle at 0015A7B3. |
| 001AE440 | `File_StartWholeFileRead` | Expand the path and open the input. Determine size and buffer, issue the selected read at 001AE5BB or 001AE5CB and clean up on failure. Shared by immediate and callback callers. |
| 001AE630 | `File_ReadWholeWithCallback` | Forward callback and context to 001AE440 at 001AE64E with the last two arguments zero. Forward length when requested. Texture caller 001ECB31 uses completion code 001EBF50. |
| 001AE670 | `File_ReadWholeBlocking` | Try the active pack first. Copy member bytes on hit. Otherwise submit a read via 001AE757 and service loading updates while waiting on 0037FD98. Used at 001ECB46. |
| 001E5AB0 | `Pack_ReleaseMemberReference` | With 004CF1DC active decrement member +0C. Called after the temporary lookup at 001FA65D. |
| 001E5AD0 | `Pack_CloseActive` | If present call 004CF1EC on the active base, then clear 004CF1DC, 004CF1E0 and 004CF1E4. Does not walk the texture cache. |
| 001E5B10 | `Pack_IsActive` | Return whether 004CF1DC is nonzero in AL. Gates the pack probe at 001FA621. |
| 001E5DE0 | `Pack_GetMemberSize` | Return member +08 if a pack is active, otherwise zero. Blocking reads use this length for the copy. |
| 001E5E00 | `Pack_GetEntryDataAddress` | Return active base 004CF1DC plus member +04, or null without an active pack. Used by the blocking read at 001AE692. |
| 001E60F0 | `Pack_ContainsMember` | Check the active pack directory for the filename and extension via case-insensitive comparison at 001E61D1. No member reference increment in this probe. |
| 001FA620 | `Pack_TryBorrowMemberByPath` | Require an active pack and a path separator. Test the basename, acquire via 001E5F50 and drop its temporary reference before returning the directory pointer. |
