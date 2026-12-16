# UI and font function index

These 135 working names and comments were read back from the original default.xbe. Addresses and field offsets are hexadecimal. The labels describe observed behavior. Source names, argument types and runtime coverage remain open. See the [UI audit](UI_RENDERING.md) for the paths, asset evidence and capture plan.

## Command storage and replay

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001BC570 | UI_ReplayQueueThunk | Tail jump from the frame call at 001CD3ED to the overlay replay loop at 001C1550. |
| 001BDCC0 | Renderer_InitStateAndOverlayQueue | Set initial render state, initialize the overlay arena and empty FIFO, register callbacks and load CommonTextures.ptx. |
| 001C1FC0 | Renderer_InitInlineLayouts | Build 32 inline declaration records at 004BECF0, strides in words at 004BEC68 and per-layout vertex limits using 7FAh words. |
| 001C1550 | UI_ReplayAndResetQueue | If enabled, set full viewport and unlit blend state then call each command slot +04 in FIFO order. Reset the string and command arenas even if disabled. |
| 001BF2B0 | UI_AppendCommand | Link a command at the tail with previous +08 and next +04. Called for projected text. |
| 001BDF40 | UI_ReserveText | Reserve a nonempty string and terminator through 00380008 if the new offset stays strictly below 1000h. |
| 001BF510 | UI_QueueViewport | Queue x, y, width and height in a 1Ch byte command with vtable 00356C0C for gfx_SetViewport. |
| 001BF590 | UI_QueueScissor | Store the four cached-scissor arguments at +0C through +18 for replay via 00356C14. |
| 001BF610 | UI_QueueLine | Queue two endpoints and a color for 001BE990. |
| 001BF6A0 | UI_QueueSolidRect | Queue opposite corners and a packed color for 001BE610. |
| 001BF730 | UI_QueueTexturedRect | Queue rectangle corners, texture wrapper, packed color and blend preset for 001BE650. |
| 001BF7D0 | UI_QueueUvRect | Queue corners and local UV endpoints with wrapper +2C and color +30. Replay remaps UVs in place. |
| 001BF8A0 | UI_QueueSolidQuad | Queue four XY pairs and a packed color for 001BE8E0. |
| 001BF960 | UI_QueueTexturedQuad | Queue four XY pairs, texture wrapper and color for 001BE930. |
| 001BFAA0 | UI_QueueProjectedCircle | Compose a camera transform and store the matrix and color in a 50h byte record for 001BEC70. |
| 001BE610 | UI_ReplaySolidRect | Reset the wrapper, enable blending, select preset zero and submit through 001C25F0. |
| 001BE650 | UI_ReplayTexturedRect | Apply or reset wrapper +1C, set color +20 and preset +24 and submit through 001C2700. |
| 001BE8E0 | UI_ReplaySolidQuad | Reset texture, enable blending and emit four XY pairs with color +2C. |
| 001BE930 | UI_ReplayTexturedQuad | Apply or reset wrapper +2C and draw four corners with color +30. |
| 001BE990 | UI_ReplayLine | Reset texture and forward two XY pairs with color +1C to 001C2C70. |
| 001BEC70 | UI_ReplayProjectedCircle | Transform 65 sine and cosine samples using the queued matrix and emit 64 connected line segments. |
| 001BFE00 | UI_QueueSolidRectBySize | Add width and height to the origin before queueing a solid rectangle. |
| 001BFE90 | UI_QueueTexturedRectBySize | Convert origin and extents to corners and retain the wrapper, color and blend preset. |
| 001BFF30 | UI_QueueUvRectBySize | Convert origin and extents to corners and forward the four local UV coordinates. |
| 001C00F0 | UI_QueueWorldPointRect | Project a point and queue a centered rectangle if projection returns zero. |
| 001C02D0 | UI_QueueWorldLine | Project two positions and queue an XY line only if both projections return zero. |
| 001C0330 | UI_QueueDebugWorldLine | Gate the projected line helper on 004B3170. |
| 001C03F0 | UI_QueueDebugProjectedCircle | Gate the projected circle helper on 004B3170. |
| 001C1610 | UI_QueueWorldVector | Queue a line from the origin to the calculated tip. If projection of the origin succeeds, queue a white square centered on that origin. |

