# Actual TT bootloader mapping and descriptor loop

Source is the acquired TT U6 SHA
`eba40153ced5b03790c3f2d1bf67998c59be2306b84b5b9ce1d0b6786ccc17f5`,
not the comparative AMPLIFi 75 dump. `tools/tt_bootloader_map.py` refuses other
bytes and prints a mapping report without device access or file output.

## Startup relocation

Reset vector word is 00000115. At dump offset 114, startup disables IRQs,
sets CONTROL=0, initializes VTOR/MSP, then loads copy operands from literals:

- destination 100007b8 (literal at 1a0);
- destination end 100018e0 (1a4);
- source 14001be8 (1a8), mapped U6 offset 1be8.

The byte-copy loop at 162..172 copies exactly the end-minus-start count:
4392 bytes, flash offsets 1be8..2d10 to RAM 100007b8..100018e0.
Startup later sets CONTROL=2 and loads PC with 10000d79 (literal at 198).
Thus the actual main bootloader entry is 10000d78 in the relocated image.
The mapping is derived from these instructions, not a guessed contiguous
base for all boot-prefix bytes. Low-address boot alias behavior remains a
separate hardware mapping question; no new boot code is being installed.

## Primary descriptor loading

After image validation, 10000f1c calls 10000ccc, passing the stream and header.
On success, 10000f24..10000f2a passes header words +14/+18/+1c to 10001870.
That final transfer helper and complete image-selection path still need tracing.

At 10000cd0 the primary loader reads header+10 for descriptor count. It starts
at descriptor offset 34. With flags bit0 at header+20 clear (as in stock TT),
it seeks the descriptor, reads 12 bytes, and obtains length/destination/next
offset. Stream reads request 128-byte chunks; the destination copy receives
min(remaining,128) at 10000d2e..10000d38, then the destination advances by that
amount. At 10000d5e..10000d6e it takes the descriptor's next offset, reloads
header count, increments the index and loops while count exceeds index.

**The TT loop is not hard-coded to three descriptors.** This now has direct
TT byte evidence rather than related-device inference. It does not prove a
fourth segment is safe: destination ownership, source bounds, byte-tail copy,
header validation, loader-time memory setup and actual execution remain gates.
The transformed/encrypted branch calls 10000c20 and is not covered here.

Three tests pass in 0.11s, pinning startup relocation, count/next/chunk/flag
instructions, mapping bounds and acquisition hash. They do not emulate the
copy loop. Next: execute that real TT loop with modeled stream methods and
real copy routine, then use the resulting constraints to assess an additional
RAM segment versus U6 programming. No device command or firmware change in
this analysis step.

## Actual descriptor loop and copy execution

`tests/test_tt_bootloader_copy_execution.py` now loads the hash-pinned TT's
relocated code into Unicorn and calls 10000ccc. The real destination copy
routine at 10001558 executes; only stream read/seek methods are modeled.
Synthetic destinations lie in mapped test RAM and are NOT proposed hardware
allocations. No boot-selection, header validation or encrypted path is modeled.

Successful cases use zero, one, three, four and five descriptors, with lengths
including zero, 1, 2, 3, 4, 127, 128, 129, 255 and 257. Exact destination
bytes and surrounding sentinels match; all guest writes remain within the
declared destinations or bounded stack, and SP restores on return. Four and
five segments therefore execute through the actual loop, rather than an
arithmetic reimplementation of it.

Important source constraint: each nonempty chunk requests a full 128-byte
stream read, including a short last chunk. Only the destination copy uses
min(remaining,128). Future packagers must retain enough readable source bytes
past the final logical element; byte-exact writes do not establish byte-exact
source reads. Source methods' actual short-read semantics remain to trace.

An injected read failure on the second descriptor returns -7 immediately,
does not visit later descriptors, and leaves the already-copied first element
in place. This routine provides no transactional rollback. That is an emulator
observation with modeled stream failure, not physical boot-failure acceptance.

