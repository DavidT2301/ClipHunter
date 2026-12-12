# VeyClip desktop — standalone release and update history

This document describes the historical independent EXE distribution. The current Store candidate is 0.7.5.0; see [Store documentation](store/README.md). Store updates are managed by Microsoft, not by the GitHub updater.

Version 0.6.0 adds an opt-in update check. The app queries the latest non-prerelease GitHub release, requires a strictly newer numeric version and the fixed installer asset name, bounds download size, checks GitHub's SHA-256 asset digest and Windows Authenticode validity, then pins the signer certificate to the certificate of the currently installed ClipsHunter executable. No update runs from an unsigned bootstrap build. Certificate renewal changing the certificate fingerprint requires a new manually installed trusted bootstrap version.

## Trusted signing (pending publisher identity validation)

Obtain a publicly trusted code-signing certificate (a self-signed certificate is not sufficient). Keep the private key in the provider's approved hardware/cloud signing service, never in Git. On Windows, sign all unsigned shipped executable binaries and DLLs, the Inno Setup uninstaller and the final setup executable; timestamp signatures with the provider's RFC 3161 service. Ensure the installed ClipHunter.exe and setup executable use the same signing certificate. Verify signatures with SignTool /pa /all /v. Inno Setup must be configured with its SignTool and SignedUninstaller directives when the signing provider is set up. Unsigned beta releases may be listed for manual download with an explicit warning; the automatic installer must continue refusing them.

## Release

For a signed production release, after signing and verifying every executable, smoke-test on Windows with Smart App Control enabled. Create a non-draft, non-prerelease GitHub Release tagged vX.Y.Z; attach the signed installer as ClipHunter-Desktop-Setup-x64.exe. Use the same numeric version in updater.py and desktop/setup.iss before building. GitHub supplies the asset SHA-256 digest. Confirm the release is accessible without private credentials before testing. A private repository requires a separate authenticated distribution design; never embed a GitHub token. Check and install from a previous signed build, including rejection of wrong publisher/digest, and preservation of LOCALAPPDATA/ClipHunterDesktop/data.

## 0.6.1

Update discovery retries transient network failures, distinguishes HTTP/network/metadata errors, and offers the official release page on failure. Failed Authenticode checks remain untrusted without blocking discovery. Diagnostics are written to a bounded updates.log in the local data directory. Automatic installation still requires valid matching signatures.

## 0.6.2

Opt-in integrated download with byte progress and SHA-256 validation. Unsigned installers may be downloaded and revealed in Explorer, but are never executed by ClipsHunter; Windows retains control. Signed matching-publisher updates can still be scheduled for installation on close.

## 0.6.3

Track media subprocesses started by ClipsHunter and terminate them on desktop shutdown, including capture, probing and export; reject new media processes once shutdown begins. No unrelated system FFmpeg processes are terminated.

## 0.6.4

The release publishes a SHA-256 file manifest of the installed bundle. Subsequent builds can produce a version-specific Inno Setup patch containing only added or changed files, excluding unchanged media tools and runtime files. When the previous manifest is unavailable, files have been removed, or the user skips versions, the full installer remains an explicitly confirmed fallback. 0.6.4 is the bootstrap release. The patch is accepted only for its matching installed version. Signed matching-publisher patches can install silently and restart the app; unsigned beta patches still require manual execution. No update touches the separate user data directory. Windows installation and restart remain to be smoke-tested. The native close event no longer waits synchronously on WebView JavaScript; final snapshot collection times out after four seconds if the renderer is unresponsive.

## 0.6.5

The installed version is visible even offline, release notes are available in the desktop UI, and download progress reports percentage, bytes, average speed and estimated remaining time. Only updater-generated temporary installers older than seven days are cleaned before a new download. Release publication requires a smaller incremental patch specifically compatible with 0.6.4. Unsigned beta patches still require manual installation.

## 0.7.0 — Smart Clips

Local heuristic detection of audio peaks and visual scene changes. Import MP4/MOV/WEBM/MKV (existing 200 MB upload cap) or select a previously captured clip; analyze videos up to 30 minutes, choose 5–60-second suggestions and create a separate MP4 directly in the editor. No cloud transcription, semantic detection, or automatic live-stream/chat analysis yet. FFmpeg work is bounded by timeouts and one Smart Clips operation at a time; original media is untouched.
