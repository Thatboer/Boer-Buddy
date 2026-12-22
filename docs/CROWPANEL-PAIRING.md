# BOER Buddy: paired CrowPanel PC link

**Hardware candidate, not a physical-device test.** Read HARDWARE.md before any flashing. Confirm the standard 5-inch DIS07050H N4R8 board and hardware revision. Do not flash a different display.

## Start the link

1. Use the latest Windows preview package and keep all its files together. The new LAN listener needs the updated BOER-PC.exe.
2. On the CrowPanel, join your trusted private Wi-Fi network. Note the panel IPv4 address from its Wi-Fi/diagnostics page.
3. Open PowerShell in the extracted Windows preview and run `powershell -File .\Start-CrowPanel-Link.ps1`. Choose your PC's private IPv4, enter the panel IP, and generate a pairing key. Choose whether to enable PC microphone access and optionally the local LM Studio relay. Keep the console open.
4. In BOER Buddy, Settings > Voice & PC link, enter the printed PC address and the pairing key. The key is masked on the device. The PC link should change to connected. If Windows Firewall asks, restrict access to your private network and this panel only. Do not forward port 8765 to the internet.
5. Start music in a Windows player supporting system media sessions; visit Music on the panel. Test play/pause, previous, next, volume, switch player, and cover artwork. Cover art is available if the player exposes it.
6. For local AI, Settings > AI connections > Backend > Local > PC relay; use the address plus /v1. Select your model and disable simulation. The optional LM Studio server must already be running. ChatGPT plan sign-in on the Windows simulator is not exported to the ESP32.
7. For voice, opt in at the PC, enable Push to talk on the panel, and disable AI simulation. Hold the panel button to record through the PC microphone, then release. The PC provides speech output as well. Native Windows speech does not do wake word detection; a configured external speech companion and Vosk wake model are required.

## Security and current limits

The companion accepts only the explicitly specified panel IP and a separate random 128-bit pairing key on every request. It rejects browser-origin requests. It binds to one RFC1918 IP and never attaches the panel key to its upstream AI requests. The link uses **unencrypted HTTP**, so only use a trusted private network. Do not use public Wi-Fi, port forwarding, or internet-facing listeners. Stop the helper when not using it. A restarted helper can reuse the key, or generate a new one and update the panel. A changing panel IP requires restarting the helper with its new address.

The ESP32 receives a bounded 220x220 RGB565 album-art frame over the paired link. If the frame cannot be fetched, a placeholder remains. The original built-in characters remain available. Custom imported skin persistence is currently Windows-only. PC voice/microphone and artwork are not yet verified on real hardware.
