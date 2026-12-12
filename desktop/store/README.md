# VeyClip Microsoft Store edition
Package identity DT-Studios.ClipsHunter matches Partner Center product 9NZM3855GFCT; VeyClip is the display name.

Status: MSIX 0.7.5.0 submitted for certification on 2026-12-12 (user reported); approval is pending. The submitted source is preserved at branch store-msix-0.7.5, commit 50ab530ecc6f634a23e1632f83dec652b2c521fb. Main is the development baseline. Do not change the submitted branch or reuse its package version for a new release.
The Windows MSIX workflow builds an unsigned submission package; Microsoft signs the approved Store distribution. Do not install the unsigned artifact directly. Windows 10/11 with WebView2 installed is required. The Store edition disables GitHub installer updates. The Actualizaciones button opens Microsoft Store Downloads and updates. Store-installed packages are eligible for differential MSIX updates; locally signed QA packages are not a Store update channel.
On first launch, close the standalone edition first. Existing clips/assets and the SQLite workspace are copied into the Store package's LocalState if accessible; the original remains unchanged. Do not uninstall the standalone edition before verifying the migrated library. Store uninstall can remove its own local data; back up projects beforehand.
Before certification: verify runtime/loopback and media playback on a signed Store flight, disclose runFullTrust (desktop Python backend and local FFmpeg processes), provide accurate privacy statement, screenshots and licenses/source obligations for bundled FFmpeg and all third-party dependencies. Store approval is not guaranteed.

The media build cache is keyed by the pinned build and archive scripts. It includes FFmpeg/FFprobe, native notices, corresponding source archive and SHA-256 manifest. Cache restoration is verified before packaging; a cache miss rebuilds from pinned sources. A cache mismatch fails closed. The 0.7.5 workflow retrieves and hash-verifies the media binaries and corresponding source from the 0.7.1 artifact. Retain that source and its notices; artifact expiry is a future build risk.

## 0.7.4 — VeyClip
The display name and logos change; package Identity, Publisher, Application Id,
executable name, legacy data path, LocalState and project storage keys remain
unchanged for in-place upgrades. Folder deletion unassigns clips without deleting
media or edit snapshots. Clip renaming changes catalog metadata only. Clip deletion
requires confirmation in the UI and retains previously exported videos.
F11 toggles full screen; Escape exits it. Check both keys in a Windows QA install.
Reserve the new Store display name in Partner Center before submitting, and verify
the branding and existing package identity in a signed flight.

## 0.7.5 — Startup fix
Expose only the fullscreen callable to the webview, not the native window object.
Verify login, window responsiveness and F11/Escape on Windows before Store submission.
