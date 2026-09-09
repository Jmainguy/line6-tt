/* Single future EP0 callback target; NOT registered. Preserve all argument
 * registers, LR and SP. Exactly one admitted ingress handles each event. */
.syntax unified
.cpu cortex-m3
.thumb
.section .event_router,"ax",%progbits
.global tt_probe_event_router
.type tt_probe_event_router,%function
.thumb_func
tt_probe_event_router:
    cmp r1,#2
    blo 1f
    cmp r1,#3
    bhi 1f
    b.w tt_probe_completion_ingress_entry
1:
    b.w tt_probe_event_ingress_entry
.size tt_probe_event_router,.-tt_probe_event_router
