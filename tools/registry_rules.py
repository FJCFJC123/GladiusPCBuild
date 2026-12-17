"""Classification rules for the function registry (plan Phase 4).

Each rule: (regex on the function name, subsystem, classification, plan phase that acts on it, reason).
The first matching rule wins; docs/registry/overrides.csv wins over every rule. Classifications follow the plan:
Preserve (stays as is), Bridge (original data feeds the new renderer), Replace (new native implementation),
Retire (Xbox-specific, goes away with the RHI), Investigate (not understood well enough to decide).

PLAN_ROLES maps the plan's sixteen proposed names onto the functions that actually carry that role.
"""

CLASS_RULES = [
    # ------------------------------------------------------------------ Xbox graphics libraries
    (r'^(D3D|D3DDevice|Direct3D|D3DX|XG|XGraphics|CDevice|CMiniport|Get2DSurfaceDesc|Lock2DSurface|Lock3DSurface|thunk_)',
     'Graphics library', 'Retire', 7,
     'Xbox D3D8 / D3DX / XGraphics internals; the thin RHI replaces the whole layer (the shim keeps it alive until Phase 7).'),
    # ------------------------------------------------------------------ movies
    (r'^(Sofdec|CRI|AIX|mw_)', 'Movie decode', 'Preserve', 6,
     'Sofdec/CRI decoder, clock and audio stay as they are; only the frame presentation moves to the new renderer.'),
    (r'^Movie_.*(Present|Draw|Texture|Frame|YUY2|Yuy2|Render|DisplayQuad|Caption)', 'Movie present', 'Replace', 6,
     'Decoded frames are presented through the renderer; becomes a textured quad in the new renderer.'),
    (r'^Movie_', 'Movie control', 'Preserve', 6, 'Playback state machine, subtitles and audio cues are game logic.'),
    # ------------------------------------------------------------------ Renderer_* by role (order matters)
    (r'^Renderer_.*(Equipment|Mount)', 'Attachments and equipment', 'Preserve', 5,
     'Equipment mounting, joint resolution and item masks are gameplay-side attachment logic that feeds the skeleton.'),
    (r'^Renderer_.*(Preview|ActorAppearance|ActorModelVariant|ControllerModel|ModelController)', 'Actor appearance', 'Preserve', 5,
     'Outfit selection, actor model controllers and menu previews are game-side appearance logic; the model they request is bridged.'),
    (r'^Renderer_.*(Exclusion|Selection|Lod|LOD|Visib)', 'Visibility and selection', 'Preserve', 4,
     'Named selection sets, LOD sets and exclusion masks are gameplay-driven; the new renderer consumes the resulting words.'),
    (r'^Renderer_.*(DispatchVisibleObject)', 'Scene submission', 'Replace', 4,
     'The per-object entry from the game into the renderer (plan: Renderer_RenderScene); re-implemented by the new scene pass.'),
    (r'^Renderer_.*(Frustum|CullCenter|CullRigid)', 'Culling', 'Replace', 4,
     'Frustum tests and cull centres are re-implemented by the new scene/culling pass (the cull-centre data itself is reused).'),
    (r'^Renderer_.*(D3DInterface|DisplayDevice|InitializeDisplay|VideoMode|DisplayMode|ProgramSlotsAndState)', 'Device and display', 'Replace', 1,
     'Device creation, presentation parameters, video modes and program slots become the RHI device/swapchain.'),
    (r'^Renderer_.*(ViewMatrix|ProjectionMatrix|CameraView)', 'Camera', 'Bridge', 4,
     'Camera and projection state feed the new renderer (plan: Renderer_SetCamera = Bridge).'),
    (r'^Renderer_.*(PaxShader|PaxMaterial)', 'Asset and resource lifetime', 'Bridge', 3,
     'PAX SHDR/SHD2 material constructors; serialized material data feeds the new material system.'),
    (r'^Renderer_.*(ResolveMaterialVertexKey|VertexKey|TexcoordNormalVariant|TexcoordNeedsEyeVector|SkinInfluenceCount)', 'Material keys', 'Bridge', 4,
     'The packed vertex key, pixel index and their decode are the material description the new renderer maps to its own shaders.'),
    (r'^Renderer_.*(LightVariant|LightSource|LightFragments|VertexColorCombine|VertexColorSource|GeometrySource|SpecularColorSource|SpecularPowerSource|SkinningSource|VertexProgram|VertexAttribute|VertexSource|TexcoordSource|PixelProgram|Pixel\d|PixelRecord|PixelPacket|Combiner|Microcode|Assemble)',
     'Shader construction', 'Retire', 4,
     'NV2A vertex/pixel program source generation and assembly; replaced by HLSL authored for the new material system.'),
    (r'^Renderer_.*(Shadow)', 'Shadows', 'Replace', 4, 'Shadow attachment and passes are rebuilt in the new renderer.'),
    (r'^Renderer_.*Light', 'Lighting', 'Bridge', 4,
     'Scene light lists, selection and masks feed the new renderer (plan: Renderer_SetLights = Bridge); constant packing is redone there.'),
    (r'^Renderer_.*((Texture|Vertex)Storage|VertexBuffer|ResetStreams|TexturePair|UploadTexture|TextureSizeTable|PhysicalMemory)', 'GPU resource management', 'Replace', 4,
     'GPU-side allocation, upload, binding reset and release move to the RHI resource layer.'),
    (r'^Renderer_.*(Submit|Draw|Emit|Route|Execute|ApplyState|ApplyShaderRecord|Flush|Present|Swap|ClearFrame|ClearViewport|Inline|Scissor|BindVertexProgram|BindPixelProgram|QueuedQuad|QuadGroup|QuadCorners|DepthQueue|DepthEntry|DepthBucket|DepthBounded|QueueCallback|OverlayQueue|DirtyTransforms|ActiveTextureBinding|TextureStages)',
     'Draw and state submission', 'Replace', 4,
     'Turns engine objects into D3D8/NV2A commands; this is the layer the new renderer re-implements.'),
    (r'^Renderer_.*(Load|Acquire|Request|Init|Finalize|Prepare|Relocate|Poll|Cache|Recycle|Drain|Release|Destroy|Teardown|Detach|Retire|Wrapper|ModelData|ModelReady|Pttp|Ptx|Xrnd|Instance|Program|Tint|TextureRecord|TextureName|TextureAlpha|TextureVariants|TextureFile|TextureEntry|PropDefinitions|Collect|Measure|Copy|Resolve|Match|Remap|Create|Ensure|Insert|Remove|Clear|Visit)',
     'Asset and resource lifetime', 'Bridge', 3,
     'Original asset loading, caches and lifetimes feed the new renderer; extended to GLB/DDS later (plan: Mesh_Load / Texture_Load = analyze and extend).'),
    (r'^Renderer_.*(Set|Enable|Disable|Restore|Begin|End|Append|Commit|Pack|Fog|Constant|Transform|Matrix|Scale|Blend|Depth|Culling|AlphaTest|AlphaFunc|Stencil|Stream|Filter|Addressing|Viewport)',
     'Draw and state submission', 'Replace', 4,
     'Render-state and constant writes to the device; the new renderer owns all device state.'),
    (r'^Renderer_', 'Renderer (other)', 'Investigate', 4, 'Renderer namespace, role not matched by a rule.'),
    (r'^System_', 'Device and display', 'Replace', 1, 'System-level display initialization becomes RHI startup.'),
    # ------------------------------------------------------------------ effects
    (r'^FX_.*(Draw|Render|Material|Texture|Sprite|Packet|Queue\w*Layer|WriteParticle|ParticleStreak|ParticlePoint|ParticlePosition|LightningStrip|Batch|InsertParticlesByMaterial)',
     'Effects rendering', 'Replace', 6, 'Particle, sprite and ring geometry generation and submission are rebuilt in the new renderer.'),
    (r'^FX_.*(Load|Catalog|Definition|Asset|Acquire|Parse|Register|OpenDefinitionPack|InitSystem|InitHandle|ParticleDefinitionHeap)',
     'Effects data', 'Bridge', 6, 'Effect catalogs, definitions and assets feed the new particle renderer.'),
    (r'^FX_', 'Effects simulation', 'Preserve', 6, 'Emitter instances, spawning, envelopes and timing stay original for now.'),
    # ------------------------------------------------------------------ shadows, lighting, skinning, animation
    (r'^Shadow_.*(Draw|Emit)', 'Shadows', 'Replace', 4, 'Shadow geometry emission is rebuilt in the new renderer.'),
    (r'^Shadow_', 'Shadow data', 'Bridge', 4, 'Shadow sets, bone pairs and instances describe what casts a shadow; the data feeds the new shadow pass.'),
    (r'^(Light|Lighting)_', 'Lighting', 'Bridge', 4, 'Scene light data feeds the new renderer (plan: Renderer_SetLights = Bridge).'),
    (r'^Animation_.*(Skin|Palette|Bone.*Stream|PoseBuffer|Pose.*Buffer)', 'Skinning', 'Replace', 5,
     'Bone palettes and skinned vertex paths move to the new renderer (user direction: full ownership of skinning).'),
    (r'^Animation_', 'Animation', 'Preserve', 5, 'Animation evaluation stays original until Phase 5, then is owned by the new engine.'),
    # ------------------------------------------------------------------ scene, camera, world
    (r'^Camera_', 'Camera', 'Bridge', 4, 'Camera and projection data feed the new renderer (plan: Renderer_SetCamera = Bridge).'),
    (r'^Scene_.*(Draw)', 'Scene submission', 'Replace', 4, 'Scene object draw entry; re-implemented by the new scene pass.'),
    (r'^(Scene|WorldMap)_', 'Scene management', 'Bridge', 4, 'Scene files, actors, lights, fog and world settings feed the new renderer; loading logic stays.'),
    # ------------------------------------------------------------------ assets and files
    (r'^(Pax|Ptx|PaxConfig)_', 'Asset loading', 'Bridge', 3,
     'PAX/PTX parsing, configuration and caches feed the new renderer; extended, not replaced (plan: Mesh_Load / Texture_Load).'),
    (r'^Tint_', 'Tints', 'Bridge', 3, 'Named tint sets become the per-instance colour override channel of the new material system.'),
    (r'^(Pack|File|Hash|BString|Math|Tokens)_', 'Platform and utilities', 'Preserve', 0,
     'File, pack, hashing, strings, math and token utilities are engine plumbing.'),
    (r'^(\?|_|std::|operator)', 'C runtime', 'Preserve', 0, 'C/C++ runtime and standard library.'),
    # ------------------------------------------------------------------ UI and text
    (r'^(UI|Font)_.*(Emit|Replay|Inline|Draw\w*Now|Glyph|PromptVertex|OverlayRenderState)', 'UI emission', 'Replace', 6,
     'UI/glyph geometry emission and replay are re-implemented in the new renderer (plan: UI initially preserved).'),
    (r'^(UI|Font|BattleHUD|SwingMeter|School|Town|League|Shop|Formation|TalkBox|Menu|ClassDef|GameFlow|Script|Game|Actor|Console)_',
     'UI and game flow', 'Preserve', 6, 'Interface logic, layout, command recording and game flow stay original; only emission changes (Phase 6).'),
]

