# BOER Buddy: wired CrowPanel PC link

**Target:** [Elecrow CrowPanel 5-inch DIS07050H-1](https://m.elecrow.com/pages/shop/product/details?id=205990), ESP32-S3-WROOM-1-N4R8, 800×480 RGB capacitive touch. The manufacturer's [board documentation](https://www.elecrow.com/wiki/esp32-display-502727-intelligent-touch-screen-wi-fi26ble-800480-hmi-display.html) identifies USB-C as the UART0 bridge (TX IO43, RX IO44). This build uses UART0 at 460800 baud. This is not a USB monitor or a raw desktop mirror: the panel draws its own low-overhead interface.

## Connect

1. Confirm the physical model and board revision against [HARDWARE.md](HARDWARE.md) before flashing anything. Follow the firmware guide and use the matching Windows package.
2. Plug the panel into your Windows PC with a data-capable USB-C cable. Power-only cables will not carry the link. Use the manufacturer's recommended power supply if the PC port cannot power the display reliably.
3. Open the included BOER Windows PC-link app. Automatic USB discovery listens for the BOER CrowPanel handshake on recognized USB-UART bridges. The panel should report USB connected and receive the PC clock even when Wi-Fi is unavailable. A port can be selected explicitly if automatic discovery misses a compatible bridge.
4. In the packaged helper's command-line interface, if necessary: `BOER-PC.exe --port 8768 --usb-port COM4` (substitute the confirmed port). `--usb-port auto` selects automatic discovery and `--usb-port off` disables it.
5. Configure optional local/cloud AI providers, microphone, Spotify and deck actions in the Windows setup. Credentials stay on the PC. The PC link does not grant unrelated services access.

If flashing firmware, **close the PC-link helper first** so it releases the COM port. Restart it after flashing. USB serial normally allows one application to hold the port at a time.

## Automatic fallback

USB is preferred for the configured companion's control routes. If no USB link is available before a request is sent, a previously configured paired private Wi-Fi companion can serve it instead. Wi-Fi still requires the saved pairing key, as described in [CROWPANEL-PAIRING.md](CROWPANEL-PAIRING.md). The assistant does not resend an action over Wi-Fi after it was submitted over USB, because that could execute it twice. If the cable is disconnected during a request, wait for the link to return and check the action's status before retrying.

A directly configured AI endpoint other than the designated companion continues to use its normal connection. To use AI over USB, select a fixed PC-relay or managed provider in BOER Buddy and configure that provider on the PC.

## What travels over the cable

- A small identity/clock handshake approximately every 1.5 seconds while idle.
- Requested status and media metadata, optional bounded cover artwork, explicit deck actions, chime, opt-in microphone speech and weather updates.
- Managed local or authorized cloud AI messages, when explicitly requested by the user.
- Explicit, reviewed screen requests only. The panel receives at most one 220×124 RGB565 screen preview per capture (54,560 bytes); it does not mirror or continuously record the desktop. Configure the local screen-awareness model on Windows separately.

The transfer uses length-framed chunks no larger than 2,048 bytes and bounded requests/replies, not a general network or file tunnel. Serial responses are streamed to the panel's existing request decoder. Only fixed companion routes are accepted; no arbitrary command-line commands, URLs, file uploads or unexpected methods are permitted. The cable is a trusted physical link, not encrypted or a replacement for endpoint authorization. Keep the PC helper's optional microphone, desktop awareness and deck permissions disabled unless you intend to use them.

## Verification status

The real firmware transport's handshake, binary/error framing, reconnect and no-replay behavior are exercised with a simulated MCU serial driver. The PC dispatcher is tested with split frames, artwork/preview payloads, stale transactions, fixed provider streaming, and route restrictions. The actual CrowPanel, Windows USB driver, COM-port discovery, disconnect/reconnect and power stability must still be verified on the user's physical hardware.