## Coordinates and immediate draws

| Entry | Working name | Evidence |
| --- | --- | --- |
| 0006F220 | UI_FadePackedColor | Scale the high byte for fade below one and keep the low 24 bits. |
| 0006F270 | UI_SetTextShadowOffsets | Store 2 divided by screen width at 003ACCC4 and 4 divided by height at 003ACCC0. |
| 0006F3E0 | UI_ConvertRectToPixels | Convert authored coordinates to integer pixel bounds with a separate inset path for mode one. |
| 000701D0 | UI_SetAndQueueScissor | Flip the UI origin against 448, convert to pixels, apply the scissor now and queue it again. |
| 001AB170 | Camera_SetAndQueueScissor | Apply the camera rectangle at +25C immediately and append the same scissor to the overlay FIFO. |
| 0006FAC0 | UI_QueueImage | Transform authored coordinates, scale alpha if faded and queue a textured rectangle with a blend preset. |
| 0006FC10 | UI_QueueImageRegion | Transform authored extents and queue a texture region through 001BFF30. |
| 00070650 | UI_QueueRotatedSolidQuad | Rotate half extents about the center, transform all four corners and queue a solid quad. |
| 00070990 | UI_QueueRotatedImage | Rotate and transform the four corners, apply fade and queue the textured quad via 001C0010. |
| 00070D20 | UI_DrawTexturedRectNow | Select the wrapper, color and blend state and emit a fixed rectangle at 00070D65. |
| 00070D70 | UI_DrawUvRectNow | Remap local UVs through the wrapper subrectangle and issue four XY and UV vertices in mode 6 layout 14. |
| 00070FB0 | UI_DrawTexturedQuadNow | Bind or clear the wrapper and draw an arbitrary textured quad with culling disabled. |
| 00071020 | UI_DrawSolidPanelNow | Transform a solid UI rectangle, select blend preset zero and emit it directly. |
| 00071160 | UI_DrawImageNow | Map authored origin and size and draw a textured rectangle with alpha blending and culling disabled. |
| 00071290 | UI_DrawOrientedImageNow | Select a corner order or an axis-aligned rectangle and submit directly with faded color. |
| 000714D0 | UI_DrawImageRegionNow | Transform the authored rectangle and forward its local UV endpoints to 00070D70. |
| 00071760 | UI_DrawAdditiveImageNow | Transform the authored rectangle and select blend preset one before immediate submission. |
| 00068840 | UI_QueueDepthTestedPanel | Store the supplied value at object +AC and enqueue callback 00068830 with the object as argument. |
| 000668B0 | UI_DrawDepthTestedPanel | Callback body draws four XYZ, UV and color vertices with depth test on, depth writes off and color 80FFFFFF. |

## Text commands and script bindings

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001BE450 | UI_InitConsoleTextItem | Initialize a 28h byte text command with packed alignment and string pointer +20 for the console font. |
| 001BE4C0 | UI_InitTextItem | Store origin, requested scales, color, line spacing, font pointer +24, text pointer +28 and packed flags +2C. |
| 001BE540 | UI_InitCurrentStyleTextItem | Snapshot current font scales, color, spacing and alignment into a text command. |
| 001BE9C0 | UI_ReplayConsoleText | Set scale and alignment on font 004E10F4 and draw the queued text in white. |
| 001BEA40 | UI_ReplayText | Apply captured font state, draw text, then restore alignment, base color and spacing and reset scale and color control. |
| 001C0590 | UI_QueueFormattedText | Format and reserve the text first, then allocate a 30h byte command. Default flags to 300h when zero. |
| 001C06C0 | UI_QueueWorldText | Project the position and queue formatted text with adjusted scale. |
| 001C0850 | UI_QueueOutlinedWorldText | Share one formatted string across two offset commands and the center command. |
| 001C0B30 | UI_QueueCurrentStyleText | Format a string and capture the current style using 001BE540 before FIFO insertion. |
| 001C0D70 | UI_QueueDebugWorldText | Project when 004B3170 is set and queue console text using alignment 202h. |
| 0006F520 | UI_QueueAuthoredText | Transform authored positions and scale, apply fade to color and call 001C0590. |
| 00070240 | UI_QueueShadowedText | Queue offset and foreground text. Set 004BC2A8 only for the shadow pass. |
| 00070460 | UI_QueueShadowedTextAtUnitScale | Queue shadow then foreground with unit scale arguments to 001C0590. |
| 000718B0 | UI_DrawFormattedTextNow | Reserve text and call 001D1090 directly. Restore alignment and reset scale after drawing. |
| 00071B80 | UI_DrawShadowedTextNow | Toggle the font inline color mode around the immediate shadow and then draw the foreground. |
| 001C1EC0 | UI_RegisterScriptDrawCommands | Register Text2D, Text3D and Line3D script handlers. |
| 001C1340 | UI_ScriptText2D | Read script text, color and position and queue a text command with alignment 202h. |
| 001C1430 | UI_ScriptText3D | Read text, color and a 3D position and call the projected text helper. |
| 001C1A00 | UI_ScriptLine3D | Decode RGB and two world points for projected line submission. |