CLASS_ORDER = ['Preserve', 'Bridge', 'Replace', 'Retire', 'Investigate']

# plan name -> (intended action in the plan, [function names that carry the role])
PLAN_ROLES = {
    'Renderer_Initialize': ('Replace', ['Renderer_CreateD3DInterface', 'Renderer_CreateDisplayDevice', 'Renderer_InitializeDisplay',
                                         'Renderer_InitializeProgramSlotsAndState', 'System_InitDisplayAndAssets']),
    'Renderer_BeginFrame': ('Replace', ['Renderer_ClearViewportBuffers', 'Renderer_ClearFrame', 'Renderer_ResetDepthQueue']),
    'Renderer_RenderScene': ('Replace', ['Renderer_DispatchVisibleObject', 'Renderer_DrawDepthBuckets', 'Renderer_DrawSceneObjectsAndShadows',
                                          'Scene_DrawAnimatedObjectWithLighting']),
    'Renderer_EndFrame': ('Replace', ['Renderer_SwapAndNotifyFrame', 'Renderer_PresentAndResetBindings', 'Renderer_DrawPreSwapQuad', 'D3D_SwapSetState']),
    'Renderer_SetCamera': ('Bridge', ['Renderer_SetViewMatrix', 'Renderer_SetProjectionMatrix', 'Renderer_RefreshActiveCameraView', 'Camera_SetAndQueueScissor']),
    'Renderer_SubmitMesh': ('Replace', ['Renderer_SubmitRigidInstance', 'Renderer_RouteObjectBatches', 'Renderer_DrawIndexedBatchesWithFog', 'Renderer_DrawScissoredBatches']),
    'Renderer_SubmitSkinnedMesh': ('Replace', ['Renderer_SubmitTransformedBatch']),
    'Renderer_ApplyMaterial': ('Replace', ['Renderer_ApplyStateCommands', 'Renderer_ExecuteDrawCommands', 'Renderer_ApplyShaderRecord']),
    'Renderer_BindTexture': ('Replace', ['Renderer_MatchXrndTextureSlot', 'Renderer_GetActiveTextureBinding', 'Renderer_BindInlineTextureRecord']),
    'Renderer_SetLights': ('Bridge', ['Scene_ApplyLights', 'Renderer_ApplySharedLightList', 'Renderer_SetLightRgb', 'Renderer_BuildSceneLightList',
                                       'Renderer_SelectObjectLights', 'Renderer_PackLightConstants']),
    'Renderer_RenderParticles': ('Replace', ['FX_QueueBackLayer', 'FX_QueueFrontLayer', 'FX_DrawBackLayer', 'FX_RenderSystem', 'FX_DrawMeshPacket',
                                              'FX_DrawSpriteList', 'FX_DrawParticleSystemList']),
    'Renderer_RenderUI': ('Initially preserve', ['UI_ReplayAndResetQueue', 'UI_ReplayTexturedRect', 'UI_ReplayTexturedQuad', 'UI_DrawUvRectNow',
                                                  'UI_EmitColoredXY', 'Font_EmitGlyphQuad']),
    'Mesh_Load': ('Analyze and extend', ['Pax_LoadFromMem', 'Renderer_RelocateXrndBlocks', 'Renderer_PrepareModelGeometry', 'PaxConfig_LoadFile',
                                          'Renderer_BeginModelLoad', 'Renderer_InitModelData']),
    'Texture_Load': ('Analyze and extend', ['Renderer_LoadPttpTextureRecords', 'Renderer_InitTextureFromPfhd', 'Ptx_AcquireFile', 'Renderer_RequestModelPtx']),
    'Skeleton_Update': ('Initially preserve', ['Animation_UpdatePoseAndSkinMatrices', 'Animation_BuildJointAndSkinMatrices']),
    'Animation_Evaluate': ('Initially preserve', ['Animation_BlendLocalPose', 'Animation_SampleActiveTracks', 'Animation_AdvanceActiveTracks']),
}
