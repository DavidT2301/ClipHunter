# VeyClip v0.9 — dependency security review (2026-12-12)

## Python
- Tool: pip-audit 2.10.1, isolated temporary virtual environment.
- Command: `pip-audit -r desktop/store/requirements-lock.txt --no-deps --disable-pip --format json`.
- Result: 35 pinned packages checked, zero skipped, zero known advisories returned. This is a point-in-time result, not a guarantee of absence.
- `python -m pip check` passed in the development environment; it does not verify Windows dependency resolution.

## Bundled native components and JS
Inspected version manifests in GitHub Actions artifact 16452849140, run 48632056874, reused by the Store workflow. FFmpeg/FFprobe 9.1; vcpkg FFmpeg port 9.1#3, libvpx 1.17.0, libwebp 1.6.0#3, libxml2 2.15.4, freetype 2.15.0, harfbuzz 15.1.0#1, libpng 1.6.59#1, zlib 1.4, opus 1.6.1, x265 4.3. The full inventory is in static/native-licenses/vcpkg-packages.txt inside the artifact.

- FFmpeg: https://ffmpeg.org/security.html. A newly reported issue, CVE-2026-150646 (https://cve.report/CVE-2026-150646), potentially affects 9.1; no fixed release identified in the reviewed sources. The application does not expose arbitrary scaler parameters, but this is not proof of immunity. Reassess against upstream fixes and the actual recipe patches before release.
- hls.js 1.5.17: upstream security policy https://github.com/video-dev/hls.js/security lists supported versions >=1.6. Upgrade to a supported version and validate playback in Windows before production release.
- Python advisories: https://github.com/fastapi/fastapi/security/advisories and https://github.com/yt-dlp/yt-dlp/security/advisories reviewed; the pinned Python versions returned no findings in pip-audit.
- Native inventory is not exhaustively scanned against every CVE; pip-audit cannot cover C/C++ libraries. A complete native SBOM advisory matching and Windows smoke test remain release gates.
- No dependency replacements, package publication or changes to the certified branch were made.

## Release disposition
Do not interpret the successful Python scan as complete dependency assurance. Track the native and hls.js findings before certification. Re-run scanning against the actual Windows build and pinned native recipe revision.


## Follow-up: HLS and FFmpeg mitigation
- HLS.js pinned to 1.7.5 in both Windows workflows and the UI; npm archive SHA-512 checked before extraction. Verified the archive includes dist/hls.min.js and LICENSE. Upstream release: https://github.com/video-dev/hls.js/releases/tag/v1.7.5.
- FFmpeg CVE-2026-150646: no verified upstream fix as of this review. All application-authored scale filters use fixed bilinear scaling instead of bicubic, including export filter graph automatic conversion flags. Tested a synthetic filter graph successfully with local FFmpeg.
- This is a mitigation of the described vulnerable path only, not a patched FFmpeg 9.1 binary. Retain release gate until upstream fix and native dependency audit are verified. Bilinear scaling can slightly change perceived sharpness. Windows WebView2 playback and the bundled FFmpeg build remain untested.
- Regression suite: 48 Python tests and two JS suites passed.