## Font loading and lifetime

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001CE970 | System_InitDisplayAndAssets | Initialize display and layouts, acquire permanent font sections, load sysinit.pak and initialize fonts, overlays and scene systems. |
| 001CF3B0 | Font_SetPermanentSections | Store metric and texture section addresses and byte lengths for the permanent font. |
| 001CF2C0 | Font_EnsurePermanentSlot | Allocate a 48h byte font for the selected permanent slot when empty and configure both scales to 0.62. |
| 001CF070 | Font_LoadCatalog | Read font.ptx and FontDef.tok for 18 slots at 004CA7F0 with stride 0C, skipping index 5. |
| 001CEFA0 | Font_ConfigureSlot | Set base scales, replace the slot name and apply the default text settings. |
| 001CEE50 | Font_ResetSlotStyle | Initialize alignment, scale, kerning flag, character and line spacing and white base color. |
| 001CED90 | Font_AcquireSlot | Reject index 5 and out of range slots, increment the slot count and ensure charset residency. |
| 001CEDF0 | Font_ReleaseSlot | Find the font in the slot array and detach its charset when the count reaches zero and the release flag allows it. |
| 001D17B0 | Font_InitInstance | Optionally acquire a shared charset, initialize scale and flags and normalize digit advances. |
| 001D1040 | Font_EnsureCharset | Load a missing charset and derive the inverse metric scale and kerning flag. |
| 001D0EC0 | Font_AcquireCharset | Search the list at 004CA9F4, increment the reference count at +20 on reuse or allocate and link a new charset. |
| 001D0660 | Font_LoadCharset | Select permanent memory or file input, parse glyphs and kerning, acquire texture pages and derive reciprocal dimensions. |
| 001D18D0 | Font_DetachCharset | Release the charset and clear the current font pointer if it references this instance. |
| 001D1860 | Font_ReleaseCharset | Decrement +20 and unlink from the charset cache at zero before destroying the data. |
| 001D1640 | Font_DestroyCharset | Free kerning and glyph arrays, release texture wrappers and release the stored name. |
| 001D14A0 | Font_LoadPromptTextures | Load four platform talk button wrappers and the skill point wrapper into 004CA8C8 through 004CA8D8. |

