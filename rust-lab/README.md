# BOER Buddy v0.39.0-preview.1 — Rust migration lab

This is the second isolated Rust experiment derived from the existing v0.38.0
(Build 38) source at commit ec207b496cbe5545c79c73a9ba19842b8cdccc75.
It is **not** the complete replacement or a public production installer. No
existing app, configuration, firmware, account, or USB device is changed.

## Windows checks
Extract to its own folder and keep Windows security enabled. Run
`Self-Test.cmd` to verify native metrics and protocol simulation. Then, with
a normal music app open, run `Media-Self-Test.cmd`. It only enumerates
Windows media sessions and prints availability and session count (not track
names). It does not play, pause, skip, launch applications or use credentials.
The new Windows binaries are cross-built and unsigned. Stop if blocked; do
not bypass security. Phase 1 was run on Jesse's Windows PC; this new candidate
still requires its own native Windows and physical CrowPanel checks.

## What changed
- Native Rust USB protocol and read-only metrics from Phase 1 are retained.
- Windows native coarse active/idle presence now uses GetLastInputInfo and
  GetTickCount, exposing no input details or timestamps.
- A new native WinRT media session API recognizes only status, toggle,
  next, previous, and source-cycle. Async operations have bounded waits,
  and ambiguous control results are never automatically repeated.
- An explicit `--rust-media DLL` flag is available in the copied original
  companion. It probes native media availability read-only before opting in.
  The existing Python read-only metadata/artwork polling and Spotify native
  volume code remain untouched. The original controls are retained when the
  initial native probe fails. Once selected, native control errors do not
  trigger a second control command in another backend.
- A separate `--rust-metrics DLL` opts in to native metrics. The original
  metric fallback, AI providers, OBS, voice, screen awareness, deck shortcuts
  and firmware continue to use their original code; those features have not
  been ported to Rust yet. No new feature is declared production ready.
- The optional USB worker is unchanged; do not enable it simultaneously
  with the stock USB manager. The in-process migration is preferred over
  the extra sidecar because Phase 1 measured no full-service RAM benefit.

## Reproduce tests
Rust 1.101.0, Python 3.11+ and the original companion requirements.
`cargo test --locked` and `cargo build --locked --release`.
Then set BOER_RUST_EXE to the compiled executable and run:
```
python -m unittest discover -s tests -p 'test_*.py' -v
python -m unittest discover -s legacy/tests -p '*_test.py' -v
```
The `results/` directory contains the actual test logs, including repeated
full PC regression matrix runs from the original source with the candidate
companion files overlaid. No real accounts, physical USB, media playback,
microphone, or broadcast were tested in the cloud environment.
Windows binaries are cross-built using x86_64-pc-windows-gnullvm and
llvm-mingw 20261215. The lock file and dependency license notices are included.

Next gate: run the read-only Windows checks, then test actual playback controls
with a harmless local media file and verify that USB and all existing features
work on the real CrowPanel before promoting a release.

Source: https://github.com/Thatboer/Boer-Buddy
