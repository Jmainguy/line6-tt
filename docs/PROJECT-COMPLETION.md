# Project completion

Completed September 9, 2026, on the accepted no-hardware-modification scope.

The delivered 48-kHz Linux workflow includes native Rust CLI and GUI control,
clean Hi-Z guitar capture, selective guitar mute, global listening level,
Amp/Main guitar-route selection, all 100 onboard presets, named tone editing,
official preset import, live audition, host persistence, JACK/PipeWire and
external-effects routing, stereo playback capture, firmware inspection/recovery tools,
and exact rollback practices.

The research also establishes authoritative limits. The stock USB-facing link
is one stereo I2S pair. The CS4272 and CS4392 rate pins are hard-grounded in
single-speed standalone mode. Consequently, extra USB channel pairs and
96/192-kHz converter operation cannot be delivered by firmware alone. The
user explicitly declined board modification, making those requests infeasible
within the final scope. The output-named booleans are physical jack-detection
mirrors rather than independent output enables, so a general onboard routing
matrix is likewise not claimed.

The tracked effort ran from August 30 through September 9, 2026. The goal
accounted for 215,590 seconds of active agent time (59.9 hours) and 35,549,156
model tokens. Hundreds of intermediate hypotheses were retained in the
evidence ledger rather than rewritten as a clean-room success story.

The working directory retains large lawfully obtained inputs and private
device artifacts locally. The public repository contains source, tests,
documentation and a curated evidence corpus only.
