# Effects function index

The 122 working names and comments below were read back from default.xbe. See the [effects audit](EFFECTS.md) for the call chains and asset survey. Addresses and field offsets use hexadecimal. Names describe the observed behavior and do not establish a calling convention or an original source name.

## Catalog and shared token reader

| Entry | Working name | Evidence |
| --- | --- | --- |
| 00087CE0 | FX_LoadCatalog | Read the config token file, open FX dictionaries, register SETFX entries and release the shared pack at the end. |
| 000848E0 | FX_OpenDefinitionPack | Open fx_files.pak, install fx_strings.bin and fx_lines.bin and resolve keyword IDs with the FX token table. |
| 001E5D00 | Pack_Open | Read the pack and publish its base and directory. Use count at +04 and 10h-byte entries at +08. Clear entry +0C. The PAK1 signature is observed in assets and is not tested here. |
| 001E6270 | Pack_GetMemberData | Find a named member and return active base 004CF1DC plus the offset at entry +04. |
| 001E5F50 | Pack_FindMember | Compare the requested basename against directory names ignoring case. Increment entry +0C on hit. |
| 001ACA20 | Tokens_SetDictionaries | Publish line and string dictionary pointers at 004B2A2C and 004B2A30 for token readers. |
| 001AD0D0 | Tokens_SetKeywordTable | Install the keyword table used for text tokens and shared dictionary resolution. |
| 001AD290 | Tokens_ResolvePackedKeywords | Resolve the first word of each packed line in place. Replace its string offset with token ID and FF FF. |
| 001ADBF0 | Tokens_InitReader | Copy shared dictionary pointers into reader +1564 and +1568 and set up input if supplied. |
| 001AD900 | Tokens_OpenStream | Try the active pack with a .brf suffix. On hit set +155C cursor and +1560 remaining bytes. Otherwise open the original path. |
| 001AD730 | Tokens_ReadNext | Consume a one or two byte packed line ID and expand it, or read from the text input path. |
| 001AD390 | Tokens_ExpandPackedLine | Use the low 24 bits of the descriptor as a byte offset and the high byte as the field count. |
| 001ACA40 | Tokens_DecodePackedWord | Decode a string from its three byte offset and strip the end marker from the final character. |
| 000867F0 | FX_FindCatalogEntry | Select a bucket at 003D2C50 by low seven hash bits and compare the full hash along its chain. |
| 00087A00 | FX_RegisterCatalogEntry | Reuse or create an FX catalog entry and optionally request its resources. |
| 000879B0 | FX_InitCatalogEntry | Initialize alias and load state and obtain the emitter asset at 000879DC. |

## Assets, definitions and dependencies

| Entry | Working name | Evidence |
| --- | --- | --- |
| 00019700 | FX_AcquireEmitterAsset | Reuse an emitter by case insensitive name with reference count at +14 or construct a new asset. |
| 000192B0 | FX_InitEmitterAsset | Set up the emitter asset and load its definition stream via 00018F60. |
| 00018F60 | FX_LoadEmitterDefinitions | Read successive FX_NAME blocks from a token stream and parse emitter definitions via 001BB6B0. |
| 001BB6B0 | FX_ParseEmitterDefinition | Parse common fields, append packets and dispatch child asset acquisition by type 0 through 4. |
| 001B4CE0 | FX_AppendPacketDefinition | Allocate a 24h byte packet and link it through emitter head +8C and tail +90. |
| 001B2A80 | FX_InitPacketDefinition | Initialize packet type, timing, name and child fields. The caller at 001B4D1E links the new packet through +04 and +00 after this returns. |
| 001BB410 | FX_AcquireSpriteAsset | Acquire a cached sprite asset or initialize one for packet type 0. |
| 001BAB60 | FX_InitSpriteAsset | Build a sprite asset and load its sprite definition stream. |
| 001BA010 | FX_LoadSpriteDefinitions | Read sprite definitions from the FX token reader. |
| 001BB330 | FX_AcquireRingAsset | Reuse or construct the ring asset for packet type 1. |
| 001BA8C0 | FX_InitRingAsset | Initialize a ring asset and open its ring definition stream. |
| 001B9D40 | FX_LoadRingDefinitions | Parse ring definition blocks through the FX token reader. |
| 001BB4F0 | FX_AcquireParticleAsset | Reuse or construct the particle asset for packet type 2. |
| 001BAE00 | FX_InitParticleAsset | Initialize a particle asset and load the particle definition stream. |
| 001BA320 | FX_LoadParticleDefinitions | Parse successive particle blocks with 00203DA0. |
| 00203DA0 | FX_ParseParticleDefinition | Decode rate, lifetime, launch and fade ranges, colors and atlas dimensions at +D8 and +DA with fps at +DC. |
| 001B62C0 | FX_AcquireMeshAsset | Acquire the model resource used by emitter packet type 3. |
| 001B5DB0 | FX_InitMeshAsset | Set up the FX mesh asset including PAX model and PAN animation handling. |
| 001BB5D0 | FX_AcquireLightningAsset | Reuse or construct the lightning asset for packet type 4. |
| 001BB090 | FX_InitLightningAsset | Initialize a lightning asset and read its definition stream. |
| 001BA5F0 | FX_LoadLightningDefinitions | Parse lightning definition blocks from the FX token reader. |
| 00087860 | FX_RequestCatalogResources | Increment entry +0C, request emitter resources on first load and poll readiness. |
| 00086B10 | FX_RequestEmitterResources | Traverse definitions via +78 and packet chains via +8C on the first request. |
| 000868A0 | FX_RequestPacketResources | Dispatch a packet resource request by the type word at +0A. |
| 00086A40 | FX_CheckEmitterResources | Walk the emitter definitions and test packet dependencies for readiness. |
| 00086C60 | FX_IsCatalogEntryReady | Test state at +08. Reject zero, accept two and promote a pending entry when its dependencies pass. |
| 000881B0 | FX_RegisterMissingEmitter | For an uncatalogued name, construct its emitter path with .emt and request registration with loading enabled. |
| 001B9500 | FX_AppendParticleDefinition | Allocate an E0h byte definition and link successful entries into the particle asset list. |
| 001B8240 | FX_InitParticleDefinition | Initialize the common fields, name and particle defaults before reading the definition tokens. |
| 001B28C0 | FX_SetParticleDefaults | Set particle ranges and colors. The atlas defaults to one column and one row at zero fps when frame tags are absent. |

