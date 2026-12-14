# Device and resource lifetime

Static analysis of build 5558 default.xbe. Addresses, offsets, masks and attributes are hexadecimal. Counts are decimal unless prefixed. See [runtime tests RL01–RL07](RUNTIME_TESTS.md). Treat the header, its backing allocation and each GPU use as separate identities. The engine explicitly frees some registered storage, while the SDK can release a view header and retain the storage through its parent.

## Device transitions

| Path | Observed order |
|---|---|
| Create 002AE820 | Use static device 002C5670 via 002C5668, initialize +934 to one, then call 002B28E0. A negative result enters teardown at 002AE886, nulls the optional output, clears 0x924 words and clears the global pointer. |
| Reset 002A9290 | Drain GPU, poll pending flips, free framebuffers and recreate. A framebuffer initialization failure frees the partial set. A later mode setup failure returns separately. Success rebinds color/depth and clears mask 3. |
| Release 002A87E0 | Counts other than one decrement +934 and return it. One calls teardown at 002A87F4, clears the global, zeroes 0x924 words and returns zero. |
| Engine 00209D90 | Reset streams/textures then call 001EE3C0. A nonzero device count returns a reference-count error and skips three cleanup calls. Success continues to 001EE190. |

A scan for direct relative calls and jumps in .text found no incoming transfer to 00209D90 or 002A9290. The engine wrapper contains the call to 001EE3C0. Presence of these paths does not establish normal shutdown or reset behavior.

### Setup and teardown dependencies

002B28E0 allocates 96 bytes at +2478, with pointers +30, +2480 and +247C into that block. 002ABB00 allocates the ring (+24, attribute BC800000) and eight-byte records (+44, 64800000). The record mask +38 is one less than a power of two computed from (ring size − 1) divided by segment size. With the [engine settings](FRAMEBUFFERS.md) 180000/8000 this gives 48 segments and 64 records. The SDK defaults 80000/8000 apply only to zero settings. Either ring allocation can fail with 8007000E. 002ABBA0 checks both pointers independently.

After miniport setup, 002B2030 initializes push subchannels. Framebuffer creation and mode selection precede target binding at 002B2D17. 002B2140 then initializes ten transforms, render states 39 through A5 except 7E, 7F and 9A, sets 8F from depth presence, initializes four stages and resets screen offset.

Shared cleanup at 002B2DB0 proceeds in this order.

1. With an active cursor, drain, redirect the ring and wait until the low 28 bits of the read position agree with the base. Poll pending flips even if the cursor was absent.
2. 002B2210 stamps current target owners from +2C, drops internal references, clears bindings and releases framebuffer slots. For allocated blocks +1A7C and +1A74 it removes tiles 1 and 0 respectively before freeing. It also handles +1A78. Then 002ABBA0 frees ring storage.
3. Drop internal references at +79C, two banks of four pointers (+F78/+F88) and 16 stream entries at 002C7B08 with stride C. Test 78FFFF after each decrement. Free non-null entries in the 64-slot array at +7D0 and allocations +2478 and +7A0.
4. If +1C18 exists, disable interrupts at register offset 140 and enter 002B548A. This calls 002B53C8 for eight tiles, drains pending work, restores saved registers, unregisters shutdown notification and disconnects the interrupt. Finally clear 48 stream words at 002C7B00. The tile helper also matches RXDK DestroyTile. Exact hardware timing remains open.

## Engine storage

The following paths can use supplied storage or XPhysicalAlloc with alignment 1000 and flags 404. Register at 002AE5A0 adds the supplied base to Data (+4) and masks to 0FFFFFFF unless Common & 70000 equals 20000. Capture the original offset before registration. A second registration would add the base again.

| Setup | Register | Accounting at 0020AA50 | Known release |
|---|---|---|---|
| 002154A0 vertex | 002154EC | 0 adds to 0050B2FC | XRND loop 00219BE0, also helper 00215690, mode 3 |
| 00215510 texture | 00215586 | 1 adds to 0050B304 | 00215650 and physical branch of 001EC120, mode 4 |
| 002155B0 candidate texture | 00215626 | 2 adds to 0050B308 | Mode 5 subtracts from this counter. Caller unresolved. |

