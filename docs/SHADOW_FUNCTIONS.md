# Shadow, reflection and pixel program function index

The 58 working names and corresponding decompiler comments below were read back from default.xbe. Addresses, offsets, masks and methods use hexadecimal. See the [shadow and reflection audit](SHADOWS.md) for evidence and limitations.

## Actor and scene submission

| Entry | Working name | Evidence |
|---|---|---|
| 0004F980 | Renderer_AttachActorShadow | Check set +3C and wrapper +28. Allocate a shadow instance at +24 and bind the embedded controller at +8C. The bind result is not tested here. |
| 00050B60 | Renderer_PrepareActorSelectionsAndShadow | Initialize actor model selections and look up shadowset using +38. Missing value selects Basic. Keep set at +3C and request the shadow texture into +28 on a hit. |
| 000514D0 | Renderer_DrawActorShadow | Choose a joint or actor position and sample ground via +1F0 with cached fallback +60. Skip above gap 2. Pass ground plus 0.0625, size and alpha scales to 001E3A00. |
| 001961A0 | Renderer_DrawSceneObjectShadow | Use controller +2C and instance +40. A successful height query at 00196245 enables a batch with scale 1 and alpha multiplier 256. |
| 0019AB50 | Renderer_DrawSceneObjectsAndShadows | Activate the camera, walk objects via virtual slot +30, then draw shadows for objects returning type 7 from slot +4. |
| 0019B2E0 | Renderer_InitSceneShadowTextureAndCommand | Lazily request the scene shadow texture into 0049C404 and register the scene console command. |
| 0019D600 | Renderer_AttachSceneObjectShadow | Resolve PAX shadowset or Basic. Bind controller +2C and shared texture 0049C404 to instance +40. Unlink and free the instance on bind failure. |
| 001E1ED0 | Renderer_ParsePropDefinitions | Read PROP and MODELS with the table at 00380BE8. LIGHTING OFF sets mask 1 and SHADOW OFF sets mask 2 at current record +C. |

## Inline vertices, state and textures

| Entry | Working name | Evidence |
|---|---|---|
| 00065FA0 | Renderer_EmitInlinePositionUvColor | Write XYZ, two UV floats and packed color at active layout offsets. Mode 8 uses the four-entry offset table at 004BF0F0. |
| 0006FF00 | Renderer_RestoreDepthWritesAndBlendPreset | Enable depth writes and select blend preset zero. Used after the actor shadow batch at 0005163E. |
| 000700B0 | Renderer_EmitInlineXYUv | Write XY and two UV floats at the inline cursor. Five groups of four calls include UI_DrawUvRectNow, image-region replay and the gated quads at 001CD5F0 and 001CD960. |
| 00178DF0 | Renderer_ApplyInlineTextureWrapper | On a wrapper change, submit record +10, adjust blend and alpha state by record +1C flag 40, then set filters and U/V addressing. |
| 001BD220 | Renderer_DisableAlphaBlend | Clear blend enable cache 004E2428 and conditionally emit method 0304 with value zero. |
| 001BD3F0 | Renderer_SetInlineLinearFilters | Set active stage filter words 002C51DC and 002C51E0 to 2 with stride 80. Mark the stage dirty on an update. |
| 001BD470 | Renderer_ResetInlineTextureWrapper | Save 0041E640 at 0041E648. If a wrapper was active, restore the fallback texture as needed, disable blending and clear the active wrapper. |
| 001BD590 | Renderer_SetInlineUvAddressing | Convert two flags to address modes 1 or 3 for the active stage. Update the cache and mark the stage dirty when necessary. |
| 001BD630 | Renderer_SetAlphaTestEnabled | Cache the low byte at 004E242C and conditionally submit method 0300. The shadow batch requests 1. |
| 001BD730 | Renderer_EnableDepthWrites | Set depth write mask cache 004E243C to 1 and conditionally submit method 035C. |
| 001BD970 | Renderer_SetAlphaFuncAndReference | Cache the compare function at 004E2424 and reference at 004E2430. Emit methods 033C and 0340 as needed. |
| 001EC1C0 | Renderer_BindInlineTextureRecord | Check readiness and +8C against 40. Switch the active stage to fallback 004E27D4 or to record +74 subject to the current header cache. |

## Sets and instances

