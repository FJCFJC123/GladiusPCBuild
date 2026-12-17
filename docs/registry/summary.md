| Subsystem | Preserve | Bridge | Replace | Retire | Investigate | Total |
|---|---:|---:|---:|---:|---:|---:|
| Graphics library | 0 | 0 | 0 | 338 | 0 | 338 |
| UI and game flow | 174 | 0 | 0 | 0 | 0 | 174 |
| Draw and state submission | 0 | 0 | 75 | 0 | 0 | 75 |
| Asset and resource lifetime | 0 | 65 | 0 | 0 | 0 | 65 |
| Movie decode | 58 | 0 | 0 | 0 | 0 | 58 |
| Effects rendering | 0 | 0 | 40 | 0 | 0 | 40 |
| Effects simulation | 40 | 0 | 0 | 0 | 0 | 40 |
| Shader construction | 0 | 0 | 0 | 39 | 0 | 39 |
| Platform and utilities | 35 | 0 | 0 | 0 | 0 | 35 |
| Asset loading | 0 | 33 | 0 | 0 | 0 | 33 |
| Effects data | 0 | 30 | 0 | 0 | 0 | 30 |
| UI emission | 0 | 0 | 28 | 0 | 0 | 28 |
| Undefined code | 0 | 0 | 0 | 0 | 25 | 25 |
| Scene management | 0 | 22 | 0 | 0 | 0 | 22 |
| Shadow data | 0 | 18 | 0 | 0 | 0 | 18 |
| Animation | 17 | 0 | 0 | 0 | 0 | 17 |
| Lighting | 0 | 16 | 0 | 0 | 1 | 17 |
| Movie control | 16 | 0 | 0 | 0 | 0 | 16 |
| Attachments and equipment | 13 | 0 | 0 | 0 | 0 | 13 |
| Tints | 0 | 13 | 0 | 0 | 0 | 13 |
| Visibility and selection | 11 | 0 | 0 | 0 | 0 | 11 |
| Actor appearance | 10 | 0 | 0 | 0 | 0 | 10 |
| Device and display | 0 | 0 | 9 | 0 | 0 | 9 |
| GPU resource management | 0 | 0 | 9 | 0 | 0 | 9 |
| Shadows | 0 | 0 | 8 | 0 | 0 | 8 |
| Movie present | 0 | 0 | 8 | 0 | 0 | 8 |
| Material keys | 0 | 6 | 0 | 0 | 0 | 6 |
| Culling | 0 | 0 | 5 | 0 | 0 | 5 |
| Skinning | 0 | 0 | 4 | 0 | 0 | 4 |
| Camera | 0 | 4 | 0 | 0 | 0 | 4 |
| Scene submission | 0 | 0 | 2 | 0 | 0 | 2 |
| C runtime | 1 | 0 | 0 | 0 | 0 | 1 |
| **Total** | **375** | **207** | **188** | **377** | **26** | **1173** |

Convention: {'thiscall': 412, 'stdcall': 297, 'cdecl': 261, 'void (no arguments; cdecl/stdcall indistinguishable)': 184, 'fastcall': 16, 'thiscall? (ecx + caller-cleaned stack)': 3}

Convention confidence: {'HIGH': 546, 'MEDIUM': 618, 'LOW': 9}

Audit verdicts: {'CONFIRMED': 887, 'UNAUDITED': 270, 'PARTIAL': 15, 'INACCURATE': 1}

No direct caller, tail jump or pointer reference found: 22

Overall confidence: {'HIGH': 878, 'LOW': 280, 'MEDIUM': 15}

## Plan roles

