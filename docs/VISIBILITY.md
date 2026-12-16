# Equipment, culling and submesh visibility

Static findings for the original Xbox build 5558. Addresses and structure offsets are hexadecimal. The names below are working labels in default.xbe. Runtime coverage remains open in [VI01 through VI07](RUNTIME_TESTS.md).

## From parent pose to child draw

The [actor appearance audit](APPEARANCE.md) traces the upstream item masks, named parent exclusions and the two model constructors used for attachments.

At 0001CA7F the parent goes through 001A5990. A separate gated call at 0001CAA3 walks the equipment list at +7C with controller +8C. A parent draw alone cannot establish which children drew. There are four more direct list calls in the audit.

With +37 set, 0004F840 polls readiness before resolving names. The per-record state byte +15 reaches 2 on completion. The signed mount index +16 gates both branches of 000541D0. A negative value skips the record. Flag 0x04 preserves the mount matrix. Bits 0x01 and 0x02 suppress drawing after the optional matrix update.

* Rigid pointer +10 uses the joint pose times parent world at 0005420B. The instance receives its matrix at +08, then world and scale are published through 001BC920 and 001BC7B0. After sphere rejection, the surviving path clears model +34, copies instance +1C into model +38 and calls 001FBF10.
* Child controller +18 has a separate path. The signed map at record +1C starts at -1 per joint. Resolution uses child joint names at +B4. For matched slots 0005429E copies the mapped current pose from parent +3C into child +3C. At 000542C3 the child inverse bind from +30 times the mapped pose goes transposed into child +38. Unmatched slots skip these writes. Parent world at +40 passes to the child before 0005431F dispatches 001A5990. Test the retained contents of unmatched slots across reuse.

A replacement asset needs its mount name, joint names, inverse binds and local bounds. Joint numbers alone do not establish the parent mapping. See [skinning](SKINNING.md) for the downstream palette.

## Visibility gates

001A5990 checks controller +50 bit 0x10 and model readiness. 001A5820 transforms either a cull joint translation or local center model +40 to world center model +50. Controller +50 bit 0x40 can suppress submission following the earlier pose test at 001A8328.

001A40D0 evaluates two triples of planes from camera +1C0 and +200. With radius r, any distance below -r returns outside (1), all above r return inside (0), and the remaining cases return intersecting (-1), including tangency. The draw path stores this at controller +54. Flag 0x01 allows the virtual +30 callback at 001A5A45 even when outside. Check +54 again after the callback. Routing requires a value other than 1 and uses controller +58 as model +38. Rigid instances use a binary test at 001E6990 with radius model +4C.

## Distance and exclusions

Startup 0006DD33 loads the threshold sets. Model preparation looks up the lodset property or default at 001E46B5. At 001FC151 the distance from camera +170 to model +50 is divided by camera +270. With a valid set at model +74, 001E4170 keeps previous level i at +A0 until distance drops below 0.9 times threshold i-1 or exceeds 1.1 times threshold i. Negative indices use zero and high indices use the last threshold. On exit it searches the original intervals from far to near, including the lower bound. The result clamps to [0, model +78]. A null set leaves the level alone. Global 004F89E4 enables a clamped override from 004F89E8.

The local archive has four sets, default, titan, large and stretched. For the first default threshold of 4, moving away from level 0 should switch above about 4.4, returning from level 1 below about 3.6. A single still frame cannot distinguish these histories.

001DA8A0 consumes a bit only when the STYP type intersects the requested mask. It returns the first matching SELS name. 001DAA50 builds nine slots from set_LOD suffixes 0 through 8, checks gaps and XORs each slot with the union of LOD bits. For key 4D783347 the suffix order is 0,4,3,2,1 and the respective bits are 1,2,4,8,16 in decimal. Preserve the association when editing or reordering sets.

```text
001FC314  excluded = model[+38] OR model[+7C + 4 * level]
001EF5BA  skip if (submesh[+30] AND excluded) != 0
```

Animation events 3 and 4 set and clear named exclusions at +58 in 001A1F80. The reverse handler 001A2110 clears and sets bits at resolved instance +1C. Keep these distinct when logging.

## Archive checks

The [Protius comparison](PROTIUS_MESH.md) independently rebuilt the exclusion lists and matched every XRND version 1 prefix in the archive. The handler at 001BC580 advances past those words. The value match alone does not show a runtime read of the table.

```powershell
python -B tools/audit_visibility.py ../Protius/default.xbe --bec ../Protius/gladius.bec
```

Omit --bec for instruction checks alone. The script verifies the executable hash, 62 calls, one tail jump, 12 operands, three constants and the prefix. Its archive checks assume the observed contiguous, unique numeric suffixes. The local visibility_masks.csv joins material_pairs.csv by key, chunk and submesh byte offset. Eligible levels ignore dynamic masks and culling. Level 0 represents the single unfiltered case without LOD sets.

All 83,280 rows matched the material audit by key, chunk and offset. All mask bits were defined. Of 1,832 XRND chunks, 1,393 without SKEL and 214 with SKEL lacked named LOD sets. The other 225 had five levels (193), four (29) or one (3).

| Submesh class | No other bits | Additional visibility bits |
|---|---:|---:|
| No named LOD sets | 72,288 | 288 |
| Named levels, no LOD bit | 24 | 38 |
| Exactly one LOD bit | 7,902 | 2,740 |

No submesh used multiple LOD bits. The 62 level-independent rows on LOD models remain eligible at every level. Grouping solely by level would lose them.

### Mixed selection types

STYP counts were 1,724 type 1, 91 type 4, 789 type 8 and five type 9. [xchar.py](../tools/xchar.py) filters for equality with 1. Type 9 participates in both the 1 and 8 masks. Omitting it can shift subsequent names. The CSV exact_filter_difference column marks used bits whose name changes or disappears under that filter.

| Key | Omitted face selection | Submeshes using affected bits |
|---|---|---:|
| 2DDAC93C | Front and eyes | 82 |
| 3C980FC3 | Front | 76 |
| 8504A35C | Eyes | 63 |
| 18AEEF11 | Front | 62 |

These 283 rows measure differences in bit interpretation. Visible effects depend on which names and masks the consuming path uses. The converter remains unchanged.

## Ghidra function index

| Entry | Working name | Evidence |
|---|---|---|
| 0004F840 | Renderer_PrepareEquipmentBindings | When +37 is set, require readiness of the list at +7C before resolving mounts against controller +8C. |
| 00053520 | Renderer_ComposeEquipmentSkinMatrix | Multiply child joint inverse bind by mapped parent current pose and store transposed 4x4 matrix into child skin buffer. Called at 000542C3. |
| 00053770 | Renderer_FinalizeEquipmentRecord | Allocate signed 16-bit joint map +1C for a child skeleton and initialize to -1. Set state +15 to 2 on success. |
| 000537F0 | Renderer_PollEquipmentRecord | State +15 transitions through 0 and 1 after child and rigid resource checks. Finalize via 00053770. State 2 returns success. |
| 00053A20 | Renderer_CheckEquipmentListReady | Walk list via +0 and stop at first unready record. Empty list returns success. |
| 00053A50 | Renderer_ResolveEquipmentJoints | Resolve mount name to signed +16. Match each child skeleton joint name at +B4 to a parent controller joint and fill +1C mapping on hits. |
| 00053D60 | Renderer_QueryMountTransform | Initialize identity, find named mount or look up controller joint, then multiply current joint pose by world transform. Separate from draw loop. |
| 000541D0 | Renderer_DrawEquipmentRecord | Require signed mount index >= 0. Flag 4 preserves matrix, flags 1 or 2 suppress child draws. Rigid +10 uses mount transform. Skinned +18 maps parent joints and inherits world before dispatch. |
| 00054330 | Renderer_DrawEquipmentList | Traverse the equipment list via +0, calling 000541D0 for each record with the parent controller. |
| 001A1F80 | Animation_ApplyTrackEvent | Dispatch event type +8. Types 3 and 4 look up selection type 1 and respectively set or clear exclusion bits at target +58. Other cases include script work. |
| 001A2110 | Animation_ReverseTrackEvent | Handle event transitions through 0049C420. Types 3 and 4 clear or set the named bit at resolved instance +1C respectively. |
| 001A40D0 | Renderer_EvaluateFrustumPlanes | Evaluate six signed plane equations for a point from camera blocks +1C0 and +200. Return two triples to sphere classification. |
| 001A4240 | Renderer_ClassifySphereAgainstFrustum | Return 1 outside if any distance below negative radius, 0 inside if all exceed positive radius, otherwise -1 for intersection. Used by pose update and draw. |
| 001A5820 | Renderer_UpdateAnimatedCullCenter | Transform cull joint translation from controller +3C by +40 world matrix. Without a valid cull joint use model +40 local center. Store model +50 world center. |
| 001BC7B0 | Renderer_SetObjectScale | Copy three scale factors to 004E2244 through 004E224C. Transformed batch reads context +754 through +75C. |
| 001BC920 | Renderer_SetObjectWorldMatrix | Copy 16 words into 004E1BF0, set 004E27ED and dirty bit 1 at 004E2898. |
| 001DA8A0 | Renderer_FindSelectionBit | Advance the bit only for STYP records intersecting the requested type mask. Compare the indexed SELS name and return the first match or zero. |
| 001DAA50 | Renderer_BuildLodExclusionMasks | Read visibility sets named set_LOD with suffix 0 through 8, check gaps and XOR each slot with the union. Store nine exclusion masks from model +7C. |
| 001E4170 | Renderer_UpdateModelLod | Compare scaled distance against 0.9 times previous and 1.1 times current thresholds. On exit from band recompute level. Override uses 004F89E4 and 004F89E8. Clamp to model +78. |
| 001E47C0 | Renderer_PollModelPreparation | Check load flags and texture readiness, populate texture table, call Renderer_PrepareModelGeometry and mark +A4 bit 80 on completion. |
| 001E4B40 | Renderer_EnsureModelReady | Return success if +A4 low byte already has bit 80. Otherwise poll preparation via 001E47C0. |
| 001E6990 | Renderer_IsSphereOutsideFrustum | Binary six-plane rejection. Return 1 if any signed distance is below negative radius, otherwise 0. |
| 001E6CB0 | Renderer_CullRigidInstance | Transform local center via 004E1BF0 and call 001E6990 with model +4C radius. Return zero if geometry is absent. |
| 001E6E90 | Renderer_SubmitRigidInstance | After sphere rejection, use the model at instance +18. Copy instance +1C to model +38, clear model +34 and route the surviving batches. |
| 001E81A0 | Renderer_CreateLodSet | Allocate count times four bytes for thresholds at +C. Store count +10 and append to list 004CF4B4 through 004CF4B8. |
| 001E8250 | Renderer_ReleaseLodSetStorage | Free thresholds and unlink node from LOD set list. Called by configuration loader cleanup. |
| 001E8330 | Renderer_SearchLodSetList | Walk next pointers and compare each +8 name. Return matching node or null. |
| 001E8370 | Renderer_FindLodSet | Look up a non-null set name from list head 004CF4B4. Used at 001E46B5. |
| 001E8390 | Renderer_LoadLodSets | Parse named LOD sets, cap threshold count at nine and populate float array +C. Called from game startup at 0006DD33. |
