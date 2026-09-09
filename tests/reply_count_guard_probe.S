/* Offline interception candidate. Preserve stock stream consumption, but
 * report malformed owned scalar counts as -41 rather than a valid scalar.
 * Requires the existing globally partitioned high-ID ownership gate.
 * Entry: r2=nonnegative raw count, r3=id, r4=normalized record.
 */
.syntax unified
.cpu cortex-m3
.thumb
#ifdef TT_COMBINED_COUNT_GUARD
.section .reply_count_patch,"ax",%progbits
#else
.section .patch,"ax",%progbits
#endif
    b.w tt_reply_count_guard
#ifdef TT_COMBINED_COUNT_GUARD
.section .reply_count_guard,"ax",%progbits
#else
.section .guard,"ax",%progbits
#endif
.global tt_reply_count_guard
.type tt_reply_count_guard,%function
.thumb_func
tt_reply_count_guard:
    push {r0,r1}
    mov r0,r2
    lsls r2,r2,#2
    str r2,[r4,#4]
    cmp r3,#0
    bpl .Ldone
    cmn r3,#1
    beq .Ldone
    cmp r0,#1
    beq .Ldone
    mvn r1,#40
    str r1,[r4,#4]
.Ldone:
    pop {r0,r1}
    b.w tt_reply_count_resume
.size tt_reply_count_guard,.-tt_reply_count_guard