| Plan name | Plan action | Registry functions (classification) |
|---|---|---|
| Renderer_Initialize | Replace | 001EE1A0 Renderer_CreateD3DInterface (Replace); 001EE400 Renderer_CreateDisplayDevice (Replace); 00209CC0 Renderer_InitializeDisplay (Replace); 0020AC50 Renderer_InitializeProgramSlotsAndState (Replace); 001CE970 System_InitDisplayAndAssets (Replace) |
| Renderer_BeginFrame | Replace | 002095D0 Renderer_ClearViewportBuffers (Replace); 001BC530 Renderer_ClearFrame (Replace); 001E8560 Renderer_ResetDepthQueue (Replace) |
| Renderer_RenderScene | Replace | 001A5990 Renderer_DispatchVisibleObject (Replace); 001E8610 Renderer_DrawDepthBuckets (Replace); 0019AB50 Renderer_DrawSceneObjectsAndShadows (Replace); 0019CF40 Scene_DrawAnimatedObjectWithLighting (Replace) |
| Renderer_EndFrame | Replace | 00209E20 Renderer_SwapAndNotifyFrame (Replace); 001BD030 Renderer_PresentAndResetBindings (Replace); 0020A350 Renderer_DrawPreSwapQuad (Replace); 002AC870 D3D_SwapSetState (Retire) |
| Renderer_SetCamera | Bridge | 001BC990 Renderer_SetViewMatrix (Bridge); 001BCA10 Renderer_SetProjectionMatrix (Bridge); 001BD160 Renderer_RefreshActiveCameraView (Bridge); 001AB170 Camera_SetAndQueueScissor (Bridge) |
| Renderer_SubmitMesh | Replace | 001E6E90 Renderer_SubmitRigidInstance (Replace); 001FBF10 Renderer_RouteObjectBatches (Replace); 00210F10 Renderer_DrawIndexedBatchesWithFog (Replace); 0021A500 Renderer_DrawScissoredBatches (Replace) |
| Renderer_SubmitSkinnedMesh | Replace | 001EF3E0 Renderer_SubmitTransformedBatch (Replace) |
| Renderer_ApplyMaterial | Replace | 001EEF10 Renderer_ApplyStateCommands (Replace); 001EF330 Renderer_ExecuteDrawCommands (Replace); 001EEC90 Renderer_ApplyShaderRecord (Replace) |
| Renderer_BindTexture | Replace | 0020B0C0 Renderer_MatchXrndTextureSlot (Bridge); 0020A9E0 Renderer_GetActiveTextureBinding (Replace); 001EC1C0 Renderer_BindInlineTextureRecord (Replace) |
| Renderer_SetLights | Bridge | 0019A890 Scene_ApplyLights (Bridge); 0011D780 Renderer_ApplySharedLightList (Bridge); 00193950 Renderer_SetLightRgb (Bridge); 001ED7C0 Renderer_BuildSceneLightList (Investigate); 001ED260 Renderer_SelectObjectLights (Bridge); 0021AB10 Renderer_PackLightConstants (Bridge) |
| Renderer_RenderParticles | Replace | 00085210 FX_QueueBackLayer (Replace); 00085220 FX_QueueFrontLayer (Replace); 00085160 FX_DrawBackLayer (Replace); 001AF8E0 FX_RenderSystem (Replace); 001B6180 FX_DrawMeshPacket (Replace); 001EA120 FX_DrawSpriteList (Replace); 00202850 FX_DrawParticleSystemList (Replace) |
| Renderer_RenderUI | Initially preserve | 001C1550 UI_ReplayAndResetQueue (Replace); 001BE650 UI_ReplayTexturedRect (Replace); 001BE930 UI_ReplayTexturedQuad (Replace); 00070D70 UI_DrawUvRectNow (Replace); 001CD160 UI_EmitColoredXY (Replace); 001CF800 Font_EmitGlyphQuad (Replace) |
| Mesh_Load | Analyze and extend | 001DC240 Pax_LoadFromMem (Bridge); 00219C40 Renderer_RelocateXrndBlocks (Bridge); 001E44E0 Renderer_PrepareModelGeometry (Bridge); 001E59C0 PaxConfig_LoadFile (Bridge); 001E4AA0 Renderer_BeginModelLoad (Bridge); 001E4B60 Renderer_InitModelData (Bridge) |
| Texture_Load | Analyze and extend | 00179420 Renderer_LoadPttpTextureRecords (Bridge); 001EC600 Renderer_InitTextureFromPfhd (Bridge); 001DCF60 Ptx_AcquireFile (Bridge); 00179BB0 Renderer_RequestModelPtx (Bridge) |
| Skeleton_Update | Initially preserve | 001A82C0 Animation_UpdatePoseAndSkinMatrices (Replace); 001A4D20 Animation_BuildJointAndSkinMatrices (Replace) |
| Animation_Evaluate | Initially preserve | 001A4510 Animation_BlendLocalPose (Preserve); 001A6E30 Animation_SampleActiveTracks (Preserve); 001A81D0 Animation_AdvanceActiveTracks (Preserve) |

## Investigate

| Address | Name | Why |
|---|---|---|
| 000851D0 | FX_UnnamedVtableBodyA | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 0010B7D0 | Scene_TryOverrideOutfitPtx | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 0010BA70 | Scene_TryMergeActorTints | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 0010BAE0 | CutsceneState_InitState | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 00179EA0 | Renderer_DrawInlineQuadSet | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001B6C60 | FX_UnnamedVtableBodyB | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001B6DD0 | FX_UnnamedVtableBodyC | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001BC580 | Pax_XrndChunkCallback | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001BDFB0 | UI_ReplayCommandA | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001BDFD0 | UI_ReplayCommandB | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001BE6A0 | UI_ReplayUvRect | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001CD5F0 | Renderer_DrawGatedQuadsA | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001CD960 | Renderer_DrawGatedQuadsB | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001D9E80 | Ptx_ReadCompletion | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001DA060 | Pax_ReadCompletion | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001DC140 | Renderer_BuildPaxShaderArray | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001EBF50 | Renderer_TextureReadCompletion | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001ED7C0 | Renderer_BuildSceneLightList | Type-2 light path writes through a NULL pointer and never fills the 004E1134 list (main audit); decide whether the new renderer reproduces or fixes this before classifying. |
| 001FCCA0 | Console_TextureListPtxCallback | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001FCD30 | Console_TextureListRecordCallback | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001FD020 | Console_TextureListCommand | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 001FFCF0 | FX_UnnamedVtableBodyD | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 002268E0 | Renderer_ApplyShaderRecordFlag5 | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 0029C390 | Renderer_TextureCacheStaticInit | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 0029D640 | Ptx_FileCacheStaticInit | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |
| 002A7020 | D3D_CreateVertexShaderBody | Reached by hand from raw bytes; no Ghidra function yet. Define it, then classify. |

## No static reference

00070650 UI_QueueRotatedSolidQuad, 00087480 FX_FireAtMatrix, 00179EA0 Renderer_DrawInlineQuadSet, 001C47B0 Tint_InitEntryFromDefault, 001CD5F0 Renderer_DrawGatedQuadsA, 001CD960 Renderer_DrawGatedQuadsB, 001CDC80 UI_DrawDiagnosticGraph, 001CE570 Renderer_DrawScissorOutlines, 001CF6A0 UI_IsRectInsideSafeArea, 001DC0B0 Renderer_BuildPaxMaterialArray, 001DC140 Renderer_BuildPaxShaderArray, 001E2EB0 Shadow_AppendBonePair, 001EC920 Renderer_DestroyTextureRecord, 001EDD50 Renderer_EmitVertexConstant4, 001FD020 Console_TextureListCommand, 00215690 Renderer_FreeVertexStorage, 00226280 Renderer_SetViewportAndConstants, 002A7020 D3D_CreateVertexShaderBody, 002A85A0 D3DDevice_MultiplyTransform, 002A9290 D3DDevice_Reset, 002AD7F0 D3DDevice_DrawIndexedVerticesUP, 002AFF50 D3DDevice_RunPushBuffer
