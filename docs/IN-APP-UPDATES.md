# In-app updates (candidate)

Use **Settings → Updates** on BOER Buddy for Windows, or **PC Manager → Updates**.
The CrowPanel points to the paired PC because its firmware is updated separately.
No automatic update check, download, installer execution, or account is required.
Stable is default. Release candidates and previews require explicit selection.
If GitHub has never published a final release, the stable channel says so.

The updater uses official `Thatboer/Boer-Buddy` GitHub release metadata only,
selects newer semantic versions, rejects malformed/ambiguous metadata and
downloads only the exact eligible official Windows installer asset with its
published GitHub SHA-256 digest. Legacy build tags are previews, not stable.
The updater displays release notes as plain text. Checks/downloads can be
cancelled; network reads and transfers have finite timeouts and limits.

Before a download, the user confirms. Windows validates the downloaded
installer via Authenticode, and the signer certificate must match the
production certificate SHA-256 pin baked into the app, never metadata.
The pin set is deliberately empty until Microsoft/publisher verification
is complete. A digest match alone is not proof of publisher trust; unsigned,
untrusted, or unapproved installers are discarded and never launched.
Until genuine signing is available, the official release page can be opened
with explicit consent, but Windows security warnings must not be overridden.
Once a production signer is approved out-of-band, an explicit second user
confirmation opens a fresh hash/signature-verified installer using normal
Windows prompts and attachment security; there is no elevation or bypass.

Store-packaged installations never use GitHub installer flows: use the Store
updates button and Microsoft's update mechanism. Keep a known-good installer
and settings backup before upgrading; release candidates install separately.
There is no automatic firmware flashing, rollback, downgrade or release
publication from the updater.

Release engineering: publish final builds using `vMAJOR.MINOR.PATCH` and
prerelease builds using `vMAJOR.MINOR.PATCH-rc.N` or `-preview.N`, set GitHub
prerelease flag consistently, and attach
`BOER-Buddy-Setup-vMAJOR.MINOR.PATCH[-rc.N].exe`. Require an official asset digest.
Update CURRENT_VERSION in app_updates.py in lockstep with package version.
Do not add any pin until the real production certificate and identity are
validated by the release owner. Certificate rotation requires a vetted pin
update. Keep prior release rollback instructions available.


RC8 puts the update flow directly in Buddy Settings → Updates, replacing the separate updater popup. The desktop page is backed by the local companion only and will not accept a mismatched helper version. Preview checks are explicit; verification and installation remain separate user actions. An unsigned or wrong-publisher installer cannot launch, and no preview channel has a signing pin until a trusted identity is configured.

If no trusted publisher certificate pin exists, Buddy blocks installation verification before downloading anything. Cancel remains effective while the status request is pending; interrupted or stale private partial files are removed by bounded cleanup.
