/* Offline ABI/linker probe only; never patched into a firmware image. */
.syntax unified
.cpu cortex-m3
.thumb
.section .probe_entry,"ax",%progbits
.global tt_extension_link_probe
.type tt_extension_link_probe,%function
.thumb_func
tt_extension_link_probe:
    /* Preserve LR and keep the public-interface stack eight-byte aligned. */
    push {r4, lr}
    bl tt_probe_prepare
    pop {r4, pc}
.size tt_extension_link_probe, .-tt_extension_link_probe
