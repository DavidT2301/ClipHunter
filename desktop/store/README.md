# ClipsHunter Microsoft Store edition
Package identity matches Partner Center product 9NZM3855GFCT.
The Windows MSIX workflow builds an unsigned submission package; Microsoft signs the approved Store distribution. Do not install the unsigned artifact directly. Windows 10/11 with WebView2 installed is required. The Store edition disables GitHub updates and uses Microsoft Store updates instead.
On first launch, close the standalone edition first. Existing clips/assets and the SQLite workspace are copied into the Store package's LocalState if accessible; the original remains unchanged. Do not uninstall the standalone edition before verifying the migrated library. Store uninstall can remove its own local data; back up projects beforehand.
Before certification: verify runtime/loopback and media playback on a signed Store flight, disclose runFullTrust (desktop Python backend and local FFmpeg processes), provide accurate privacy statement, screenshots and licenses/source obligations for bundled FFmpeg and all third-party dependencies. Store approval is not guaranteed.

The media build cache is keyed by the pinned build and archive scripts. It includes FFmpeg/FFprobe, native notices, corresponding source archive and SHA-256 manifest. Cache restoration is verified before packaging; a cache miss rebuilds from pinned sources. A cache mismatch fails closed.
