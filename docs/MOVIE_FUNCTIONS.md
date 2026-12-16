# Full-motion video function index

This [movie audit](MOVIES.md) adds 78 working names to default.xbe. The existing name mw_sfd_start_ex was retained and its register usage documented. All 79 names, entry points and decompiler comments were read back. The labels describe observed behavior. Addresses, offsets and bit masks use hexadecimal. Existing CRI labels elsewhere in the image may refer to a different layer or operation.

## Preserved player entry

| Entry | Working name | Evidence |
| --- | --- | --- |
| 0023B4C0 | mw_sfd_start_ex | ESI is the player from the file, memory or stream caller. Reset the decoder at player +40, clear +7C and +80, request standby and start, reapply pause +72 and write status 1 at +08. The file opens afterwards at 0023B5E3. |

## Game and movie state

| Entry | Working name | Evidence |
| --- | --- | --- |
| 000352F0 | Movie_ShutdownGlobal | Pass 004CAC18 to the middleware shutdown path at 001D5CE0 from the main loop. |
| 00035310 | Movie_StopAndRestoreLoading | Test mask 3, stop the global movie when indicated and request loading state 1 through 001935F0. |
| 00035350 | Movie_IsFinished | Return bit 1 of the game flags at 004CAC18. MovieState_HandleState tests this before the direct overlay call. |
| 00035360 | Movie_IsActive | Return bit 0 of the game flags at 004CAC18. Used after open and by the main loop. |
| 000353C0 | Movie_SetSubtitleEntry | Store the cue start time and replace the referenced string for one eight-byte subtitle entry. |
| 00035510 | Movie_ClearSubtitleTable | Release 64 subtitle references, clear their times, reset the count and clock and invalidate both cue indices. |
| 000355B0 | Movie_ReadSubtitleTable | Parse SUBTITLECOUNT and timed SUBTITLE strings. Publish the count after all entries succeed or clear the table on failure. |
| 00035710 | Movie_InitGlobal | Clear the subtitle table and initialize movie object 004CAC18 through 001D61C0. |
| 00035720 | Movie_OpenWithSubtitles | Build the movie path, select audio and ENG subtitle variants, install callback 00035430 and pass the file to 001D6710. |
| 001935F0 | UI_SetLoadingOverlayActive | Change flag 0049C2E8 and update loading timing and callbacks. Movie open requests zero and stop requests one. |
| 001D5CE0 | Movie_ShutdownMiddleware | Stop the CRI worker group then call the platform stub and tail jump to 00211410. |
| 001D5D40 | Movie_BuildDisplayQuad | Center from the supplied width and height. Write four 18h-byte vertices at +EC with fixed 640 by 480 extents and half-pixel position bias. |
| 001D61C0 | Movie_InitPlayback | Initialize the display quad, DirectSound and CRI services. Enable AIX and six outputs and pass the 59.94 configuration at +08 to 00212800. |
| 001D62C0 | Movie_OpenAndPreroll | Test path, allocate the YUY2 pair and player work, prepare optional AIX, pause and open via slot +18, wait for status 2 and resume. |
| 001D6710 | Movie_StartFile | Call 001D62C0, initialize the missing-file timer and replace the stored filename at 004CAE7C. |
| 001D6780 | Movie_StopPlayback | Clear caption fields. Call player slot +1C and release resources for a present handle without flag 8. Set game flags to 2. |
| 001D6120 | Movie_ReleasePlayback | Destroy optional AIX, release the player via slot +14, free the work buffer and tail jump to Renderer_FreeTexturePair. |
| 001D6AA0 | Movie_InitAudioDevice | Call the platform initializer then create a DirectSound interface at movie +14C. |
| 001D6BC0 | Movie_AllocateYuy2Pair | Create two format 24h texture headers at 004CAE80 and 004CAE94. Zero the selector and fill both payloads with 80108010h. |
| 001D6B60 | Movie_ConvertNextTexture | Toggle pair selector, lock level zero, pass pitch and frame height to output setup and convert into the locked bits. |
| 001D6630 | Movie_PumpPlayerFrame | Service CRI and optional AIX, convert and release a nonempty frame, then poll player slot +20. Status 3 releases resources before storing +58. |
| 001BD500 | Renderer_ResetTextureStagesAfterDraw | Rebind 004E27D4 to the requested stages, update the cache and clear the active stage and wrapper. Movie passes one. |