## Measurement and rendering

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001CF520 | Font_SetRunColor | Apply the requested low 24 bits only when flag 200h is set and preserve the base alpha in the active color. |
| 001CF540 | Font_SetIgnoreInlineColor | Clear flag 200h for a nonzero argument, otherwise enable inline color changes. |
| 001CF560 | Font_NormalizeDigitAdvances | Copy the advance of digit zero to digits identified by isdigit and clear each digit kerning count. |
| 001CF630 | Font_LookupKerning | Use the previous glyph range and compare current byte. The loop also checks index equal to count if earlier comparisons miss. |
| 001CF450 | Font_FindFallbackGlyph | For zero-width glyphs test the byte substitution table at 00358328 and case variants. |
| 001CFCE0 | Font_SetScale | Combine requested and base scales. Flag 400h selects fixed half dimensions 320 and 240 and controls UV padding. |
| 001CFFD0 | Font_MeasureText | Measure byte text with tags, advances, fallback, kerning, spacing and optional width limit. |
| 001D0340 | Font_FindTextFit | Pass the width limit into the text measurement walk and return its index result. |
| 001D0370 | Font_ComputeAlignment | Derive horizontal and vertical origins from measured text, alignment nibbles and baseline and return the drawable count. |
| 001D0440 | Font_GetAlignedBounds | Return alignment offsets and measured extent when the font has a glyph table. |
| 001D1090 | Font_DrawText | Measure and align a string, select filtering, render glyphs in mode 8 layout 1C and flush deferred prompt icons. |
| 001CFDF0 | Font_DrawGlyph | Resolve byte glyph or fallback, apply signed offsets, derive UVs and return the scaled advance even for a space. |
| 001CF800 | Font_EmitGlyphQuad | Write four consecutive XY, UV and packed color vertices and advance the batch by four. |
| 001CF5C0 | Font_FindPromptIcon | Compare nine prompt names with the lookup table at 00380618 and map recognized entries to one of five icons. |
| 001CFC80 | Font_GetPromptWidth | Return the prompt texture logical width, zero for a missing record or 16 for an invalid or unbound slot. |
| 001D0530 | Font_StagePrompt | Prepare a white prompt tint with the supplied alpha and pass position and scale to the deferred list. |
| 001CFA00 | Font_AppendPrompt | Store up to 16 prompt records of 18h bytes at 004CAA00 per text draw. |
| 001CFC50 | Font_FlushPrompts | Walk the pending prompt records after the glyph batch. |
| 001CFA60 | Font_DrawPrompt | Snap the origin to screen increments and emit one four-vertex mode 8 layout 1C batch for a prompt. |
| 001CF8E0 | Font_EmitPromptVertex | Write XY, UV and color using the selected layout offsets and quad corner table. |
| 001BD370 | Renderer_SetInlinePointFilters | Set the active stage minification and magnification filters to one and dirty changed stage state. |

## Safe area and overlays

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001EB7B0 | UI_InitConsoleFont | Acquire slot zero as the console font and initialize text metrics and controls. |
| 001EB200 | UI_RegisterTextControls | Register console text scale, spacing and title safety controls. |
| 001EB2C0 | UI_GetSafeArea | Select symmetric normalized bounds using the title safety setting. |
| 001CF6A0 | UI_IsRectInsideSafeArea | Compare a normalized rectangle with title safety bounds using strict lower and inclusive upper tests. |
| 001EB440 | UI_ClampRectToSafeArea | Clamp an integer screen rectangle origin against the selected title safety bounds. |
| 001EB510 | UI_DrawSafeAreaOutline | Emit eight line vertices in layout 18 for the title safety overlay. |
| 001EB6C0 | UI_UpdateConsoleMetrics | Update the optional safety outline and derive text rows and columns from console font metrics. |
| 000BF060 | UI_PlaceTalkBox | Convert authored coordinates to screen pixels, apply safe bounds and letterbox limits, then return to UI units. |
| 001EB880 | UI_DrawCaptionPanel | Draw a translucent panel and text at scale 0.8 in the queued caption callback. |
| 000FA860 | UI_DrawCredits | Lay out credits relative to screen width and height and queue formatted text. |
| 001839B0 | UI_IsLetterboxActive | Test the letterbox alpha, fill height and transition state. |
| 00183C20 | UI_DrawLetterboxAndFade | Issue direct clip-space bar rectangles and the fade rectangle after the overlay pass. |
| 001931A0 | UI_IsLoadingOverlayActive | Return the loading flag at 0049C2E8 tested before the frame-end viewport and letterbox sequence. |
| 00193200 | UI_DrawLoadingOverlay | Clear the frame, draw the background and three LOADING text passes, then submit the textured indicator. |
| 00193500 | UI_UpdateLoadingOverlay | Check the loading gate, timing and optional audio update before drawing and optionally presenting. |
| 00117CA0 | UI_UpdateAndQueueFxLayers | Zero argument updates FX and queues back unless 0038E460 is 7. Nonzero argument queues front only. |
| 001D5FA0 | Movie_RenderOverlayCallback | Advance movie display and captions when active. The missing movie path queues panels and text during replay. |
| 001D5CB0 | Movie_SetCaption | Store the caption at +15C and its associated scalar at +158. |
| 001D5F00 | Movie_DrawCaption | Draw the caption with font slot 3 in two passes, black offset then white foreground. |
| 001D6D30 | Movie_UpdateAndDrawFrame | Service audio and vertical blank, update video and submit a YUV quad through DrawVerticesUP when ready. |

