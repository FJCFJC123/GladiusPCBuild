# Lighting and fog function index

These working labels and decompiler comments were verified in default.xbe. See [lighting and fog](LIGHTING.md) for the call paths, archive checks and remaining uncertainties. Addresses and field offsets are hexadecimal. The index counts the 001ECFB0 forwarding thunk separately from its target.

## Scene records, volumes and color math

| Entry | Working name | Evidence |
|---|---|---|
| 0011D780 | Renderer_ApplySharedLightList | Initialize shared ambient and three directional records, update parameters and pass list 00418808 through 001ECFB0. |
| 00172DA7 | Math_TransformDirection3 | Multiply XYZ by the upper 3x3, omitting translation. Writes three components only. Used for light directions. |
| 00173417 | Math_TransformVector4 | Multiply a four-component row vector by a 4x4 matrix, including translation scaled by W. Used for light positions. |
| 00173625 | Math_TransposeMatrix4x4 | Rearrange four input rows as columns. Called by dirty transform commit before constant uploads. |
| 00173670 | Math_InvertMatrix4x4 | Compute determinant, optionally store it through argument two, and use reciprocal and cofactors for inverse. At 001EF424 builds inverse world for light transforms. |
| 001739FD | Math_BuildScaleMatrix4x4 | Construct diagonal X,Y,Z,1 with all other entries zero. Used after inverse and environment matrix preparation at 001EF4BF. |
| 00193950 | Renderer_SetLightRgb | Unpack RGB from the low 24 bits and normalize by 255 into light +28 through +30. |
| 00195620 | Math_BlendPackedColorBytes | Scale weight by 256. For each byte shift both weighted products right by eight separately before adding. Used at 00199EF9. |
| 001957D0 | Scene_PointInsideLightVolume | Check all planes at +24 and weights at +28 for count +20. Reject when (dot(normal,point) - plane.w) times weight is negative. Boundaries pass. |
| 00196590 | Scene_CopyLightRecord | Copy 17 words including list links. Scene_InitLights links the copies after construction. |
| 00196600 | Scene_ParseLights | Parse AMBIENT, up to three PARALLEL angle pairs and RGB triples, and per-light VOLUMETRIC switches. Angles are turns. Zero aggregate color enters fallback. |
| 00196F80 | Scene_FindLightVolume | Return the first containing volume in +14 array of +18 records, stride 2C. Return null when none match. |
| 001978B0 | Scene_GetLightingSamplePoint | Use nonzero joint index at [controller +24]+6 and current pose +3C transformed by world +40. Otherwise return world translation and false. Caller 0019D01A adds 0.5 to Z on fallback. |
| 00199E40 | Scene_UpdateLightVolumeBlend | Compare the scene volume hit with state +14 without updating +14 here. Interpolate color at +0C and influence at +10 separately and write packed color at +08. The +14 writer remains open. |
| 00199F10 | Scene_ApplyVolumeTintToLights | Map four switches at lights +124 to bit 0 at record +38. Pass packed result +8 and influence +10 to 001EDCE0. |
| 0019A160 | Scene_InitFog | Install table 00355A20 and clear ready flag +24. Constructed at 0019FA27. |
| 0019A2B0 | Scene_ParseFog | Read token 13 as two integers scaled by 0037FAFC into +1C and +20. Pack BACKCOL into +18 and COLOR into +14. Set +24 on completion. |
| 0019A410 | Scene_ApplyFog | When +24 is set, enable fog, apply +1C and +20 range, unpack +14 to RGBA and submit color. Virtual slot +30 at 00355A50. |
| 0019A4B0 | Scene_InitLights | Install table 00355A60. Link one ambient and three directional records at +14, +58, +9C and +E0 via head +14C. Initialize four volume flags at +124. |
| 0019A890 | Scene_ApplyLights | Check +15C. When enabled, optional +154 angle offset updates directional vectors. Pass list at +14C through 001ECFB0 and enable lighting. |
| 0019B5B0 | Scene_InitLightingVolumes | Install 00355860 and clear array +14, count +18, data +1C and flag +20. Table slot +14 points at LGM reader 0019B6B0. |
| 0019CF40 | Scene_DrawAnimatedObjectWithLighting | Update object transform, sample light volume, apply tint and dispatch controller at 0019D04D. Also traverses attachments. |
| 0019F4B0 | Scene_LoadSceneFile | Dispatch scene tokens including LIGHTS at 0019F996, FOG at 0019FA03 and LIGHTINGVOLUMES at 0019FD30. SCALE updates 0037FAFC. Also handles other scene resources. |

