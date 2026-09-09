# Slot bridge v3 offline audit

Status: **PASS complete**.

The candidate adds a fixed-policy USB-to-SD service without exposing raw CPU
addresses, sectors, RecoveryCode, U6, or arbitrary lengths. Firmware constants
permit reads only from MainCode slot 0 and the proven zero staging region;
writes target staging, except for a verified header-last MainCode commit.

## Evidence

- staging proof: `phase6-slot-bridge-staging-proof.json` covers both independent
  acquisitions and the rebuilt stock card;
- recovered ABI: `phase6-sdmmc-functions.txt`, `phase6-sd-api-callers.txt`, and
  `phase6-sd-buffer-copy.txt`;
- native firmware simulation: `tests/phase6_slot_bridge_host_test.c` exercises
  begin, sequential sector assembly, CRC verification, header-last commit,
  status, and bounded readback;
- deterministic candidate: TMF SHA-256
  `a1db581da952116cef895caad46c9603cdc3b67894d26c19a8f4bdbf619acff8`;
- decoded image-0 SHA-256
  `ad86dc8f2c89c84f0b64493a29f8c0128afa1b855dc5238d0e73ff15eb820a87`;
- linked payload: 2,532 bytes at `0x1001731c..0x10017cff`, 768 bytes remain;
- compiler stack audit: `phase6_bridge` has an 80-byte static frame; its wrapper
  retains the proven 8-byte frame, well inside the stock 1,536-byte process stack;
- images 1--9 and MainCode secondary payload compare byte-exact;
- Rust client: bounded 64-byte EP0, physical source/stage/active SHA-256,
  byte-exact staging comparison, separate commit confirmation;
- verification: 85 Python tests, 36 Rust tests, strict Clippy, release build,
  deterministic candidate rebuild, and native ARM host simulation pass.

## Live acceptance sequence

1. **PASS:** installed the pinned candidate into SD MainCode slot 0 with full
   readback. Preflight matched previous payload `be16e7f...4903a`; installed
   payload is `ad86dc8f...20a87`. A separate post-install audit re-read slots
   0--5 and proved the complete 4 MiB staging region remained zero. Evidence:
   `slot-bridge-sd-install.json` and `slot-bridge-sd-postinstall-audit.json`.
2. **PASS:** normal boot exposed `0e41:5064`, stock version 2.61, the same
   stereo-duplex 48-kHz topology, clean monitor health, and idle bridge state.
   Simultaneous five-second playback and capture completed; playback logged no
   errors and capture produced a valid 48-kHz stereo WAV. Evidence:
   `slot-bridge-live-normal-boot.txt` and `slot-bridge-audio-stability-pass.txt`.
3. **PASS:** staged the currently active bridge image itself and confirmed envelope SHA-256
   `403d8c6a8e1ed72804b54e0510d290081756636afd301521df7b82a1626656fe`.
4. **PASS:** committed that byte-identical stage, reread the full active envelope, and required
   the same SHA-256.
5. **PARTIAL:** both an architectural reset and a user button reset returned
   version, audio topology, health, and idle bridge state. Tone+Tap recovery is
   still required. Evidence: `slot-bridge-live-post-reboot.txt` and
   `slot-bridge-live-physical-reset.txt`.
6. **PASS:** Tone+Tap/B+D recovery exposed protocol `1/4/4/4`, product 10,
   capabilities, and installed images 0--5 at version 2.61, followed by clean
   command-10 session teardown. No handshake, Begin, command 7, or payload was
   sent. Evidence: `slot-bridge-live-tone-tap-recovery.txt`.

The USB bridge may now carry subsequent experimental MainCode iterations. The
physical card remains the byte-exact rollback route, but is no longer the
normal development transport.