Six execution cases plus three mapping tests pass: **9 tests in 0.16s**.
The next constraints are source-stream semantics, header admission, final
transfer, and destination/loader overlap—not whether the loop supports a fourth
descriptor. No TT command, memory write or new installation occurred.

## Header admission and final handoff: actual TT execution

`tests/test_tt_bootloader_validation_execution.py` executes validator
10000fb8 and its actual CRC routines with a modeled stream reader, the
acquired U6 mapped at 14000000, and the proven relocated boot code in RAM.
The stock decoded image first passes the independent image CRC validator.
The tests then establish:

- Stock validates; changing only the header descriptor count to four or five
  also validates. This does NOT turn its unchanged three-descriptor body into
  a valid four/five-descriptor image: the admission routine does not walk it.
- Altered magic, format version, primary body/CRC, or secondary CRC is rejected
  with valid=0, return=0. A modeled transport failure returns -7, valid=0.
- Stream reads cover exactly primary_end (17e08 bytes including the header).
  Corrupting the stream's secondary tail does not affect admission; corrupting
  the mapped physical secondary at 14010000 rejects the otherwise-valid image.
  Thus replacing SD secondary bytes alone cannot satisfy a new secondary CRC.

The validator checks primary_end <=400000 and secondary length <=40000.
Its observed primary subtraction at 10001026 has no preceding lower-bound
check against 34; malformed short lengths are not admitted by our packager
and are not exercised here. These tests do not model source short-read behavior,
encrypted loading, startup/image selection, or destination ownership.

The final veneer 10001870 jumps to actual U6 function 14000248. This helper
disables IRQs, requires a signed R2 >24, and otherwise loops at 1400027a.
For accepted input it overwrites 24 bytes at R1: three pointers to the following
three words, then the word at 14000240, pointer 14000244, and word at 10001554.
It puts 3 in R0, moves the supplied entry to R1, and transfers to that entry.
No stack or vector-table reinitialization occurs within this helper. Tests
execute the real instructions for lengths 24, 25 and stock 8edc, verifying
exact writes, surrounding sentinels, IRQ masking, unchanged SP, and target PC.
The strings/values represented by these three arguments are not named here.

Combined acquired-loader suites: **22 passed in 6.73s**. No physical firmware
change or new USB command was performed. Next: establish stock destination
and startup ownership, including these overwritten 24 bytes, and source-reader
semantics before building an actual additional-segment candidate. Admission,
copy and handoff tests separately prove their bounded behavior, not whole-boot
acceptance or permission to allocate spare-looking memory.

## Actual buffered SD stream behavior

The constructor reached through veneer 10001850 is 14000484. It installs
vtable 14001718: read 140002e5, write 14000371, seek 140003fd, flush
140002c5 (Thumb pointers). With a supplied buffer and exponent zero it uses
one 512-byte sector; the base/current block fields are at object+4/+10,
buffer +8, sector count +0c, cursor +14, dirty flag +18.

`tests/test_tt_bootloader_stream_execution.py` executes the actual constructor,
absolute seek, reader and memcpy (including its relocated RAM destination).
Only SD block read 14000f34 is modeled; entering SD write 14001118 fails the
test. A first harness failure exposed a missing RAM relocation for memcpy;
the harness now loads exactly the same proven relocation as the other suites.

Nine cases pass in 0.13s, covering zero-length reads, 128-byte reads on both
sides of sector boundaries, a multi-sector 700-byte read, and SD read failure.
The reader returns the requested byte count on success, not zero. It has no
logical image-end input/check on this traced path: full 128-byte source reads
can include bytes following an element or primary body, while the descriptor
loader copies only the logical destination length.

**An exact buffer-end read eagerly fetches the next physical sector**, even
when it has already copied all requested bytes. An injected next-sector failure
therefore returns -7 with all requested destination bytes already modified.
The error is not rollback. Packaging must account for readable physical sectors
including that eager fetch; merely ending a logical payload exactly at a sector
boundary does not eliminate the following read. This finding does not authorize
overwriting adjacent sectors or relaxing slot bounds.

