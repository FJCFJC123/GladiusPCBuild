# Portrait, HUD and interface atlas callers

**The Xbox build has a candidate request route for each of the 533 atlas rows.** The [first survey](TEXTURE_ATLASES.md) covered 288. This pass checks the other 245 against the original build 5558 executable and its BEC. Three of those rows depend on script variable assignments. The two copies of hud2_SP_lg_blue still share a name, so the 533 rows represent 532 normalized names. Only a runtime trace can establish which page or standalone file supplied a particular draw.

All addresses, script offsets, field offsets and masks are hexadecimal. Counts, dimensions and PFHD slots are decimal. [AC01 through AC08](RUNTIME_TESTS.md) are pending.

| Remaining bundle | Rows | How the names reach a request |
| --- | ---: | --- |
| Classes_Large 47A1370B | 149 | 98 class portraits, 43 named town portraits, the league owner fallback, the chest and six additional dialogue portraits |
| Battle HUD 1B2C9B41 | 66 | 65 paths supplied to wrapper calls and one additional image from a swing range |
| InterfaceModule F5325729 | 30 | 18 fixed requests and 12 regional dialogue frame images |

Each row has one primary explanation in coverage.csv. A class portrait may also occur in a script, and the loading tip names Usus explicitly. The evidence column retains overlaps. A name match here means a request can identify the atlas entry. Execution, cache state, path checks, wrapper lifetime and final binding remain separate questions.

## From class definitions to a draw

The startup sequence requests Classes_Large at 0006DCE8, InterfaceModule at 0006DD04 and the HUD bundle at 0006DD15. The guarded configuration loader opens gamestartup.pak at 0006DA8A and calls the class parser at 0006DAA8. The packed and standalone classdefs.tok files both contain the same 144,018 bytes.

1. The keyword table at 0037CB78 supplies CREATECLASS (0C), CLASSICON (15) and HEADICON (16). 000615D4 subtracts one from the token index before dispatch at 000615DE. CLASSICON maps to 000626C3, the common continuation. HEADICON maps to 00061CB2.
2. The parser finalizes the prior class at 00061630, links a new node into 003A88B0, stores its name at +08 and seeds 003A894C from that name at 0006177E. HEADICON can replace the seed at 00061CE9. The finalization call at 000626DD covers the last class.
3. 000613B0 skips a null node or a case-insensitive match to NONE. It joins the large portrait prefix with the selected token. The extension helper at 0018A3D0 first removes the existing extension. An override ending in .tga therefore keeps one extension. 000614DF requests the wrapper on the nonempty path and 000614FB stores the result at class +2C.
4. 00062900 searches the same list using +08. Callers at 000E6A0E, 000EFC77 and 0010CDB2 store the class pointer at object +20. Four panel paths load +20 then +2C and call 00117760 at 00108CC8, 0013CF04, 0014EDE2 and 0014F222. This identifies a common field layout. Correlate individual object identities in AC01.

The 128 definitions include 35 explicit HEADICON fields. Boss and Orin specify NONE. The remaining 126 definitions resolve to **98 distinct atlas entries**. UndeadMeleeExpA and UndeadMeleeExpB both select undeadMeleeExp.tga. A change to this image can affect both classes. A per-class override would need to preserve which definition made the request.

The two school panels at 0014ED40 and 0014F180 draw a short background, then head_border from 00418640, the 53 by 58 portrait, and hilite from 00418638. The local origins are (5, 6) and (9, 6). A higher resolution source can retain the original layout size. The relationship between source pixels and the visible panel still needs to be measured.

### The other school portrait path

0014D675 formats an entry-specific portrait for a paged detail panel. 0014D320 saves the entry at panel +10. It requires a nonempty entry +0C for either branch. If +08 is empty, it inserts +0C directly into `$t\classes\large\%s.tga` with sprintf. Otherwise it uses the shopkeeper pattern and entry +10, then tests existence. Both branches join at a wrapper allocation and store at panel +18. The panel consumes this pointer at 0014DC17 or 0014DDA1.