| Entry | Working name | Evidence |
|---|---|---|
| 001E2720 | Shadow_GetSmallPool | Lazily create the Shadow_SmallSize allocator at 004CED0C with argument 2000 hex. |
| 001E2B70 | Shadow_AllocateInstance | Allocate from the shadow pool. Actor and scene callers both request 18 hex bytes. |
| 001E2B90 | Shadow_FreeInstanceStorage | Return a non-null allocation to the shadow pool. See 001E3320 for list removal and pair cleanup. |
| 001E2CC0 | Shadow_InsertJointName | Search the 255 slots at 004CED10 and use a free slot for the copied name and reference count. FF is the invalid index. |
| 001E2DE0 | Shadow_InternJointName | Compare names case-insensitively, increment a hit at +4 or insert a name. The controller lookup later compares the stored spelling exactly. |
| 001E2EB0 | Shadow_AppendBonePair | Grow the set pair array, copy prior records and append two interned joint indices and two bytes. No direct caller identified. |
| 001E2F50 | Shadow_BindControllerPairs | Copy four-byte records to instance +10 and resolve both names on controller +8. Duplicate the surviving joint for a single miss or use joint zero twice for two misses. Reject empty sets. |
| 001E31B0 | Shadow_ReleaseJointName | Decrement the indexed name reference count. At zero free its string and node and clear the slot at 004CED10. |
| 001E3260 | Shadow_FreeSetContents | Free set name +8, release both joint references per pair and free array +C. |
| 001E32E0 | Shadow_InitInstance | Clear controller, wrapper, pair array and count at +8 through +14. Prepend the instance to the list at 004CF118. |
| 001E3320 | Shadow_UnlinkInstance | Free the resolved pair array and unlink this instance from 004CF118 and 004CF11C. The caller owns the node allocation. |
| 001E3380 | Shadow_EmitBonePairQuad | Transform both joints by controller +40, use XY on the shared Z plane and emit four textured vertices. Equal XY uses a diamond. Alpha is the high byte of the scaled product shifted by 16. |
| 001E3A00 | Shadow_DrawInstance | Set plane 004CED04, size scale 004CED08 and alpha multiplier 004CED00. Bind the wrapper and request inline mode 8 with count times four vertices and layout 0C. |
| 001E3B30 | Shadow_FindSetInList | Walk next pointers and compare set name +8 case-insensitively. Return the first match or null. |
| 001E3BB0 | Shadow_FindSet | Pass the stack name to the lookup on 004CF120. Actor and scene paths use Basic when the attribute is absent. |
| 001E3BC0 | Shadow_UnlinkSet | Free set contents, unlink from the global list and optionally free the node. Called on a parser error at 001E3DFB. |
| 001E3C20 | Shadow_DestroySetList | Walk set nodes, release names and pair arrays and return nodes to the shadow pool. |
| 001E3C90 | Shadow_ParseSet | Token 0C appends a set with a 16-bit count at +10. Token 0D fills four bytes per pair at +C with interned endpoints and clamped alpha and size. |
| 001E3F90 | Shadow_UnloadSets | Destroy the list at 004CF120 on the shutdown path at 0006E51A. |
| 001E3FA0 | Shadow_LoadSets | Open the configuration using SHADOWSET and BONE table 00380C7C and call 001E3C90 repeatedly. Startup passes shadowsets.tok. |

## Configuration

| Entry | Working name | Evidence |
|---|---|---|
| 001E5350 | PaxConfig_FindRecordInList | Walk from the head and return the first case-insensitive match against record name +10. Later parsed records are at the front. |
| 001E5390 | PaxConfig_SetAttribute | Look up a key on record +8, prepend a node if absent and assign its value at node +C via the configuration string pool. |
| 001E5430 | PaxConfig_FindModelRecord | Normalize separators, extract the model stem, lowercase it and query the list at 004CF144. |
| 001E55C0 | PaxConfig_GetAttributeValue | Look up the model record and attribute. Return the value at attribute +C or null. The actor uses this for shadowset. |
| 001E5870 | PaxConfig_ParseRecords | Token 0C prepends a model record at 004CF144. Token 0D assigns a key and value to the current record. Duplicate model records remain separate. |
| 001E59C0 | PaxConfig_LoadFile | Use token table 00380CD0 to load model and attribute records. Startup at 0006DD29 passes pax.cfg. |

## Pixel programs and packet templates

| Entry | Working name | Evidence |
|---|---|---|
| 0020EF90 | Renderer_BuildPixelPacketTemplate | Build a 63-word packet template and return its start. 0020F10C stores that pointer at record +04. 0020F144 loads it for the cache comparison at 0020F147. |
| 0020F070 | Renderer_AssemblePixelRecord | Assemble source at 0050B350 and copy the result to manager storage. Write the definition pointer at record +0 and the packet template pointer at +4, stride 0C. |
| 0020F1B0 | Renderer_BuildPixel4BasePlusSecondary | Index 4 multiplies vertex color by texture zero and adds secondary color at final combine. Output alpha one. |
| 0020F200 | Renderer_BuildPixel6DotProducts | Index 6 uses three texture stages and two signed dot products against stage two, then adds a tinted secondary term. |
| 0020F2A0 | Renderer_BuildPixel5ThreeTextures | Index 5 combines vertex color times stage zero with stage one scaled by base alpha, then adds stage two and applies fog. |
| 0020F370 | Renderer_BuildPixel2FoggedTexture | Index 2 samples stage zero and fogs RGB while retaining texture alpha. |
| 0020F3C0 | Renderer_BuildPixel3Modulate | Index 3 multiplies stage zero by vertex color, fogs RGB and retains product alpha. Selected by inline layout 0C for joint shadows. |
| 0020F410 | Renderer_BuildPixel7TwoTextureModulate | Index 7 multiplies vertex color, stage zero and stage one. Apply fog and output alpha one. |
| 0020F480 | Renderer_BuildPixel8MaskedReflection | Index 8 adds stage one weighted by one minus base alpha to the vertex-modulated base color. Apply fog and output alpha one. |
| 0020F4F0 | Renderer_BuildPixel9WeightedBlend | Index 9 weights the modulated base by base alpha and stage one by inverse base alpha times constant zero alpha. Fog RGB and keep result alpha. |
| 0020F590 | Renderer_BuildPixel10DependentLookup | Decimal index 10 uses a dependent 3x2 lookup from stage zero through stages one and two. Add secondary color and output alpha one. |
| 0020F600 | Renderer_InitPixelPrograms | Allocate 2800 hex bytes for program data and 84 hex bytes for eleven records. Assemble indices zero and one here, then dispatch builders for indices 2 through 10. |
