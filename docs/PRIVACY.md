# BOER Buddy privacy policy

Last updated: December 24, 2026

BOER Buddy is maintained by Jesse Bohmer (BOER Studio). This policy describes the Build 35 Windows app, its companion service, CrowPanel firmware, and the project website.

## Local operation

No BOER Studio account is required. Core desk, themes, companions, clock, timer, and offline voice functions do not require a cloud service. BOER Buddy has no developer-operated telemetry or advertising service. The Windows application stores preferences, selected companion and integration settings in the current Windows user's local application data. Account credentials and sensitive integration settings are protected with Windows user-scoped DPAPI. The USB link and paired local network link exchange only data needed for the enabled features. LAN pairing traffic is not encrypted; use a trusted private network and do not expose the PC helper to the public internet.

## Optional connections and data

- **AI:** connecting a provider sends the request text, relevant conversation context, and the credentials needed for that request to your chosen OpenAI, Gemini, Claude, or configured OpenAI-compatible endpoint. Provider authentication and retention are subject to that provider's policies. Demo mode can be used without connecting an account.
- **Speech:** the included Whisper recognition and Pocket voices run on Windows locally; recording is initiated by the user. If you submit a spoken question to a connected chat provider, its transcript is sent to that provider like typed text. Windows speech and separately configured voice services have their own settings. Optional voice-pack downloads contact the upstream release hosts.
- **Screen awareness:** capture is explicit and on demand. You review a single expiring frame before sending it to a configured local vision endpoint; there is no ongoing recording or automatic cloud screenshot upload.
- **Music and OBS:** local media information is read from Windows. Spotify uses the user-authorized Spotify account and Spotify's HTTPS API; native volume control requires eligible Spotify access. OBS connects to the authenticated local OBS endpoint when configured. Artwork may be retrieved from the media provider. 
- **Weather:** when enabled, the user-selected city is sent to Open-Meteo for geocoding and its approximate coordinates for a forecast. No device GPS is read for this purpose.
- **Companions and presence:** an imported Minecraft skin is saved locally and can be synchronized to the paired display. PC presence is a coarse active/idle hint, not a keystroke log, screenshot stream or application-title tracker.

## Website and downloads

The project website is hosted on GitHub Pages; GitHub processes traffic under its own privacy policy. The embedded browser demo runs locally and does not connect to the PC or AI provider. The optional tutorial uses a YouTube player after the visitor initiates playback; YouTube's own privacy policy then applies. Downloads, optional voice assets, and links to third-party services are subject to their respective providers' policies.

## Your controls

Disconnect accounts or forget saved credentials in PC Manager, disable optional integrations, clear local app settings, or uninstall BOER Buddy in Windows Settings. Uninstallation intentionally preserves user preferences for a future reinstall; remove the BOER-AI local app data directory after uninstalling if you want to delete the retained settings. You can also revoke provider authorization in the provider's own account settings.

Questions or corrections: [BOER Buddy issues](https://github.com/Thatboer/Boer-Buddy/issues). Please do not include passwords, API keys, private recordings or other personal data in a public issue.

See [AI providers](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/AI-PROVIDERS.md), [screen awareness](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/SCREEN-AWARENESS.md), [integrations](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/INTEGRATIONS.md), and [voice setup](https://thatboer.github.io/Boer-Buddy/guides/local-voice.html) for more information.