## Spawning and attachment

| Entry | Working name | Evidence |
| --- | --- | --- |
| 00087170 | FX_FireOnActor | Fire by alias with actor position and controller for attachment resolution. |
| 00087320 | FX_FireAtPosition | Resolve catalog entry and fire via the position path at 00087448. |
| 00087480 | FX_FireAtMatrix | Resolve catalog entry and spawn using an initial matrix snapshot. |
| 000875E0 | FX_FireOnMatrix | Resolve catalog entry and spawn with a retained source matrix pointer. |
| 00086D80 | FX_FireEntryAtPosition | Dispatch the entry emitter asset to the position and optional controller spawn path. |
| 00086DB0 | FX_FireEntryAtMatrix | Dispatch the entry emitter asset to the copied matrix spawn path. |
| 00086DE0 | FX_FireEntryOnMatrix | Dispatch the entry emitter asset to the retained matrix spawn path. |
| 001B9810 | FX_SpawnAtPosition | Create a handle and emitter instances. Resolve optional controller joints with a bodyThoracic fallback. |
| 001B9B90 | FX_SpawnAtMatrix | Create the handle and initialize emitter transforms from a copy of the supplied matrix. |
| 001B99E0 | FX_SpawnOnMatrix | Retain the supplied matrix at +84 and its translation pointer at +44 on emitter instances. |
| 001B52A0 | FX_UpdateJointAttachment | Compose indexed joint transform with the controller matrix into emitter matrix +58. |
| 001B4C80 | FX_InitHandle | Link the handle into 004B2D1C and 004B2D20 and publish it at 004B2CAC for instance construction. |
| 001B8F60 | FX_InitEmitterInstance | Install vtable 00356AF8, inherit the handle at +30, initialize matrix +58 and clear the packet list at +60 and +64. The spawn routines create packet instances. |
| 001B8950 | FX_InitPacketInstance | Store definition at +64, remaining count byte at +41, negative delay at +1C and accumulator at +58. |
| 001B96A0 | FX_UpdatePacket | Select delay clock from handle flags. Accumulate rate times time_delta and launch child types 0, 1, 2 and 4 subject to count. |
| 001B9240 | FX_SpawnSprites | Create sprite instances from a packet with launch dependent position ownership. |
| 001B91D0 | FX_SpawnRings | Create ring instances for type 1 packets. |
| 00203880 | FX_SpawnParticleSystems | Walk particle definitions via +90 and create A0h byte systems. Launch zero copies position, otherwise retain the source. |
| 001B92B0 | FX_SpawnLightning | Create lightning instances from type 4 packets. |

