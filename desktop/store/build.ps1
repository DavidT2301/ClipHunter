$ErrorActionPreference = 'Stop'
$root = Join-Path (Get-Location) 'dist/ClipHunter'
$stage = Join-Path (Get-Location) 'dist/store-msix'
if (!(Test-Path "$root/ClipHunter.exe")) { throw 'Desktop bundle missing' }
if (Test-Path $stage) { throw 'Use a clean staging directory' }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item "$root/*" $stage -Recurse
New-Item -ItemType Directory -Path "$stage/Assets" | Out-Null
Copy-Item desktop/store/AppxManifest.xml "$stage/AppxManifest.xml"
New-Item -ItemType File -Path "$stage/_internal/store-edition" | Out-Null
Add-Type -AssemblyName System.Drawing
foreach ($icon in @(@{Name='StoreLogo';Size=50},@{Name='Square150x150Logo';Size=150},@{Name='Square44x44Logo';Size=44})) {
  $size = $icon.Size
  $bitmap = New-Object System.Drawing.Bitmap($size, $size)
  $g = [System.Drawing.Graphics]::FromImage($bitmap)
  $g.Clear([System.Drawing.Color]::FromArgb(36,27,54))
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $font = New-Object System.Drawing.Font('Segoe UI', ($size * 0.28), [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
  $format = New-Object System.Drawing.StringFormat
  $format.Alignment = 'Center'; $format.LineAlignment = 'Center'
  $points = @([System.Drawing.PointF]::new($size*.15,$size*.2),[System.Drawing.PointF]::new($size*.35,$size*.2),[System.Drawing.PointF]::new($size*.5,$size*.61),[System.Drawing.PointF]::new($size*.65,$size*.2),[System.Drawing.PointF]::new($size*.85,$size*.2),[System.Drawing.PointF]::new($size*.60,$size*.82),[System.Drawing.PointF]::new($size*.40,$size*.82))
  $g.FillPolygon([System.Drawing.Brushes]::White, [System.Drawing.PointF[]]$points)
  $bitmap.Save("$stage/Assets/$($icon.Name).png", [System.Drawing.Imaging.ImageFormat]::Png)
  $format.Dispose(); $font.Dispose(); $g.Dispose(); $bitmap.Dispose()
}
$makeappx = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\makeappx.exe" | Sort-Object FullName -Descending | Select-Object -First 1
if (!$makeappx) { throw 'MakeAppx SDK tool not found' }
New-Item -ItemType Directory -Force -Path release | Out-Null
& $makeappx.FullName pack /d $stage /p release/ClipsHunter-0.7.5-x64.msix /o
if ($LASTEXITCODE -ne 0) { throw 'MSIX packing failed' }
Get-FileHash release/ClipsHunter-0.7.5-x64.msix -Algorithm SHA256
