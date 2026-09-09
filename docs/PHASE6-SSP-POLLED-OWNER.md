# Polled SSP ownership investigation

2026-08-30, offline inspection of pinned image 0 in the descriptor-mapped
Ghidra project. No device commands or peripheral reads/writes performed.

The generic polled transmit/receive functions `0x1000d988`/`0x1000d9c0`
have a single mapped calling function, `0x1000eaf4`. They wait on status
bits and then access the selected SSP data register. Both wait loops have
no timeout in the inspected implementations. Do not call them as diagnostic
read helpers: receive consumes data and transmit writes it.

`0x1000eaf4` obtains a record from `0x10000468 + index*0x4c`, using its
controller selector at offset 0x38. It transmits two 16-bit pieces of an
input word, reversing bits within each byte, then drains two received words.
The mapped caller `0x1000e794` first sends 0x180 four-byte words (1536 bytes),
then repeatedly reads 12-byte headers and sends type-dependent data counts.
Its switch handles record types 0..10, including a halfword-swap case,
delays, and a final readiness-pin polling sequence. This is a loader
transfer, not evidence of a converter-register interface.

Controller selection is resolved rather than inferred from generic-driver
cross-references: `0x1000e794` clears the 28-byte context at 0x1000870c,
making its index byte zero. `0x1000ea2c` accepts that index and initializes
the record at 0x10000468, loading its selector from table 0x14010088.
That table's first word is 1. Thus this traced loader path selects SSP1;
the generic driver's SSP0 references do not establish a separate codec bus.
Other computed or unmapped callers remain possible.

The loader structure is consistent with the independently analyzed SHARC
loader, but this inspection alone does not establish physical chip wiring,
ADC/DAC ownership, or register meanings. Next converter investigation should
follow DSP-side initialization/serial routing or converter chip markings;
do not repurpose this loader path for speculative codec commands.

Evidence under `evidence/derived/firmware/phase6/`:

- `ssp-polled-transfer.txt`: generic transfer functions and DMA setup.
- `ssp-polled-transfer-callers.txt`: 32-bit transfer wrapper.
- `ssp-polled-owner-callers.txt`: loader caller and record handling.
- `ssp-polled-owner-literal.txt`: wrapper record base 0x10000468.
- `ssp-loader-selection.txt`: selector/pin setup and select/deselect helpers.
- `ssp-loader-literals.txt`: loader context 0x1000870c and related literals.
- `ssp-loader-controller-selector.txt`: secondary-region table word equals 1.

The selector table lies in the image's secondary mapping, not a primary load
element. An initial primary-only lookup correctly found no matching element;
the value above was read from Ghidra's mapped secondary region instead.
These exports were produced read-only; function decompilation provides the
current static finding, not live execution or an exhaustive reference proof.