## CRI setup and scheduling

| Entry | Working name | Evidence |
| --- | --- | --- |
| 002113A0 | CRI_InitFileServices | Install file service callbacks and initialize the path layer using the configuration supplied at movie startup. |
| 00211410 | CRI_ShutdownFileServices | Final part of the movie middleware shutdown path. Check service state and call 00226C50 and 00229C00. |
| 00211430 | CRI_SetSoundInterface | Forward the supplied DirectSound interface as argument two to 0022A5B0 with index zero. |
| 00211700 | CRI_StartServiceThreads | On first use configure three workers and priorities, resume the vertical blank and service workers and register the group 5 callback. |
| 00211890 | CRI_StopServiceThreads | Decrement the worker reference count and signal, join and close service threads on final shutdown. |
| 00211B70 | AIX_InitOutputPool | Clear the pool at 005B34A0 on first use and increment the reference count at 00529274. |
| 00212000 | AIX_DestroyPlayer | Release AIX stream resources and ADXT outputs before the game frees the work buffer. |
| 00212490 | Sofdec_GetRuntime | Return the CRI movie runtime at 005B26A0. Its eight player slots start at +68 with stride 1B0. |
| 00212800 | Sofdec_InitPlaybackServices | Configure the timing and service callbacks. Register 002364C0 for group 2 and 00236870 for group 5 or 4 according to configuration +0C. |
| 00212960 | CRI_InitMovieClock | Cache a middleware value at 00565E18 and query performance frequency into 00565E10. |
| 002116A0 | CRI_RunVBlankGroupThunk | Jump to 0022CE00 for SVM group 2. The service worker at 002115C0 calls the target directly. |
| 0022CE00 | CRI_RunVBlankGroup | Invoke SVM_ExecSvrFuncId with group 2 from the worker waiting at 002115B0. |
| 0022CE70 | CRI_RunWorkerGroup | Invoke SVM_ExecSvrFuncId with group 5. Called at 0021162B in the service worker. |
| 0022B640 | CRI_ServiceMovieAudioOutputs | Guard with 00567A88 and service 16 live slots of stride A8 at 005AD940. The PC port wraps each check and service in its CRI lock. |
| 00236220 | Sofdec_RegisterVBlankService | Register the callback in SVM group 2 and save the supplied ID at 0057D5F0. |
| 00236270 | Sofdec_RegisterWorkerService | Register the supplied callback in SVM group 5 and store the registration at 0057D4E8. |
| 002362B0 | Sofdec_RegisterMainService | Register the supplied callback in SVM group 4 and store the registration at 0057D5F4. |
| 00236800 | Sofdec_ServicePlayerPool | Guard the runtime with +58 and visit eight active nonbusy player slots, calling mwPlyExecSvrHndl at 00236841. |

## Start, status and stream lifetime