## Light preparation and fog state

| Entry | Working name | Evidence |
|---|---|---|
| 001BCB20 | Renderer_SubmitFogColor | Convert float RGBA channels to packed ARGB and call the D3D fog color setter at 001BCB74. |
| 001BD160 | Renderer_RefreshActiveCameraView | Copy active camera +B0 into 004E1AF0, refresh view times projection at 004E1BB0 and set dirty mask 6. |
| 001BD800 | Renderer_DisableDepthTestAndWrites | Set cached ZEnable and depth write mask to zero, issuing calls as required. |
| 001BD9D0 | Renderer_EnableFog | Enable fog through cache 004E24AC and render state 92 decimal. Set dirty mask 2000 when needed. |
| 001BDA10 | Renderer_DisableFog | Disable fog through cache 004E24AC and render state 92 decimal. Set dirty mask 2000 when needed. |
| 001BDA90 | Renderer_SetFogRange | Use 1 and 300 when end is no greater than start. Update cached start and end and mark dirty mask 2000. |
| 001BDB20 | Renderer_SetUnlitBlendState | Disable fog, clear stage and lighting globals, disable depth testing, writes and culling, enable blending and set inline color white. |
| 001E6DA0 | Renderer_SetIndexedLightColor | Set normalized RGBA at 004E1AE0 from ARGB, defaulting to white for FFFFFFFF. Used by indexed batches. |
| 001ECFB0 | Renderer_BuildSceneLightListThunk | Jump to 001ED7C0. Shared and scene list calls at 0011DB82 and 0019A985. |
| 001ED200 | Renderer_SelectIndexedLight | Publish one mask-1 record at 004E19C0 with RGBA from 004E1AE0. Repack at 0021AB10 for immediate indexed and type 2 replay. |
| 001ED260 | Renderer_SelectObjectLights | Lighting off publishes zero. Otherwise refresh first color and optionally append up to two in-range local records with mask 2A. Publish count and repack. |
| 001ED530 | Renderer_InitLightRecord | Set position +8, direction +18, RGB +28, flags +38 to 2, type +3C and value +40. Direction W is zero for type 1. |
| 001ED610 | Renderer_InitLightStorage | Allocate a 24-hex byte node at 004E1134. Initialize mask 1 and white vector in the separate indexed light at 004E19C0. |
| 001ED7C0 | Renderer_BuildSceneLightList | Refresh camera view, process at most eight enabled records, emit masks 01 and 12 into 110-hex stride array 004E1140. Publish count and cursor. Type 2 producer unresolved. |
| 001EDCE0 | Renderer_SetTintedLightList | Publish packed tint 00380D08 and factor 004E113C then rebuild the light list. |
| 001EE100 | Renderer_PackWorldViewForEnvironmentAndFog | Repack the supplied matrix. Halve X and Y columns with W = 0.5 and retain full Z. The caller at 001EF43F supplies world times view in place. Shader source uses c76 and c77 for selector E and c78 for fog. |
| 00225710 | Renderer_SetFogEnabled | Select cached fog on or off from input byte. Called during display setup at 00209D5C. |
| 00225780 | Renderer_SetFogParameters | Inputs 0 through 3 select table mode 3. Pack fog color and cache start, end and density. Distinct from scene range validation. |

## Vertex program generation and light uploads