## Update and render scheduling

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001B1AA0 | FX_InitSystem | Initialize FX projection and register diagnostics, draw suppression and firing controls. |
| 001B1820 | FX_UpdateSystem | Guard against a second update, reset handle counts, update six lists in order and sweep handles. |
| 001B0F90 | FX_AgeAndSweepHandles | Advance +14 by time_delta, report active counts and reclaim eligible empty handles. |
| 001B1890 | FX_ClearInstances | Clear the active instance lists for all six FX families. |
| 001B19A0 | FX_Shutdown | Clear instances and release cached resources and FX storage. |
| 001B5370 | FX_EvaluateEmitterTransform | Evaluate emitter attachment and envelope driven transform for the root update. |
| 001B6180 | FX_DrawMeshPacket | Prepare the type 3 matrix and scale and dispatch the rigid or visible model draw. |
| 00085210 | FX_QueueBackLayer | Queue callback 00085160 through the renderer callback FIFO. |
| 00085220 | FX_QueueFrontLayer | Queue callback 000851D0 through the renderer callback FIFO. |
| 001BFA30 | Renderer_QueueCallback | Append a 14h byte callback record with argument +0C and function +10 to the renderer queue. |
| 00085160 | FX_DrawBackLayer | Select the FX camera and 80000000 layer, render with argument zero and restore the camera. |
| 001AF8E0 | FX_RenderSystem | Clear the update guard, optionally set up the camera and sum six family returns unless noDraw_fx is set. |

## Lists and instance construction

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001B11F0 | FX_UpdateRingList | Walk the ring list at 0050ABC8 via +50 and dispatch update slot +0C or destruction. |
| 00205CD0 | FX_DrawRingList | Filter the ring list at 0050ABC8 and invoke virtual draw +10 at 00205D4C. |
| 001B7910 | FX_InitRingInstance | Initialize a ring instance with vtable 003569E0 for the FX list passes. |
| 001B1150 | FX_UpdateSpriteList | Walk the sprite list at 004E10EC via +50 and dispatch update slot +0C or destruction. |
| 001EA120 | FX_DrawSpriteList | Filter the sprite list at 004E10EC and invoke virtual draw +10 at 001EA1BD. |
| 001B7EA0 | FX_InitSpriteInstance | Initialize a sprite instance with vtable 003569F8 for the FX list passes. |
| 001B1290 | FX_UpdateParticleSystemList | Walk the particle system list at 005095CC via +50 and dispatch update slot +0C or destruction. |
| 00202850 | FX_DrawParticleSystemList | Filter the particle system list at 005095CC and invoke virtual draw +10 at 002028D0. |
| 00203450 | FX_InitParticleSystemInstance | Initialize a particle system instance with vtable 00359AB4 for the FX list passes. |
| 001B1470 | FX_UpdateBlankList | Walk the blank list at 00509588 via +50 and dispatch update slot +0C or destruction. |
| 001FEE90 | FX_DrawBlankList | Filter the blank list at 00509588 and invoke virtual draw +10 at 001FEF02. |
| 001FF810 | FX_InitBlankInstance | Initialize a blank instance with vtable 00359908 for the FX list passes. |
| 001B1330 | FX_UpdateLightningList | Walk the lightning list at 0050AC38 via +50 and dispatch update slot +0C or destruction. |
| 00208940 | FX_DrawLightningList | Filter the lightning list at 0050AC38 and invoke virtual draw +10 at 002089AF. |
| 001B83B0 | FX_InitLightningInstance | Initialize a lightning instance with vtable 00356A18 for the FX list passes. |
| 001B13D0 | FX_UpdateEmitterList | Walk the emitter list at 004B2D30 via +50 and dispatch update slot +0C or destruction. |
| 001B59A0 | FX_DrawEmitterList | Filter the emitter list at 004B2D30 and invoke virtual draw +10 at 001B59F5. |
| 001B66E0 | FX_InsertSpriteByMaterial | Link a sprite by descending unsigned material pointer. Insert before equal keys. |
| 002029A0 | FX_InsertParticlesByMaterial | Link a particle system by descending unsigned material pointer. Insert before equal keys. |