The input handler can switch entries through three calls to 0014D320. The destructor releases the current +18 at 0014D285. The setter has no corresponding release before 0014D6CA, and an empty +0C can bypass the store. AC05 tracks the preceding pointer, teardown order and possible other owners. Static inspection alone cannot establish a leak or stale image.

### Town paths and fallbacks

The world table supplies 44 town and arena pairs. Town +1C selects the town name. Town +20 selects the arena. The paths below use the town name. The [tournament lookup](TEXTURE_ATLASES.md#tournament-selection) uses the arena.

| Format under classes/large | Existence test | Named paths present | Default | Result |
| --- | --- | ---: | --- | --- |
| leagueowner_%s.tga | 0009D12E | 20 | leagueowner_default.tga exists | 0009D183 requests the selected path for +10 |
| shopkeeper_%s.tga | 000B1554 | 23 | shopkeeper_default.tga has no top-level BEC key 1A3546ED | 000B15BD still requests a path for the object at +24, field +20 |

These counts are filename checks across the town table. Some towns may never enter the corresponding UI. The school branch also names shopkeeper_default. The actual miss behavior depends on file lookup and cache contents. **shopkeeper_world is a separate script selection** in the four regional wilderness shop scripts. There is no evidence here for automatically substituting it on a missing default.

There is a second lookup in the dialogue path. 0013AF87, 0013B93C and 00140141 probe full league owner paths. A hit supplies `leagueowner_%s.tga` to the talk box, while a miss supplies `leagueowner_default`. 0015C071 probes the full shopkeeper path and 0015C0FE passes either `shopkeeper_%s` or `shopkeeper_default` without an extension. The setter then builds and checks the path again. A missing shopkeeper default could suppress this portrait at 000C03AF even though the direct callers proceed to wrapper initialization. Compare these routes in AC02.

## Dialogue scripts

The executable registers CreateTalkBox at 0002D197 with callback 00029370 and CreateSubTitleTalkBox at 0002D1D7 with callback 000294D0. Both pop the portrait string first. The callbacks reach 000C0290 at 0002943D and 00029632. This setter returns any existing +3C wrapper to the pool, builds the large portrait path, replaces the extension and asks File_PathExists at 000C03AF. A successful path can load a wrapper into +3C at 000C0414. The faded panel draw uses it at 000C0B04.

The audit counted 1,945 top-level SGOD files and decoded 97,867 instructions in the 273 containing the text talkbox. It uses the length byte in each 12-byte opcode entry at 00380088, the opcode names and the dispatcher at 001C6930. Script directory fields identify RTSN literal bytes, RTSS symbol names, BMYS symbol records and EDOC code. The string chunk length excludes the count word. The audit checks both counts. Script offsets are relative to the EDOC payload.

The 271 scripts with matching calls contain 1,459 CreateTalkBox and 102 CreateSubTitleTalkBox instructions with four arguments. The receiver operand is preserved. Matching a method name and argument producer does not establish which runtime instance receives the call.

| Last instruction before the call | Calls | Evidence |
| --- | ---: | --- |
| PUSHSTRING | 1,332 | 1,323 have matching large portrait paths. Nine produce the four missing names below. |
| PUSHSYMBOL with a single literal assignment | 61 | One assignment pattern for that operand in the script. All other explicit pushes of it feed the same method. Execution order and possible indirect writes remain open. |
| Other PUSHSYMBOL | 108 | Value unresolved |
| CALL, ADD or CALLFUNC | 36, 23, 1 | Function result or computed value unresolved |

Together the literal and single-assignment candidates touch 75 portrait slots. Six add coverage beyond class names, the chest, town formats and the league fallback.

| Image | Slot | Script example | Call offset | Source | Matching sites |
| --- | ---: | --- | --- | --- | ---: |
| citizenImpFB | 34 | pedbeachwalker | 06E1 | Symbol with literal at 00B9 | 1 |
| Guardibliis | 54 | pedofferingplate | 058D | Symbol with literal at 00BD | 12 |
| mutuus_silhouette | 93 | scene53s_x | 0477 | Subtitle literal | 1 |
| Queenibliis | 102 | pedofferingplate | 0E01 | Literal | 13 |
| shopkeeper_world | 140 | pedsteppesshop | 06D6 | Symbol with literal at 00B9 | 4 |
| undeadCaster | 147 | qsthellgate_battleend | 0114 | Literal | 3 |

The unresolved 168 calls are listed individually in scripts.csv. The nine unmatched literal paths end in f_amazon.tga (five), fromash.tga (two), boke.tga (one) and m_secutor.tga (one). They lack both a matching atlas slot and a top-level BEC file at the constructed path. AC03 tests the actual values and path results. This scan covers top-level scripts in the supplied archive and does not prove a script is reachable.

### Dialogue frame selection

000C0D70 loops over exp, imp, nor and ste. It combines the region directory, talkbox_top, talkbox_mid or talkbox_bot, the first region letter and .tga. For example, the Nordagh middle image is `gui/nor/talkbox_midn.tga`. The resulting 12 wrappers occupy arrays at 0041002C, 0041003C and 0041004C. 000C08F0 indexes them with +1D8. A successful class lookup from the portrait input can change that index via class +28 masks 100, 200, 400 and 800, selecting indices 2, 1, 0 and 3 respectively. The border at 0041005C is separate. Teardown at 000C13D0 releases the arrays and border.

## HUD, menu and swing images

A search anchored at the actual $t prefix recovered five paths missed by the earlier printable-string scan. Printable padding had merged into hud_iconskill_weapon_lg, hud2_arrowDown, HUD_swing_critical, inspect_controlIndent and menu_backbottom. These account for nine extra pushes. The original 103 matches all landed on instruction boundaries in the reviewed functions.

Of 112 push sites for 87 names, 70 lead to 0017A440, 24 to 0011D710, 17 to swing string operations and one to the league default formatting call. The 94 wrapper request sites cover 85 names including Usus, which is also a class. The audit follows the successful result to a register-relative or global store. It records a candidate request even when the caller has a gate or a pool allocation can fail.

| Source | What to preserve |
| --- | --- |
| 0011DBA0 and 0011DD80 | Eight buttons and 15 common images. 004184D4 and 004184D8 copy the B and X wrapper pointers. The 23 primary slots have corresponding release sites. There are no direct references to the two copies or initialization guard 00418814 in this teardown. |
| 0005C980 | Cursor at +34 and three backgrounds at +28, +2C and +30 pass 400h into the wrapper initializer. The common cursor uses 2. A normalized filename alone cannot describe both requests. |
| 0008EC90 and 0008F8C0 | The main HUD issues 36 requests, including 34 in this remaining set. The two meterDef sites store separate results at 003D3878 and 003D3850. Track both generations. 003D387C is returned to the pool without a local clearing store to the global. |
| 00083A60 and 00092090 | The HUD also prepares four crowd gems, four skill frames, five skill icons, a highlight and two arrows. Teardown calls the skill and crowd release helpers first. |
| 00065570 and 001685A0 | The first requests nine swing textures. The second requests the handle and gems into another set of slots. They have separate release routines. |

**Segment images have an extra lifetime.** The status meter at 00166A40 adds normal, status1 and normal ranges. 00168370 copies each path into range +18. 00168830 walks matching start and end positions and passes each span and name to 00012650. The segment holds an image at +08. Its constructor calls 00012460, which requests the wrapper at 000124C7 and stores it at image +1C. The range therefore stores a name before an image owns a wrapper. Other swing paths also use this list. The separate HUD_swing_miss request at 00166045 falls outside the 245-row survey.

## Queued image ownership

The three checked producers copy a pointer into command storage. None calls a retain helper or copies the texture record in the reviewed enqueue routine. Each concrete vtable points at its replay routine through slot +04. The replay code can read the wrapper's current +10 record after the original screen has handed the command to the queue.

| Command | Store | Command field | Replay load | Apply wrapper | Record read |
| --- | --- | --- | --- | --- | --- |
| Full image | 001BF774 | +1C | 001BE65D | 001BE664 | 001C271E via 0041E640 |
| UV region | 001BF85A | +2C | 001BE6B0 | 001BE6BB | 001BE6C3 via the command pointer |
| Textured quad | 001BF9EA | +2C | 001BE93D | 001BE944 | 001C2A5E via 0041E640 |

At enabled replay, 001C15A8 resets the inline cache before visiting the list. 00178DF8 compares the supplied wrapper with 0041E640. Equality skips the binding work. On the changed path, a non-null record can reach 001EC1C0. The UV command rereads +10 after the bind and uses logical and allocation dimensions to remap its coordinates. A null wrapper in the command takes the reset path at 001BE66B, 001BE7B0 or 001BE94B. A repeated non-null pointer can matter even when the GPU allocation has a different identity.

The queue calls virtual slot +04 at 001C15C5 and fetches next afterwards, so callbacks can append commands. When replay is disabled the branch at 001C1557 goes directly to the reset. Both exits reset the cursors, head and tail. The [resource release queues](SHARED_TEXTURES.md) have separate storage and processing.

Shop teardown supplies an example to test. It releases 0041890C at 0015A6C6. 0017A710 can clear the matching secondary pointer 0041E648, release the record and zero wrapper +10. The caller publishes the wrapper on free list 0041E768 at 0015A6E6 and clears the global at 0015A6F1. A subsequent allocation can reuse the same address. This establishes a reuse mechanism. **Whether a pending draw spans that interval remains open.** AC08 pairs the enqueue and replay generations and records discarded commands separately. It also checks for callbacks that change the list during dispatch.

## Reproducing the evidence

Run [the caller audit](../tools/audit_atlas_callers.py) from the renderer checkout. It pins the original XBE digest, checks 130 direct calls and 119 other instructions, reconstructs the initial 288-row partition from the BEC and checks each new route against the standalone record key and atlas slot. It uses the same dependencies as the atlas audit. It writes six CSVs under `build/graphics-audit/atlas_callers/` and exports no images or dialogue text.

```powershell
python -B tools/audit_atlas_callers.py ../Protius/default.xbe --bec ../Protius/gladius.bec
```

| Report | Use |
| --- | --- |
| coverage.csv | Join 245 rows to aliases.csv by PTX and slot. Primary source values are class names, roles, instruction addresses, frame slots or script key and code offset pairs. |
| literals.csv | Review 112 checked push sites with caller, first call, flags and the wrapper result store where applicable. |
| classes.csv | Compare 128 definitions with their optional CLASSICON and HEADICON fields. Two skipped entries have empty paths. |
| towns.csv | Check both roles for 44 towns plus two defaults. An absent path has no slot. |
| scripts.csv | Inspect 1,561 candidate call sites by script key and EDOC offset. The preceding opcode is an argument producer. Empty paths are unresolved. |
| queue.csv | Compare wrapper offsets, vtables, replay loads, apply calls and record reads for the three command types. |

The next static pass should follow the 168 unresolved dialogue arguments and inspect the paths that can retire school portraits between entry changes. The runtime plan should keep image requests, command dispatch and actual GPU bindings distinct.

## Ghidra function index

The 39 names below were checked against the decompiler in default.xbe. The pass added a bookmark for each function and 19 additional instruction bookmarks. The previously marked UV replay entry at 001BE6A0 remains an address bookmark.

| Address | Function | Verified behavior |
| --- | --- | --- |
| 00012460 | `UI_InitImageFromPath` | Store XY at +08 and +0C, take a wrapper from 0041E768 and initialize it at 000124C7. Save the wrapper at +1C and color at +10. |
| 00012560 | `UI_InitImageSegment` | Store the segment span at +0C. Allocate a 20h-byte image and initialize it from the supplied path at 000125AD. Store the image at +08. |
| 00012650 | `UI_AppendImageSegment` | Allocate a 10h-byte list node, construct it at 0001268F and append via +18 and +1C. Swing meter calls here at 00168893. |
| 00029370 | `Script_CreateTalkBox` | Registered at 0002D197. Pop the portrait string first, then another string and two coordinates. Set the portrait at 0002943D and return the talk box to the script. |
| 000294D0 | `Script_CreateSubTitleTalkBox` | Registered at 0002D1D7. Use the first string popped for the portrait at 00029632. Clamp the position and set mask 600h in +6E. |
| 0005C980 | `Menu_InitCursorAndBackgrounds` | Create the cursor at +34 and the three menu background wrappers at +28, +2C and +30. Pass 400h to 0017A440 for all four. |
| 000612B0 | `ClassDef_AppendToList` | Link the new node at the tail using +00 next and +04 previous. The parser passes the list at 003A88B0 via 00061687. |
| 000613B0 | `ClassDef_LoadHeadPortrait` | Skip null class or NONE at 003A894C. Join the large portrait prefix and replace the extension with .tga. Store the wrapper at class +2C via 000614FB. |
| 00061540 | `ClassDef_LoadTokenFile` | Read class definitions using 0037CB78. Seed 003A894C from the class name, allow HEADICON to replace it at 00061CE9 and finalize at 00061630 and 000626DD. |
| 00062900 | `ClassDef_FindByName` | Walk 003A88B0 via +00 comparing each class name at +08 case insensitively. Return the matching node or zero. Used by talk box region selection at 000C043A. |
| 00065570 | `SwingMeter_LoadHudTextures` | Request nine paths including the cursor, handle, gems and weak, normal and critical images. Separate from the segment list at 00168370. |
| 000658B0 | `SwingMeter_ReleaseHudTextures` | Release and clear populated wrapper slots from 003A8C3C through 003A8C74. Includes slots beyond the nine requests at 00065570. |
| 0006DA60 | `Game_LoadStartupConfigAndInterface` | Guard on 003ABF50. Open gamestartup.pak, parse classdefs at 0006DAA8, initialize common interface images at 0006DB39 and close the pack at 0006DB55. |
| 00083A60 | `BattleHUD_InitCrowdGems` | Initialize crowd display state and request four gem wrappers at 003D2C1C through 003D2C28. Called at 0008ECA6. |
| 00083CD0 | `BattleHUD_ReleaseCrowdGems` | Walk the four slots from 003D2C1C to 003D2C2C exclusive. Release each populated wrapper, return it to the pool and clear its slot. |
| 0008EC90 | `BattleHUD_LoadInterfaceTextures` | Set up crowd and skill images, then issue 36 wrapper requests. Both 0008EFF8 and 0008F1F0 request hud2_meterDef.tga for different slots. |
| 0008F8C0 | `BattleHUD_ReleaseInterfaceTextures` | Call skill and crowd teardown at 0008F8C7 and 0008F8CF. Return HUD wrappers to the pool. Several globals including 003D387C have no local clearing store. |
| 00092090 | `BattleHUD_LoadSkillTextures` | Request four frames, five skill icons, a highlight and two arrows. The last request at 00092493 supplies 003D3B00. |
| 000924D0 | `BattleHUD_ReleaseSkillTextures` | Release and clear the four frame slots, the icon range at 003D3AD4, the highlight and the two arrow wrappers. |
| 0009D000 | `UI_InitTownArenaAndOwnerImages` | Use current town +20 for the arena and +1C for leagueowner. Test the formatted paths and substitute defaults on misses. Store wrappers at +0C and +10. |
| 000C0290 | `TalkBox_SetPortrait` | Release any wrapper at +3C, build the large portrait path and check existence at 000C03AF. Store a successful request at +3C. Class flags can change +1D8. |
| 000C08F0 | `TalkBox_DrawPanelAndPortrait` | Use +1D8 to index top, middle and bottom arrays. Draw the border at 000C0ADD and an available +3C portrait at 000C0B04 using the faded panel helper. |
| 000C0D70 | `TalkBox_LoadFrameTextures` | Load head_border and build top, middle and bottom paths for exp, imp, nor and ste with the first letter as suffix. Store arrays at 0041002C, 0041003C and 0041004C. |
| 000C13D0 | `TalkBox_ReleaseFrameTextures` | Clear the three arrays of four regional frame wrappers, then release the border at 0041005C. Called from 0011E2DC. |
| 0011DBA0 | `UI_LoadCommonImagesOnce` | Guard with 00418814. Initialize talk box frames and request 23 wrappers. Copy the B and X wrapper pointers into 004184D4 and 004184D8. |
| 0011DD80 | `UI_ReleaseCommonImages` | Release the 23 primary slots created at 0011DBA0 and call talk box teardown. No corresponding clears of the B and X aliases or 00418814 here. |
| 0014D250 | `School_DestroyPagedDetailPanel` | Release the current +18 portrait at 0014D285 and clear it. Destroy the 32 page strings beginning at +20 and the title string at +14. |
| 0014D320 | `School_SetPagedDetailEntry` | Store entry at +10 and split description into pages. With a nonempty entry +0C choose that portrait or the shopkeeper branch through +08 and +10. Write panel +18 at 0014D6CA. |
| 0014D730 | `School_HandlePagedDetailInput` | Update page +A0 within the count at +A4. When +1C permits, follow the linked entries or wrap via school +38 and +3C and call 0014D320. |
| 0014D870 | `School_DrawPagedDetailPanel` | Draw the school panel, text and controls. Two branches take the panel +18 portrait to 00117760 at 0014DC17 or 0014DDA1. |
| 0014ED40 | `School_DrawGladiatorJobPointsPanel` | Draw the class portrait through panel +10, gladiator +20 and class +2C at 0014EDE2 between border and highlight. Display job points from gladiator +92. |
| 0014F180 | `School_DrawGladiatorSummaryPanel` | Draw the class portrait between border and highlight at 0014F222. Follow panel +10 and gladiator +20 to class +2C. Class flags at +28 affect text styling. |
| 00166A40 | `SwingMeter_BuildStatusSegments` | Build three ranges with normal, status1 and normal paths at 00166B0E, 00166B35 and 00166B57. Materialize via 00168830. |
| 00168370 | `SwingMeter_AddSegmentRange` | Allocate a 1Ch-byte node. Store range at +08 and +0C and copy the image path at +18. Link into the range list for 00168830. |
| 001685A0 | `SwingMeter_LoadHandleAndGems` | Request handle, gem_off and gem_on at 00418B74, 00418B78 and 00418B7C. Separate slots from the battle HUD set. |
| 001686E0 | `SwingMeter_ReleaseHandleAndGems` | Release and clear the three wrappers at 00418B74 through 00418B7C, returning them to 0041E768. |
| 00168830 | `SwingMeter_BuildImageSegments` | Walk ranges matching the next start, beginning at zero. Append each span and its +18 image path through 00012650 at 00168893. |
| 00189C40 | `BString_WithoutLastExtension` | Search backwards for the final dot and take the preceding substring. Called by 0018A3D0 and by the talk box portrait lookup. |
| 0018A3D0 | `BString_WithReplacedExtension` | Skip the optional leading dot of the argument, take the substring before the last dot, then join a dot and the extension. Handles HEADICON with or without .tga. |