| Entry | Working name | Evidence |
|---|---|---|
| 0020AA00 | Renderer_RegisterLightVariants | Append masks 1, 901, 48901 and 2448901 to normal variants. Append 13 to alternate variants. All values hexadecimal. |
| 0020B300 | Renderer_LimitLightMaskByVectors | Keep complete seven-bit light groups while cumulative field count fits the constant limit. Stop on zero group or insufficient space. |
| 0020B3F0 | Renderer_LimitLightMaskByProgramSize | Trim light groups by accumulating instruction costs from three fragment tables against remaining program space. |
| 0020B520 | Renderer_CountLightMaskBits | Count set bits of a 64-bit field mask to charge the vector budget during light splicing. |
| 0020B550 | Renderer_GetLightFieldOffsets | Map enabled fields 0 through 6 to consecutive packed vector offsets in field order. |
| 0020B5C0 | Renderer_AddLightVariant | Append 64-bit key to +28 while count +24 is below 16. |
| 0020B5E0 | Renderer_AddAlternateLightVariant | Append 64-bit key to +B0 while count +A8 is below four. |
| 0020BCA0 | Renderer_EmitPointLightSource | Generate normalized light position minus vertex position and optional distance attenuation for mask 20. |
| 0020BD60 | Renderer_EmitSpotLightSource | Generate light direction and optional distance and cone attenuation for masks 20 and 40. |
| 0020BEB0 | Renderer_EmitSpecularPowerSource | Generate half-vector and material power operations, gating specular output by the sign of N dot L. |
| 0020C900 | Renderer_EmitDiffuseGeometrySource | Use position and direction fields to select point, spot or directional geometry. Generate clamped normal dot light for diffuse. |
| 0020C9F0 | Renderer_EmitAmbientDiffuseSource | Generate ambient and diffuse color terms according to mask bits 1 and 2 and material and output flags. |
| 0020CD10 | Renderer_EmitVertexColorCombine | Generate stream color combine for lighting. Selector 3 multiplies, 4 adds, 5 adds remapped signed color. |
| 0020CE00 | Renderer_EmitSpecularGeometrySource | Require specular mask 4 and position or direction. Point geometry is reused when either of the low two bits is set. The spot path always emits geometry before computing specular power. |
| 0020CF00 | Renderer_EmitSpecularColorSource | Gate on mask bit 4 and generate specular accumulation with optional attenuation. |
| 0020D600 | Renderer_EmitLightVariantSource | Read packed variant key, limit by constants and optionally program size, then append vertex lighting source group by group. |
| 0020D8C0 | Renderer_EmitAlternateLightSource | Use table +B0 and low seven mask bits for color selector 6 in either output. |
| 0020DA50 | Renderer_FindLightVariant | Match both words 004E2878 and 004E287C against the +28 table. Return index or -1. |
| 0020DAB0 | Renderer_BuildLightFragments | Generate and assemble light address, geometry and color fragment tables at +D0, +100 and +700. Geometry and color tables each have 128 slots. |
| 0020E650 | Renderer_InitVertexProgramCache | Set up vertex program storage, initialize both variant tables with a zero entry, build lighting fragments and seed the free list. |
| 0021AB10 | Renderer_PackLightConstants | Concatenate seven-bit masks into +D88 and +D8C. Pack vectors at +324, reserving position and direction for later transform. Mark dirty, store exact variant lookup in +D90. |
| 0021AC50 | Renderer_FinalizeLightConstants | Transform position and direction through +40. Store next logical constant index in W of the first vector of each light, counting packed vectors at +D78. |
| 0021AD70 | Renderer_PackFirstLightGeometry | Alternate path for shader +11E. Pack first light fields 3, 4 and 6 if present at context +724. Count vectors in +D7C. |

## World map

| Entry | Working name | Evidence |
|---|---|---|
| 00042460 | WorldMap_GetCloudBucket | Resolve cloud index from time modulo 43200 seconds and state +6D. Return zero when disabled. |
| 00042AC0 | WorldMap_GetTimeBucket | Resolve time modulo 43200 seconds to four possible indices. WorldMap_ReadLightColors folds index three into zero. |
| 00043C80 | WorldMap_ParseCloudBucket | Map clear, light and medium to indices zero through two. Remaining input selects three. |
| 00043E70 | WorldMap_ParseTimeBucket | Convert time string to bucket index. Morning selects zero, night two. WorldMap_LoadTimeSettings aliases duskdawn first. |
| 000F1A70 | WorldMap_ReadLightColors | Read four packed colors at +F4 plus 20 hex times (cloud + four times time bucket). Remap time index three to zero. |
| 000F5120 | WorldMap_LoadTimeSettings | Read time and cloud lighting settings through token table 0037E278. Map duskdawn to morning. Store scene color, fog range, fog color and four light colors per 20-hex byte row. |
| 000F57A0 | WorldMap_PrepareLightingTransition | Resolve two time samples to scene color, fog and light records. Prepare start, target and duration fields. Nonpositive interval selects target directly. |
