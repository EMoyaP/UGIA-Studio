Add-Type -AssemblyName System.Drawing
$iconDir = 'D:\ugia_studio\.runtime\App\native-studio\src-tauri\icons'
$size = 512
$bmp = New-Object System.Drawing.Bitmap($size, $size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.Clear([System.Drawing.Color]::Transparent)
function New-RoundedPath([float]$x, [float]$y, [float]$w, [float]$h, [float]$r) {
  $path = New-Object System.Drawing.Drawing2D.GraphicsPath
  $d = 2 * $r
  $path.AddArc($x, $y, $d, $d, 180, 90)
  $path.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
  $path.AddArc($x + $w - $d, $y + $h - $d, $d, $d, 0, 90)
  $path.AddArc($x, $y + $h - $d, $d, $d, 90, 90)
  $path.CloseFigure()
  return $path
}

# USB connector and outer casing
$metal = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
  (New-Object System.Drawing.Point(170, 35)), (New-Object System.Drawing.Point(340, 140)),
  [System.Drawing.Color]::FromArgb(245, 220, 225, 245), [System.Drawing.Color]::FromArgb(255, 108, 116, 145))
$connectorPath = New-RoundedPath 172 42 168 120 25
$g.FillPath($metal, $connectorPath)
$bodyPath = New-Object System.Drawing.Drawing2D.GraphicsPath
$bodyPath.AddArc(74, 112, 88, 88, 180, 90)
$bodyPath.AddArc(350, 112, 88, 88, 270, 90)
$bodyPath.AddArc(350, 420, 88, 88, 0, 90)
$bodyPath.AddArc(74, 420, 88, 88, 90, 90)
$bodyPath.CloseFigure()
$case = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
  (New-Object System.Drawing.Point(70, 130)), (New-Object System.Drawing.Point(435, 460)),
  [System.Drawing.Color]::FromArgb(255, 118, 78, 225), [System.Drawing.Color]::FromArgb(255, 53, 38, 135))
$g.FillPath($case, $bodyPath)
$outline = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 206, 182, 255), 9)
$g.DrawPath($outline, $bodyPath)

# Label panel and lettering
$panel = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 34, 28, 73))
$panelPath = New-RoundedPath 96 170 320 238 38
$g.FillPath($panel, $panelPath)
$font = New-Object System.Drawing.Font('Segoe UI', 96, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$textBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::White)
$format = New-Object System.Drawing.StringFormat
$format.Alignment = [System.Drawing.StringAlignment]::Center
$format.LineAlignment = [System.Drawing.StringAlignment]::Center
$g.DrawString("UG`nIA", $font, $textBrush, (New-Object System.Drawing.RectangleF(102, 174, 308, 230)), $format)

foreach ($entry in @(@{Name='icon.png'; Size=512}, @{Name='128x128@2x.png'; Size=256}, @{Name='128x128.png'; Size=128}, @{Name='32x32.png'; Size=32})) {
  $out = New-Object System.Drawing.Bitmap($entry.Size, $entry.Size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $og = [System.Drawing.Graphics]::FromImage($out)
  $og.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $og.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $og.DrawImage($bmp, 0, 0, $entry.Size, $entry.Size)
  $out.Save((Join-Path $iconDir $entry.Name), [System.Drawing.Imaging.ImageFormat]::Png)
  $og.Dispose(); $out.Dispose()
}

# ICO with embedded PNG frames at 16, 32, 48, 128, and 256 pixels.
$frames = foreach ($frameSize in @(16, 32, 48, 128, 256)) {
  $frame = New-Object System.Drawing.Bitmap($frameSize, $frameSize, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $fg = [System.Drawing.Graphics]::FromImage($frame)
  $fg.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $fg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $fg.DrawImage($bmp, 0, 0, $frameSize, $frameSize)
  $stream = New-Object System.IO.MemoryStream
  $frame.Save($stream, [System.Drawing.Imaging.ImageFormat]::Png)
  [pscustomobject]@{Size=$frameSize; Bytes=$stream.ToArray()}
  $stream.Dispose(); $fg.Dispose(); $frame.Dispose()
}
$icoStream = New-Object System.IO.MemoryStream
$writer = New-Object System.IO.BinaryWriter($icoStream)
$writer.Write([UInt16]0); $writer.Write([UInt16]1); $writer.Write([UInt16]$frames.Count)
$offset = 6 + 16 * $frames.Count
foreach ($frame in $frames) {
  $dim = if ($frame.Size -eq 256) { [byte]0 } else { [byte]$frame.Size }
  $writer.Write($dim); $writer.Write($dim); $writer.Write([byte]0); $writer.Write([byte]0)
  $writer.Write([UInt16]1); $writer.Write([UInt16]32); $writer.Write([UInt32]$frame.Bytes.Length); $writer.Write([UInt32]$offset)
  $offset += $frame.Bytes.Length
}
foreach ($frame in $frames) { $writer.Write($frame.Bytes) }
[System.IO.File]::WriteAllBytes((Join-Path $iconDir 'icon.ico'), $icoStream.ToArray())
$writer.Dispose(); $icoStream.Dispose(); $format.Dispose(); $font.Dispose(); $textBrush.Dispose()
$outline.Dispose(); $case.Dispose(); $panel.Dispose(); $metal.Dispose(); $panelPath.Dispose(); $connectorPath.Dispose(); $bodyPath.Dispose(); $g.Dispose(); $bmp.Dispose()
