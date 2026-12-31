# BOER Buddy Store submission preparation

**Status:** unsigned packaging template, not approved by Microsoft or published to the Store. The portable website download remains available independently. Do not call the portable ZIP Microsoft-signed.

## Owner handoff

1. Create a free Individual Microsoft Store developer account at https://storedeveloper.microsoft.com/; the account holder completes identity verification and agreements privately.
2. Reserve BOER Buddy in Partner Center (if available).
3. From Product management → Product identity, copy only the Package/Identity/Name, Package/Identity/Publisher, Properties/PublisherDisplayName, and the exact reserved display name. The Store ID is useful for the eventual installer/listing link, not needed to create the package. These are public package identity details, not account credentials. Do not share ID documents, passwords, or recovery codes.
4. Build the final unsigned MSIX from the complete independently verified release archive, using the exact reserved name and identity. For example:

```powershell
python tools/build_store_msix.py BOER-Buddy-Windows-N.zip --sha256 <release-SHA256> --version 1.0.N.0 --name '<Package/Identity/Name>' --publisher '<Package/Identity/Publisher>' --publisher-display '<Properties/PublisherDisplayName>' --display '<reserved display name>' --output BOER-Buddy.msix
```

The Store version is a separate four-part value: major must be nonzero, revision must be zero. Reserve the display name before building; do not guess publisher values. Keep the package identity stable; increment the Store build version on every update. Do not ship test identity, test certificate, test package or test UI replacement. Microsoft signs the certified Store package. Users receive Store updates. The direct website Install button can use Microsoft's Store web installer with Direct launch mode only after the app is listed.

## Package construction checks and remaining validation

- The isolated MSIX construction workflow verifies SHA-256, exact internal file manifest coverage, archive safety and x64 executable headers, then packages a previously tested candidate using MakeAppx SDK validation. It compares all retained files byte-for-byte and validates the SHA-256 block-map coverage. A synthetic identity is only used for construction; the package is deleted on the CI runner and never signed, installed, published or provided for download.
- The pinned RC2 GitHub Actions artifact is temporary; when it expires, pin a newly tested release artifact and its SHA-256, source commit and run. Never substitute an unverified artifact.
- Native executables locate adjacent helpers via their executable directory; frozen Python helpers likewise use the executable directory. Bundled voice resources are read-only siblings, while settings use per-user LocalAppData and Windows DPAPI. This suggests mediumIL packagedClassicApp should work without elevation, but actual packaged runtime compatibility has not been verified.
- Before submission, validate per-user storage/virtualization, import or separation of portable settings, DPAPI, helper lifetime, USB and actual panel, mic, offline speech, media/OBS, local HTTP, package install/update/uninstall, accessibility, and Windows App Certification Kit on a real clean Windows device. Keep existing portable installation untouched. No self-signing or security bypass.
- Store signing follows certification; it does not sign the independent portable release or Inno installer. No payment or account changes are authorized for this work.

## Store listing draft (review before submission)

**Name:** BOER Buddy

**Short description:** Your desk, a little more alive. A customizable desktop companion with focus timers, music controls, offline voice, and optional CrowPanel touch support.

**Description:** BOER Buddy brings a personal companion and a compact touch-style dashboard to your Windows desktop. Set focus sessions, customize your companion and animated room, check music and PC status, and select natural offline speech voices. Demo mode needs no AI account. Optional integrations support user-configured ChatGPT, Gemini, Claude or compatible local AI providers, Spotify and OBS. Connect a compatible Elecrow CrowPanel 5-inch display for a physical desk experience; hardware is optional. AI-provider accounts, internet services and Spotify Premium native volume have their own requirements. Model availability and provider billing depend on the provider.

**Platform:** Windows 10 version 2004 or later, x64. Confirm actual supported OS versions in certification. Only BOER Buddy is listed in the Start menu; helper executables are internal.

**Restricted capability (runFullTrust):** BOER Buddy is a Windows desktop Win32 app. Its standard-user helper processes use Windows media-session APIs, on-demand microphone input and local CPU speech engines, serial USB for optional paired panel communication, local OBS connections and explicitly configured application launch. Full-trust desktop execution is necessary for these existing Windows APIs. It does not require administrative elevation. Screen awareness is off by default and requires explicit local preview and confirmation; credentials are stored through Windows DPAPI. No continuous recording or screen stream. These are deliberate optional user actions, not app-install side effects.

## Privacy policy draft (review and publish on the BOER Buddy website before submission)

BOER Buddy operates on your device. The default demo can be used without a cloud AI account. The application saves settings, selected companions and voices, an explicitly imported Minecraft skin, and connection configuration on your PC. The Windows Store and portable editions use per-user Windows storage; uninstalling the Store edition may remove its managed app data.

Optional accounts: If you choose to connect ChatGPT, Gemini, Claude, a local model, Spotify or OBS, BOER Buddy communicates with the selected service for the requested feature. Providers have their own privacy practices and may retain the information they receive under their own terms. BOER Buddy stores integration credentials using Windows per-user encryption. Do not enter credentials in chat. User-requested chat messages are sent to the selected model, and conversation context may accompany requests. For local models, the configured local endpoint handles those messages.

Microphone: The built-in Whisper recognition and bundled Pocket TTS voices operate locally on the PC. Hold to Talk is explicit; demo mode does not record. If you configure a third-party/external voice helper, its own behavior and provider policies apply. No continuous recording is required to use the app. Screen awareness uses an explicitly requested still image that is previewed and approved before being sent to a configured local vision model; it does not continuously mirror the screen. The candidate also supports explicitly requested, freshly collected local media and PC-context data (foreground app, visible apps/games and resource status); this is not continuous screenshots, keylogging or window-title history. Verify the final implementation and document what data leaves the PC before submission.

Other features: Weather requests use the chosen city through Open-Meteo. Native music volume may use Spotify authorization; OBS and the deck use locally configured connections/actions. Optional CrowPanel communicates through the connected PC helper over USB or private paired LAN. LAN traffic is not encrypted; do not expose that helper to the public internet. The web simulator is separate from PC integrations. Do not claim that the app is offline when you have selected an internet-backed provider.

Controls: Disable optional capabilities in Settings and disconnect accounts in the relevant management panel; use provider account controls to revoke authorization if needed. Remove app data via Windows or uninstall the app to remove Store-managed local data. For a portable ZIP, quit BOER Buddy and its PC manager and delete the extracted folder and the app's own local data only if you wish to remove saved preferences. Do not remove unrelated Windows files.

Questions: Use the publisher support contact provided for BOER Buddy in its Microsoft Store listing. The final public privacy page must include a confirmed working support contact or method.

## Certification checklist

- Confirm reserved product identity, privacy policy URL, listing screenshots, support contact and minimum age rating with owner.
- Disclose AI-generated content capabilities in metadata, the Store questionnaire and certification notes. Review Store policy 11.16, provide a working way to report AI-generated content directly to the publisher and a process for timely response. Confirm policy compliance for optional external integrations and downloadable voice resources.
- Validate third-party software/model licenses and retain all attributions. Do not alter project licensing without owner consent.
- Verify installer and uninstaller, fixed window, keyboard/accessibility, fresh profile, helpers, packaged local speech, and hardware-specific functions. Run Windows App Certification Kit on a supported clean Windows test device; runner results are not certification.
- Approve accurate capability declaration. No paid listing, charge or external submission without owner's review.
- After Microsoft certification, update the existing standalone website, guides, README and Windows Install button; use Store Web Installer direct mode. Keep browser demo, firmware and separate portable download available as applicable.
