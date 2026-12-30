// SPDX-License-Identifier: BSD-2-Clause-Patent
// ABL arm64 Image, Fuxi mailbox ABI plus NX769J Android return state.
.text
.global _Head
_Head:
  adr x1, _Payload
  b _Start
  .quad 0, IMAGE_BYTES, 0xa, 0, 0, 0
  .ascii "ARM\x64"
  .long 0
_Start:
  ldr x5, =0xa8001000
  sub x6, x1, x5
  cbz x6, 1f
  cmp x6, #0x80000
  b.ne _Reject
1:
  mrs x18, CurrentEL
  cmp x18, #4
  b.eq 2f
  cmp x18, #8
  b.ne _Reject
  mrs x19, sctlr_el2
  b 3f
2:
  mrs x19, sctlr_el1
3:
  mov x2, #5
  tst x19, x2
  b.ne _Reject
  // Live ABL FDT must follow the complete source, including Android.
  sub x3, x1, #4096
  ldr x4, =IMAGE_BYTES
  add x4, x3, x4
  cmp x0, x4
  b.lo _Reject
  tst x0, #7
  b.ne _Reject
  ldr x2, =0xb8000000
  sub x7, x2, #40
  cmp x0, x7
  b.hi _Reject
  ldr w7, [x0]
  rev w7, w7
  ldr w8, =0xd00dfeed
  cmp w7, w8
  b.ne _Reject
  ldr w7, [x0,#4]
  rev w7, w7
  cmp x7, #40
  b.lo _Reject
  cmp x7, #0x200000
  b.hi _Reject
  add x7, x0, x7
  cmp x7, x2
  b.hi _Reject
  cbz x6, _Check
  // Some ABL configurations offset the entire image by 512 KiB.
  // Normalize from a detached loop, never overwrite running instructions.
  adr x7, _Move
  adr x8, _MoveEnd
  ldr x9, =0xa7100000
  mov x10, x9
4:
  ldr w11, [x7], #4
  str w11, [x10], #4
  cmp x7, x8
  b.lo 4b
  dsb sy
  ic iallu
  dsb sy
  isb
  sub x10, x3, x6
  mov x11, x10
  br x9
_Move:
5:
  ldp x12, x13, [x3], #16
  stp x12, x13, [x10], #16
  cmp x3, x4
  b.lo 5b
  dsb sy
  ic iallu
  dsb sy
  isb
  br x11
_MoveEnd:
_Check:
  mov x7, x1
  add x8, x1, #0x300000
  ldr w9, =0x811c9dc5
  ldr w10, =0x01000193
6:
  ldrb w11, [x7], #1
  eor w9, w9, w11
  mul w9, w9, w10
  cmp x7, x8
  b.lo 6b
  ldr w11, =FD_CHECKSUM
  cmp w9, w11
  b.ne _Reject
  ldr x9, [x8]
  ldr x10, =0x315441464e584e55
  cmp x9, x10
  b.ne _Reject
  ldr x9, [x8,#8]
  mov x10, #0x8000000
  cmp x9, x10
  b.ne _Reject
  ldr w9, [x8,#16]
  cmp w9, #0x100000
  b.ne _Reject
  ldr w9, [x8,#20]
  cmp w9, #128
  b.ne _Reject
  add x10, x8, #24
  mov x13, #1048
  ldr x14, =PACKED_BYTES
7:
  ldp w15, w16, [x10], #8
  cmp x15, x13
  b.ne _Reject
  cmp x16, #8
  b.lo _Reject
  add x13, x15, x16
  add x13, x13, #7
  and x13, x13, #-8
  cmp x13, x14
  b.hi _Reject
  subs w9, w9, #1
  b.ne 7b
  add x13, x13, #4095
  and x13, x13, #-4096
  cmp x13, x14
  b.ne _Reject
  ldr x12, =0xa70ff000
  ldr x15, =0x314b44524e584e55
  ldr w16, =ANDROID_CRC
  stp x15, x8, [x12]
  stp x14, x18, [x12,#16]
  stp x19, x16, [x12,#32]
  dc cvac, x12
  dsb sy
  ic iallu
  dsb sy
  isb
  br x5
_Reject:
  ldr w0, =0x84000009
  smc #0
8: wfe
  b 8b
.ltorg
.org 4096
_Payload:
