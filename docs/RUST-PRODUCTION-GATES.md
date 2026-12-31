# BOER Buddy v0.39.0-rc.8 – production readiness
Release candidate, not a public release. Previous v0.38.0, v0.39.0-rc.2, v0.39.0-rc.3, v0.39.0-rc.4, v0.39.0-rc.5 and v0.39.0-rc.6 remain untouched.
RC8 also adds animated custom-room weather and an embedded Settings → Updates page, with bounded Rust-native artwork conversion and explicit local signature verification. RC8 adds explicitly reviewed Windows-native offline OCR without a cloud account or vision model; actual Windows synthetic text, approval UI and frozen manager checks are required. RC7 fixes independently reproduced desktop navigation, room placement, scoped Undo and failed persistence regressions, including a 16 KiB bounded Windows settings read/write path (firmware remains 4 KiB). RC6 added adjustable desktop output resolution, optional aspect-locked fullscreen and Escape restore, no visible Deck navigation (legacy settings preserved), fit-to-monitor windows, real scaled keyboard/pointer navigation, native room status clarity and scrollable PC Manager tabs. Desktop workspace follows the official website signature style while preserving the actual panel renderer; see DESKTOP-WORKSPACE.md.
Room creator is independently saved, with room-only website handoff explicitly started by the user; see ROOM-CREATOR.md.
Desk customizations are independent local settings; the default desk is unchanged. See DESK-CUSTOMIZATION.md.
Measured native and legacy metrics performance is covered by NATIVE-PERFORMANCE-RC5.md, with exact wire parity and repeated packaged awareness startup gates.
The frozen Windows companion embeds the Rust library and its build-time SHA-256
manifest; ABI and integrity are checked before automatic load. Missing, stale,
or incompatible native libraries use the original backends. No global DLL
search or arbitrary configuration path is used. The verified Rust worker for physical USB is included in the frozen package
with its own SHA-256 manifest, but is not enabled by default. The direct
companion flag --native-usb opts in; --native-usb-self-test checks the worker
and wire protocol without probing a port. Existing C++/LVGL panel and Python
integrations, AI, local voice and all other established capabilities are preserved.
This is a hybrid Rust release candidate, not a complete Rust rewrite.

On-demand PC awareness answers live media, app and game questions locally,
without sharing the data in subsequent model prompts. Reviewed screenshots remain opt-in. The Windows screen page captures the currently focused monitor, which may include Buddy itself. For detailed image review, the PC Manager briefly hides itself and lets the user switch focus before capture. CrowPanel interaction leaves PC focus unchanged. The user independently reviews the frame before sending to local vision.

## Required before promotion
- Native Windows/Linux compile and three repeated full Rust/PC wire test rounds.
- Three repeated real LVGL render and UI test rounds; full LVGL render tests, PC regression suite, USB wire and route checks.
- Firmware build and image bounds; no hardware flash without actual device.
- Frozen Windows native-core integrity/ABI/metrics and USB worker integrity/wire self-tests.
- Windows package end-to-end panel routes, media session controls + synthetic
  artwork, offline voice bundle, DPAPI and integration smoke tests.
- Verify real CrowPanel USB connect/reconnect, UI navigation, manual controls,
  music playback, local voice, privacy and chosen AI/OBS integrations on user's
  Windows PC (no live broadcast without explicit permission).
- Verify actual Windows failed temp-path write, retry and 30-item/8-long-path settings restart; verify three separate real Start-menu launches with preserved isolated synthetic room edits, scaled drag/Undo, compact switching, scrolling PC Manager, separate per-user RC installer, uninstaller and stable-state preservation in Windows CI.
- Verify Windows trust/signing and clean upgrade/rollback from real v0.38.0.
- Only publish when all required gates have evidence. Do not claim complete
  Rust migration until the remaining PC service has been ported and verified.