Remaining integration proof: connect these actual stream methods to validation
and descriptor loading for a real candidate, establish destination ownership
and startup survival, and verify the complete physical read footprint fits the
existing slot. No SD/U6 write or TT command was performed in these tests.

## Composed primary-extension loading

The stream suite now connects actual constructor/read/seek, validator/CRC,
descriptor loader and memcpy in one emulator instance. Only physical SD block
I/O is modeled. Stock and existing in-memory third-element extensions of 1,
268 and the full 8028-byte AHB-tail geometry all validate and load byte-exactly.
Every element's surrounding sentinels remain unchanged. The actual reader's
physical sector requests remain within the decoded image extent: the unchanged
secondary body supplies readable bytes after the primary end.

This retires the actual-TT loader-delivery unknown for that existing extension
geometry. A fourth descriptor is not necessary for the first AHB tail; the
third can grow. It does not establish runtime ownership, instruction permission,
startup survival, enclosing TMF/active-slot packaging, or a fully integrated
feature candidate. Emulator-only pages back sentinels immediately outside RAM
boundaries; they are not claims that those addresses exist on hardware.

The RAM inventory was rechecked: 200020a4..20004000 has 8028 candidate bytes
after known objects, subject to the computed-owner assumptions documented in
PHASE6-ADDITIONAL-MEMORY.md. 2000dc00..20010000 remains excluded because stock
updater scratch can use it; 20004000..2000c000 is not LPC1820 RAM. None was
declared free by this loader test. Stream/composed suite: **13 passed in 5.15s**.
No candidate or hardware state was changed.

## Early startup survives composed loading

The same four stock/extension cases now continue through the real flash handoff
14000248 and stock entry 10009014, stopping at task constructor 100094c8.
All first-AHB and second-local-bank bytes remain identical to their post-load
state, including the complete 8028-byte extension case. Actual guest stores
are checked individually: low RAM through 10008edc, the three argument-save
words, the initial guard, VTOR at e000ed08, and the literal-selected register
at e000ed20. The zero area becomes all zero, the 512-byte guard all FF, and
VTOR becomes 10008f00. This is execution evidence beyond interval arithmetic.

The harness initially assumed the second system register was e000ed10; its
write assertion caught the actual e000ed20 access. Rechecking the literal at
10009130 confirmed e000ed20, and the assertion now names that exact address.
No firmware bytes were changed to accommodate the test.

The stop deliberately precedes task construction, scheduler entry and device
initialization: those later paths can still establish runtime owners. Unicorn
memory mapping also does not prove physical instruction permission or MPU
configuration. The composed/stream suite remains **13 cases, passing in 5.44s**.
Next ownership work must follow task/device initialization rather than repeat
the now-executed early BSS-clear and guard loops. No device access occurred.

## Task constructor and initial dispatch executed

The composed cases now resume at 100094c8, execute the real task constructor,
context-frame builder 10009222 and mask helpers, then return through startup's
initial context restore to **10080218**. The target is derived from literal
1000913c (Thumb 10080219), not selected to avoid an initialization path.
All first-AHB and second-local-bank bytes still equal their post-load contents.
Every observed store is confined to low initialized RAM, the initial stack/
guard reservation, scheduler result 10009150, or SysTick registers e000e010/
e000e014. No constructor or context-switch helper was stubbed.

The emulated system registers do not deliver asynchronous SysTick interrupts.
This proves one actual initialization/first-dispatch path, not runtime task
scheduling, peripheral effects, MPU permissions or audio stability. The next
real task immediately enters board/storage initialization (calls 100800e0,
1000d3fc, 1000d74c), then storage calls with retry loops; simulating successful
peripheral replies there without a justified model would not prove ownership.
Use the existing subsystem allocation evidence to resolve those owners and
retain live agreement as a separate gate.

Stream/composed suite: **13 passed in 6.32s**. No installed bytes changed and
no physical interaction was required.