## Geometry and emission

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001AEDB0 | FX_SetupDrawMatrices | Select the FX projection at 004B2B80 and set world and related transforms from 0037F920. |
| 001B0A40 | FX_BatchSpriteQuad | Project a rotating billboard or use the alternate camera path. Split the inline batch on a material change. |
| 001AF580 | FX_WriteSpriteQuad | Emit four inline vertices with XYZ, UV and packed color. |
| 002015E0 | FX_EvaluateParticleEmission | Evaluate particle curves and compute emission budget and initial particle properties. |
| 001B2560 | FX_CheckMaterialTextures | Validate each nonzero texture wrapper at material +28 and +2C. |
| 00202AC0 | FX_DrawParticleNodes | Remove expired nodes, reserve four vertices per survivor and return survivor count even if reservation fails. |
| 00201050 | FX_ProjectParticleStreak | Evaluate head and earlier tail positions, project, size and shade the streak and emit its quad. |
| 00209420 | FX_EvaluateParticlePosition | Evaluate origin plus direction times speed times age minus owner vector times age squared. |
| 002094A0 | FX_ProjectParticlePoint | Check camera depth bounds before transforming the point with the camera matrix at +20. |
| 002007A0 | FX_WriteParticleQuad | Write the four inline streak vertices with aspect correction and shared atlas coordinates. |
| 002058D0 | FX_DrawRing | Ring draw slot +10. Apply material and submit mode 6 layout 4 or dispatch the alternate ring path at 002054D0. |
| 002054D0 | FX_DrawAlternateRing | Alternate ring draw with mode 6 batches of 80 vertices and a separate mode 2 path. |
| 00208510 | FX_DrawLightning | Lightning draw slot +10. Set up the transform and dispatch strip geometry via slot +14. |
| 00207130 | FX_EmitLightningStrip | Emit position, UV and color with inline mode 6 and layout 0C. Reserve twice the segment count times the cross section count plus seam. |
| 00209070 | FX_UpdateLightning | Lightning update slot +0C evaluates slot +04 and can spawn further lightning instances. |
| 00200080 | FX_EnsureParticleDefinitionHeap | Create ParticleEmitterDataHeap at 00509594 on first use by particle definition storage. |
| 00200E80 | FX_PrependParticleGroup | Insert a new particle group at the list head, retaining a tail pointer. Called after group initialization at 00201F8F. |
| 00200900 | FX_InitParticleNode | Set lifetime, speed, direction, origin, lag and width deltas, birth clock, owner and signed channel differences before insertion. |

## Shared fields, curves and material state

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001B7280 | FX_ParseCommonDefinition | Read timing, texture, flags, draw type and envelope slots shared by FX definitions. |
| 00084B90 | FX_BuildTexturePath | Build an effects texture path from the supplied texture name. |
| 00085430 | FX_InitMaterial | Initialize texture wrappers, flags and stage presets for an FX material. |
| 001B2000 | FX_EvaluateEnvelope | Evaluate packed envelope keys with range mapping and bend dependent interpolation. |
| 001B2270 | FX_EvaluateOscillation | Evaluate an alternating phase using the envelope word at +0A. |
| 001B2420 | FX_CollapseConstantEnvelope | Reduce equal value two key envelopes to scalar +14 with count zero. |
| 001B6B70 | FX_FindMatchingEnvelope | Compare scalar or keyed envelopes against the shared list at 004B2C68. |
| 001B2650 | FX_ApplyMaterial | Cache the material pointer at 004B2C74. Apply texture stages, blend presets, culling, alpha test and depth flags. |

## Additional dispatch targets

These 11 addresses have Renderer audit bookmarks only. The Ghidra function query returned no function at each address. The callback references, table entries and instruction checks are independent of Ghidra's function boundaries.

| Address | Observation |
| --- | --- |
| 000851D0 | Front layer callback queued at 00085227. Select mask 40000000 and invoke FX_RenderSystem at 000851EF. |
| 001BE000 | Renderer callback vtable 00356C2C slot +04. Invoke the function at +10 with argument +0C. |
| 001B6C60 | Emitter vtable 00356AF8 update +0C. Evaluate transform and packet launch and tick type 3 animation. |
| 001B6DD0 | Emitter draw slot +10 dispatches type 3 packets to FX_DrawMeshPacket at 001B6E0F. |
| 001E9350 | Sprite draw slot +10 invokes FX_BatchSpriteQuad at 001E93A3 with the draw type. |
| 00202C00 | Particle draw slot +10 checks material, selects atlas UVs using the system clock and calls FX_DrawParticleNodes. |
| 001FDC40 | Blank FX vtable 00359908 draw slot +10 called through 001FEF02. |
| 00206410 | Ring update slot +0C of vtable 003569E0. Cross check instance lifetime with handle state. |
| 001EADF0 | Sprite update slot +0C of vtable 003569F8. Cross check instance lifetime with handle state. |
| 00203700 | Particle system update slot +0C of vtable 00359AB4. Cross check instance lifetime with handle state. |
| 001FFCF0 | Blank FX update slot +0C of vtable 00359908. Cross check instance lifetime with handle state. |
