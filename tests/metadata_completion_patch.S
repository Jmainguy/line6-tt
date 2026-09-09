/* Offline stock-site patch and near veneer. No image installer uses this.
 * Replaces movs r1,#3; mov r0,r4 at 10012f1c. The route reproduces those
 * instructions only on legacy callback dispatch; it resumes at 10012f22.
 */
.syntax unified
.thumb
.section .completion_patch,"ax",%progbits
.global tt_metadata_completion_patch
.thumb_func
tt_metadata_completion_patch:
    b.w tt_metadata_completion_veneer
.section .completion_veneer,"ax",%progbits
.balign 4
.global tt_metadata_completion_veneer
.thumb_func
tt_metadata_completion_veneer:
    ldr.w pc,[pc,#0]
    .word tt_metadata_completion_route