00215510 passes the format argument to XGSetTextureHeader. Its existing YUY2 name is insufficient to classify all four callers (001D6C60, 001EC38B, 001EC74F, 001EE529). 002155B0 repeats the setup through a return at 0021563F. 00215490 is a separate tail jump to Register. No direct .text transfer to 002155B0, 00215490 or 00215690 was found. Keep these as reachability questions.

Accounting adds page-rounded bytes and subtracts XPhysicalSize. Mode 0 separately accumulates slack at 0050B300. Modes 2 and 5 pass different tag values (82 and 83) to their respective helpers. Check actual helper effects before using tags for ownership.

- 001D61AB tail-jumps to 001D6AD0, which releases two non-null slots at +E0/+E4 through 00215650 and clears them. This helper and 00215690 reset bindings before waiting. The [XRND loop](GEOMETRY_BUFFERS.md) resets once before walking buffers.
- 001EC120 checks +8C bit 20 and +1C bit 200. With +8C bit 8 and Data other than FFFFFFFF, it waits on the embedded resource +74 **before** resetting bindings. Otherwise the nonphysical branch can release +90. The common cleanup sets +8C bit 200. Physical frees above use Data OR 80000000. Trace supplied storage independently to establish who owns it.

## Public references, internal references and locks

002AE050 resolves a level through 002B3540. 002B0FC0 allocates a 24-byte surface header with Common 01050001, masked Data, zero timestamp, adjusted Format/Size and retained parent +14. Public count occupies FFFF. Internal references use 780000 in steps of 80000. Public zero-to-one and one-to-zero surface transitions propagate to the parent at 002AE3D0/002AE410. The corresponding internal transitions run through 002AE390/002AE790. A public release can return zero while an internal reference keeps the resource alive.

002AE5D0 jumps to 002AC390. Without a device it returns immediately. 002AE350 checks internal references on the resource and any surface parent. A positive result selects device time +2C and wait mode 2. Otherwise a parented surface uses its parent's timestamp, other resources their own +8. Nonzero time selects mode 10 hex. See [GPU progress](PUSH_BUFFERS.md) for the wait itself.

002AE0A0 forwards face zero to 002B37C0. Flag 20 skips the wait. After mip resolution, flag 40 ORs F0000000 into the CPU address. A rectangle adds top × pitch plus ((left × (format metadata & 3C)) shifted right three). The [vertex lock](GEOMETRY_BUFFERS.md) uses different flags.

002AE2B0 branches on type and Common bit 31. It skips the resource wait only for type 50000 with that bit clear. 002AE1B0 removes matching private-data nodes from 002C7E18 and invokes virtual slot 8 for flagged objects. The header free uses 24800000. The optional data free uses A1800000.

| Type | Data passed to free |
|---|---|
| 50000 | Data OR 80000000 only with bit 31 set |
| 20000 | Unmodified Data only with bit 31 clear |
| 10000 or 60000 | No separate data free |
| Remaining types | Data OR 80000000 |

## PC comparison and reproduction

src/d3d_resources.cpp uses host pointers, adds the base directly, drains before LockRect and marks the texture dirty. The returned pointer includes the level offset. Rectangle origin and flags do not enter that calculation. Release limits destruction to headers tracked by g_owned. Device Release and BlockUntilNotBusy are stubs in src/d3d_stubs.cpp. Correlate actual CPU writes, queue drains and allocation reuse before judging visible impact.

Run `python -B tools/audit_resource_lifetime.py ../Protius/default.xbe` from the repository root. The build hash guard precedes checks of 107 calls, three jumps and 46 immediate operands. Local output is build/graphics-audit/resource_lifetime.csv. Control flow, absence of direct callers and lifetime interpretation are separate manual findings. Indirect calls and actual use remain open.