## Console windows, loading tips and exceptional paths

| Entry | Working name | Evidence |
| --- | --- | --- |
| 001FA810 | UI_PresentDiscErrorLoop | If object +148 is set, loop over present, clear, slot 2 text and UI replay. Called from frame maintenance and a file read wait. |
| 001CF600 | Font_BindCharsetPage | Check a nonnegative page against charset +28 using JG, then bind a nonnull wrapper from +10. Console passes zero. |
| 001CFCB0 | Font_SetOverlayRenderState | Clear 004B3178, disable depth and culling, enable blending and set inline color to white. |
| 001E0240 | Console_DrawWindowList | Set viewport and overlay state, bind page zero if font 00481CE8 is set and traverse the list returned by 001DEF30. |
| 001DEF30 | Console_GetWindowList | Initialize the list at 004CECF0 once using flag 004CECF8 and return its address. |
| 001DEF60 | Console_DrawWindow | Render a panel and circular rows of color and character cells, then a blinking cursor. Submit a separate mode 8 batch per visible glyph. |
| 00182070 | Console_HandleKeyAndDraw | Process the key and console toggle, draw windows at 0018209D, update console state and jump to the unlit blend setup. |
| 0002FB00 | UI_DrawLoadingTip | When the loading tip and draw flag are active, render the portrait and two text runs directly using slot 2. |
| 000716E0 | UI_DrawFadedImageNow | Combine opacity with the shared fade and forward the packed color to 00071160. |
| 001CDC80 | UI_DrawDiagnosticGraph | If 004CA320 is set, submit colored quads and lines using layout 18 and draw a number with slot 2. Runtime caller unresolved. |
| 001CD160 | UI_EmitColoredXY | Write XY and packed color for the current layout, using the corner offsets in quad mode. Called by 001CDC80. |

## Additional instruction and entry bookmarks

These 16 addresses have notes only. Some are instruction sites within existing functions. Others have no separate function definition available through the bridge.

| Address | Evidence |
| --- | --- |
| 00068830 | Overlay callback calls 000668B0 for a depth tested panel then jumps to Renderer_SetUnlitBlendState. |
| 001BDFB0 | Replay viewport command via 001BDFC0 using arguments from +0C through +18. Vtable 00356C0C slot +04. |
| 001BDFD0 | Replay scissor command via 001BDFE0 using arguments from +0C through +18. Vtable 00356C14 slot +04. |
| 001BE6A0 | Replay the explicit UV image rectangle. Remap record +1C through +28 in place using the texture region before a mode 6 strip. |
| 001BEB50 | Replay a segmented circle from vtable 00356C04, deriving the angular step from radius and emitting lines. |
| 001C0340 | Queue a circle with three floats and a color using vtable 00356C04. Debug gate at 001C03D0. |
| 001C0490 | Text producer copies formatted bytes and calls 001BE540 at 001C0544 to capture the active font style. |
| 001C0C40 | Formatted text producer calls the explicit text constructor at 001C0D18. |
| 001C0E70 | Debug projection path builds a console text command at 001C0F72 and appends it at 001C0F81. |
| 001C0FA0 | Console text producer stores vtable 00356C1C at 001C1053. |
| 001C15C5 | Overlay dispatch calls slot +04 and reads the next pointer at 001C15C8 after the call. Watch callback appends during replay. |
| 001CCBB0 | Frame callback enqueued at 001CD3E5. Load movie object 004CAC18 and jump to 001D5FA0. |
| 001CF67D | Kerning search continues on a nonnegative counter after decrement. Compare visited row indices with the declared count and table end. |
| 001D11B2 | Text begins mode 8 layout 1C using four times the measured count. Compare actual 1818 words after glyph fallback and prompt deferral. |
| 001D12AD | Inline prompt lookup. Track recognized icon, advance, staged count and deferred draw after the glyph batch. |
| 001D1460 | Variadic formatter uses buffer 004CA8E0 and calls Font_DrawText at 001D148D. No direct caller confirmed. |
