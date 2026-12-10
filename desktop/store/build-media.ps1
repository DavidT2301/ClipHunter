$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = (Get-Location).Path
$commit = '99a9f0731d56f898ada0e2f0eb5b3197b26b1e97'
$features = 'ffmpeg[ffmpeg,ffprobe,gpl,version3,x264,x265,drawtext,fribidi,network,xml2,nvcodec,qsv,amf,vpx,opus,mp3lame,webp,zlib]:x64-windows-static'
$vcpkg = Join-Path $root 'vendor/vcpkg'
New-Item -ItemType Directory -Force -Path tools,vendor,static/native-licenses | Out-Null
git clone https://github.com/microsoft/vcpkg.git $vcpkg
git -C $vcpkg checkout --detach $commit
if ((git -C $vcpkg rev-parse HEAD) -ne $commit) { throw 'Unexpected vcpkg revision' }
& "$vcpkg/bootstrap-vcpkg.bat" -disableMetrics
$env:VCPKG_BINARY_SOURCES = 'clear'
& "$vcpkg/vcpkg.exe" install $features --classic --disable-metrics
$installed = "$vcpkg/installed/x64-windows-static"
$ff = Get-ChildItem "$installed/tools" -Recurse -Filter ffmpeg.exe | Select-Object -First 1
$fp = Get-ChildItem "$installed/tools" -Recurse -Filter ffprobe.exe | Select-Object -First 1
if (!$ff -or !$fp) { throw 'Missing built tools' }
Copy-Item $ff.FullName,$fp.FullName tools
Copy-Item "$installed/share/ffmpeg/copyright" tools/LICENSE
Get-ChildItem "$installed/share" -Directory | ForEach-Object {
  $notice = Join-Path $_.FullName 'copyright'
  if (Test-Path $notice) { Copy-Item $notice "static/native-licenses/$($_.Name).txt" }
}
& tools/ffmpeg.exe -version | Out-File static/native-licenses/ffmpeg-version.txt -Encoding utf8
& tools/ffmpeg.exe -buildconf | Out-File static/native-licenses/ffmpeg-config.txt -Encoding utf8
& "$vcpkg/vcpkg.exe" list | Out-File static/native-licenses/vcpkg-packages.txt -Encoding utf8
Get-FileHash tools/ffmpeg.exe,tools/ffprobe.exe -Algorithm SHA256 | Format-List | Out-File static/native-licenses/binary-hashes.txt -Encoding utf8
git -C $vcpkg archive --format=zip --output="$root/vendor/vcpkg-recipes.zip" HEAD
Copy-Item desktop/store/build-media.ps1 vendor/
# Retain the original downloads and patched source trees, not compiled object files.
$sourceDirs = Get-ChildItem "$vcpkg/buildtrees" -Directory | ForEach-Object { Join-Path $_.FullName 'src' } | Where-Object { Test-Path $_ }
if (!$sourceDirs -or !(Test-Path "$vcpkg/downloads")) { throw 'Missing source inputs' }
$relative = @('vcpkg-recipes.zip','build-media.ps1','vcpkg/downloads') + @($sourceDirs | ForEach-Object { $_.Substring((Join-Path $root 'vendor').Length + 1).Replace('\','/') })
& tar -czf "$root/vendor/ffmpeg-corresponding-source.tar.gz" -C "$root/vendor" @relative
if (!(Test-Path vendor/ffmpeg-corresponding-source.tar.gz)) { throw 'Missing source archive' }
Get-FileHash vendor/ffmpeg-corresponding-source.tar.gz -Algorithm SHA256 | Format-List | Out-File static/native-licenses/source-hash.txt -Encoding utf8
