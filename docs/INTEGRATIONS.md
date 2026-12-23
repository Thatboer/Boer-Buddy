# Optional Windows integrations: OBS and Spotify

Extract the complete BOER Buddy Windows ZIP. Open **BOER-Integrations.exe** next to BOER-AI.exe, or choose its setup shortcut in Buddy. All account and password setup happens on the PC; no credentials are entered on the CrowPanel or sent to its screen.

## Native Spotify playback volume

BOER Buddy normally obtains media metadata and album art through Windows media sessions. Windows mixer volume changes an application's output level but does **not** move the volume slider inside Spotify. The native connection uses the official Spotify Web API for that slider:

1. You need a Spotify Premium account eligible for Spotify Web API playback control.
2. Open the [Spotify developer dashboard](https://developer.spotify.com/dashboard). Create or select your own app with Web API access. In app settings, add the exact redirect URI `http://127.0.0.1:8769/spotify/callback`. Copy the app's **Client ID**, not its secret.
3. Run **BOER-Integrations.exe** and select **Connect Spotify**. Enter the Client ID. Approve the requested playback permissions in your browser. BOER Buddy uses OAuth PKCE, never your Spotify password or a client secret.
4. Start playback in Spotify. Open the Buddy Music page and select the Spotify player (switch players if another is selected). When native volume is available, the volume label is **Spotify volume**. The volume slider adjusts Spotify's active playback device directly, and Buddy refreshes the displayed value when you change Spotify's own volume slider.

If the active Spotify device does not support volume control, Spotify has no active playback device, or authorization has been revoked, native volume is unavailable. For Spotify, Buddy never adjusts the Windows mixer, even if the native connection is missing, disconnected, or fails. It shows **Spotify volume unavailable** with the reason instead. Windows per-application volume remains available only for separately selected non-Spotify applications.

Spotify Connect may be playing on a different device than the Windows computer. The native API deliberately controls the selected Spotify account's **currently active playback device**, not arbitrary other devices. Start Spotify on the intended device before adjusting volume.

To remove the connection, choose **Forget Spotify authorization** in BOER Integrations. To revoke the app's granted permissions as well, remove it from your [Spotify account apps](https://www.spotify.com/account/apps/).

## OBS Studio (Windows)

1. Install OBS Studio and start it once. In **Tools → WebSocket Server Settings**, enable the server and **keep password authentication enabled**. Note the port (default 4455) and the generated password.
2. Run **BOER-Integrations.exe**, choose **Connect OBS Studio**, enter the port and password. Setup verifies authentication with a read-only GetVersion request. It does not start a stream.
3. In Buddy, open **Deck → Edit tiles** and assign any of these actions: Open OBS, Start stream, Stop stream, Start recording, Stop recording. Each action is explicit. Open OBS launches the standard Windows installation without arbitrary shell commands. A customized OBS installation can use Buddy's Windows application picker instead.
4. Test with a recording first. Streaming starts only when you deliberately tap a configured Start stream tile and OBS accepts the request. Verify OBS itself is showing a live stream; if a response is not confirmed, check OBS before retrying.

The OBS integration uses the official [OBS WebSocket v5 protocol](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md), only connects to `127.0.0.1`, and requires authentication. No arbitrary WebSocket request names, file paths, shell arguments, or remote addresses can be supplied by a panel. Forget the local password via the setup helper at any time.

## Data and security

Spotify tokens and OBS credentials are protected by Windows user-scoped DPAPI in the current account's local app data. Other Windows user accounts cannot use them. No Spotify secrets or OBS passwords are included in source control. OAuth callback is temporary and loopback-only; Spotify tokens are sent only to fixed HTTPS Spotify endpoints. The paired PC listener must also have the existing pairing key and opt-in to fixed deck actions where applicable.

These integrations are optional. Offline visual features, focus, and Windows media transport remain independent. Automated tests use simulated Spotify responses and an isolated local WebSocket server. Real account and OBS playback/streaming require user-level consent and have not been exercised by the automated build.
