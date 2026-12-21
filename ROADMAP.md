# BOER AI roadmap

## First panel session

1. Record the board revision and compare the printed module and connectors with [the hardware guide](docs/HARDWARE.md). Back up the original image and perform the first flash.
2. Measure cold-start success, GT911 detection, touch orientation, sleep/wake, PWM range and Wi-Fi reconnects. Run the six assistant states and log actual refresh rate, minimum internal heap and PSRAM during long replies.
3. Check for tearing during RGB scanning and NVS writes. If observed, evaluate VSYNC-driven buffer changes or an IDF driver with bounce buffers. Keep the current partial redraw unless measurements justify a change.

## Integration checks

- Build the optional [CMake target](tools/attach.cmake) against the user's actual LVGL 9.2.2 project when its source is available. Verify its original target still runs alongside BOER.
- Confirm the deployed BoerGPT API base, supported model IDs, stream termination and context limits. Test with harmless requests and no production configuration changes.
- Run Windows-native DPI, touch, sleep and extended streaming checks. Test a real player and verify the selected British speech model, microphone latency and playback quality.
- Tune the BOER detector with the target microphone. Compare missed detections and false activations in quiet rooms and near music before enabling unattended listening.

## Further options

- Add an ESP32 audio adapter only after confirming the revision's microphone input, clocks, amplifier and free pins. Keep the PC adapter available.
- Add panel TLS with certificate provisioning, encrypted credential storage and a secure update strategy. The current 3 MiB application layout has only one slot.
- Consider a wider character set, opt-in transcript storage with deletion controls, and cancel/retry controls for long requests. Measure time and memory costs before enabling them on the device.