| Entry | Working name | Evidence |
| --- | --- | --- |
| 0023B810 | Sofdec_StartFileSlot | Vtable 003854E8 slot +18. Check player and filename then call mwPlyStartFname with range arguments zero and minus one. |
| 0023B660 | Sofdec_StartMemorySlot | Vtable slot +40. Set up the memory source at player +EC through +F4 and enter mw_sfd_start_ex with the player in ESI. |
| 0023B2F0 | Sofdec_StopPlayerSlot | Vtable slot +1C. Validate the player, stop the decoder, clear stream linkage and reset +74. |
| 002148F0 | Sofdec_ResetPictureMetadata | Clear player +94 and +98 and pass zero to 00215870 during shared start. |
| 00215B40 | Sofdec_ResetAdditionalStream | Invoke slot +14 of the player +AC stream when present during mw_sfd_start_ex. |
| 00215AF0 | Sofdec_AttachAdditionalStream | Attach player +AC to the decoder as stream 2 unless player +0C equals 2 or no stream exists. |
| 00215B20 | Sofdec_ClearAdditionalCounters | Clear player +B8, +BC and +C0 after stream setup at creation and restart. |
| 0023AFA0 | Sofdec_RequestStandby | Validate the decoder and write request 3 at decoder +44. Called by mw_sfd_start_ex at 0023B52C. |
| 002390A0 | Sofdec_RequestStart | Check decoder setting 2Fh and use 0023AE90 or write request 4 at decoder +44. Mark +3C active. |
| 00249460 | Sofdec_EnableLinkedStream | Validate the decoder and request setting 31h equal to 1 when the player link flag is set. |
| 002379B0 | Sofdec_GetDecoderState | Validate the decoder and return its state at +40. Distinct from player status at player +08. |
| 00236660 | Sofdec_AdvancePlayerStatus | Advance player state 1 to 2 for decoder states 4 or 6. For state 2 run playback and error checks. |
| 002363B0 | Sofdec_ServicePlayingState | Check termination, service the additional-info stream via 00215F30, clear user stream state and set player +08 to 3 for decoder state 6. |
| 00236420 | Sofdec_CheckStreamErrors | Check player streams +44 and +4C and set status 4 on error. Close and clear the failed +44 stream. |
| 002367B0 | Sofdec_SynchronizePlayerService | Set player +5C and runtime +24 guards, synchronize, then wait through 00236620 if the player is still busy. |
| 00236620 | Sofdec_WaitForPlayerService | Guard the player and runtime around up to ten vertical blank waits while player +60 remains set. |

## Decoder requests and state transitions

| Entry | Working name | Evidence |
| --- | --- | --- |
| 00237A10 | Sofdec_GetDecoderSetting | Return the word at decoder +998 plus four times the setting index. Index 2F selects the alternate start request at 002390C6. |
| 0023AE90 | Sofdec_WriteStandbyRequest | Write request 3 at decoder +44. Sofdec_RequestStart takes this branch when decoder setting 2F equals one. |
| 002396A0 | Sofdec_ServiceDecoder | Validate the decoder, set +3C to one and pass it in EAX to 002395A0. Called by player service at 002366F0. |
| 002395A0 | Sofdec_AdvanceDecoderState | Require state 1 through 4 and nonzero +3C. Clear +3C, dispatch on +40 via 00239680 and write the resulting state to +40 at 0023965E. |
| 00238410 | Sofdec_CheckStartChannels | Decoder in ESI. For each enabled setting 5 and 6, require a nonzero combined result from 00248EC0 and 00248F00 on channels 6 and 7 respectively. |
| 00239220 | Sofdec_AdvanceDecoderState2 | Wait for 00238410. Request 3 selects state 3. Requests 4 and 6 can advance directly to 4 through 00238D50 and channel 7 operation 6, otherwise return 3. |
| 002392A0 | Sofdec_AdvanceDecoderState3 | Requests 2 and 3 select their respective states. Requests 4 and 6 retry the gate at 00238D50 and dispatch channel 7 operation 6 on success. |
| 00238D50 | Sofdec_CanEnterState4 | Gate for decoder states 2 and 3. Check +9D0, +9AC, +F24 and the signed +F40 versus +A4C threshold before consulting 00238710. |
| 00239380 | Sofdec_CheckDecoderTermination | In state 4 test end conditions and channel 7 operation 7. The fallthrough at 002393E3 sets state 1 and request 6. Check the subsequent service result. |
| 00239310 | Sofdec_UpdateDecoderPhase | Test decoder +95C, alternate between 00238DA0 and 00238EA0 and call 0023AFD0 on a phase change. Zero permits the request 6 check at 00239653. |

## Frame ownership and conversion

| Entry | Working name | Evidence |
| --- | --- | --- |
| 00238BE0 | Sofdec_AcquireDecoderPicture | Clear output, dispatch channel 6 operation 0B and set decoder +958 when a picture is returned. |
| 00238C40 | Sofdec_ReleaseDecoderPicture | Clear decoder +958 and dispatch channel 6 operation 0C for the supplied picture. |
| 00248E60 | Sofdec_DispatchChannelOperation | Read the channel table at decoder +3AEC plus channel times 7AC and invoke the indexed operation if the table exists. |
| 002321D0 | Sofdec_IsNextPictureReady | Validate the decoder then call 0024BA70. A result of one permits the skip loop in mwPlyGetCurFrm. |
| 00214EE0 | Sofdec_CheckFirstPictureData | On first picture after reset, set player +94, clear +98 and check decoder data for additional metadata. |
| 00214D40 | Sofdec_BuildFrameDescriptor | Copy picture pointer, format, dimensions, timing and picture type into the 40h-byte descriptor returned to the game. |
| 0023DCF0 | Sofdec_SetOutputStrideAndHeight | Store output parameters at conversion context +08 and +0C. The movie caller supplies locked byte pitch and decoded height. |
| 0023EC50 | Sofdec_SelectYuv422Conversion | Route composition modes 11h, 101h and 1001h to 0023E400 with a direct or table conversion selector. |
| 0023E400 | Sofdec_BuildYuv422Conversion | Assemble source planes and output geometry. Use nonzero context pitch and height or fall back to descriptor fields. |
| 00255700 | Sofdec_PackYuv422Direct | Set one-row and two-row destination increments from output +0C before entering 00255580. |
| 00255580 | Sofdec_InterleaveYuvRows | Interleave plane bytes with MMX into two output rows at a time and advance by the configured row pair stride. |
| 00256110 | Sofdec_PackYuv422WithTable | Derive destination row steps. In build 5558 the first predicate at 0025C890 returns one, selecting 00255740. The alternate call to 00255C10 is bypassed. |

## Additional bookmarks

These are instruction sites or entries without a separate function edit. They include calls from already named routines.

| Address | Evidence |
| --- | --- |
| 00035300 | Direct entry from MovieState_HandleState at 00101D80. Load 004CAC18 and jump to 001D5FA0. Distinguish this route from queued replay. |
| 00035430 | Caption callback at movie +260. Add supplied delta, scan from the last cue, choose the last active interval and return the string pointer if present. |
| 00035974 | Zero variant branches to the ENG_F subtitle template. Check against the audio suffix chosen at 001D6483. |
| 00101D80 | Direct movie call after finished test and before final skip decision. Compare with 001CCBB0 using frame and thread IDs. |
| 001D5D10 | Registered at 001D62A1 via 002116F0. The callback consists of a self jump. Reachability is unresolved. |
| 001D62EC | Missing file stores flags 8 alone. Check the active-bit guard at 001D5FA8 before expecting the queued missing-file message. |
| 001D6593 | Call player slot +18 at 00385500 with the movie path. Follow 0023B810 through 0023B5C0 and mw_sfd_start_ex. |
| 001D65CC | Player preroll repeats for any status except 2. Correlate audio service, blank waits and player state without forcing failure. |
| 001D66E5 | After release, store player status 3 at movie +58. The signed draw comparison at 001D6D44 still admits it. |
| 001D6B9A | Pass locked pitch and decoded frame height to mwPlyFxSetOutBufSize. Next call gets pBits. |
| 001D6E12 | Read selected texture pointer. Inspect the null case after status 3, then correlate stage zero, draw, YUV disable and reset. |
| 002115A0 | CRI worker waits for vertical blank at 002115B0, runs group 2 and wakes the service thread at 002115CC. |
| 00211610 | CRI worker dispatches group 5 at 0021162B. Check timing against the render loop and ADXM group 4. |
| 00212B80 | Player slot +20 returns +08 except for the invalid and playing filters. Stored state 2 returns 2 only for decoder state 4 or 6. |
| 002158D0 | Output setup forwards the game's lock pitch and picture height to 0023DCF0 on player +88. |
| 00215F70 | The existing ARGB name also appears in the YUV path. EDI supplies the frame and EAX the output descriptor. Check final packing downstream. |
| 002364C0 | Registered for group 2 at 002128E7. Increment timing counters and service 00238320 if enabled. |
| 00236870 | Service dispatch guard before the eight-player sweep at 00236800. Installed on group 5 with the supplied configuration. |
| 0023B5D8 | File path enters mw_sfd_start_ex with ESI holding the player. 0023B5E3 opens the stream after return. |
| 0023B6BF | Memory source enters mw_sfd_start_ex with ESI holding the player. No direct game caller confirmed here. |
| 0023B722 | Stream source enters mw_sfd_start_ex after assigning +C8 and setting +DC to 2. |
| 0023F240 | Check special composition first. The ordinary format 3 branch reaches 0023EC50 and the output descriptor at 0023E400. |
