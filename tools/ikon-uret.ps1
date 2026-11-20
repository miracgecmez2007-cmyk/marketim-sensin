# KB TOPRAK - PWA icon generator (offline, uses System.Drawing; no internet needed)
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\ikon-uret.ps1
# Writes into ..\icons : icon-192.png, icon-512.png, icon-maskable-512.png,
#                        apple-touch-icon.png (180), favicon.svg
# Design (green-black theme): near-black green #04170C background, filled lime
# leaf #A3E635 with a dark vein (leaf outline = the inline SVG "leaf" icon path,
# viewBox 0 0 24 24, closed and filled so it stays readable at small sizes).
# NOTE: keep this file ASCII-only (Windows PowerShell 5.1 reads non-BOM files as ANSI).

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $root 'icons'
if (-not (Test-Path -LiteralPath $out)) { New-Item -ItemType Directory -Path $out | Out-Null }

$green = [System.Drawing.Color]::FromArgb(255, 0x04, 0x17, 0x0C)   # background (theme --bg dark)
$lime = [System.Drawing.Color]::FromArgb(255, 0xA3, 0xE6, 0x35)    # leaf (theme --chart-kb dark)

# Leaf mark in 24-unit space (filled):
#   M6 18 C6 11 10.5 6 19 6   C19 14.5 14 19 7 19   Z      vein: M6 18 L15.5 8.5
function Add-Leaf([System.Drawing.Graphics]$g, [double]$size, [double]$scale) {
  # scale: 1.0 = same proportions as the 24x24 SVG; smaller values shrink around the leaf center
  $u = $size / 24.0
  $cx = 12.5; $cy = 12.5
  $map = {
    param($x, $y)
    New-Object System.Drawing.PointF ([single](($cx + ($x - $cx) * $scale) * $u)), ([single](($cy + ($y - $cy) * $scale) * $u))
  }
  $p = New-Object System.Drawing.Drawing2D.GraphicsPath
  $p.AddBezier((& $map 6 18), (& $map 6 11), (& $map 10.5 6), (& $map 19 6))
  $p.AddBezier((& $map 19 6), (& $map 19 14.5), (& $map 14 19), (& $map 7 19))
  $p.CloseFigure()
  $fill = New-Object System.Drawing.SolidBrush ($lime)
  $g.FillPath($fill, $p)
  # rounded outline in the same lime softens the sharp tips
  $edge = New-Object System.Drawing.Pen ($lime, [single](1.2 * $u * $scale))
  $edge.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round
  $g.DrawPath($edge, $p)
  # short lime stem out of the leaf base
  $stem = New-Object System.Drawing.Pen ($lime, [single](1.6 * $u * $scale))
  $stem.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
  $stem.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
  $g.DrawLine($stem, (& $map 7 17.6), (& $map 4.6 20))
  # thin dark vein inside the leaf
  $vein = New-Object System.Drawing.Pen ($green, [single](1.1 * $u * $scale))
  $vein.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
  $vein.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
  $g.DrawLine($vein, (& $map 7.8 16.6), (& $map 14.8 9.4))
  $p.Dispose(); $fill.Dispose(); $edge.Dispose(); $stem.Dispose(); $vein.Dispose()
}

function New-Icon([string]$name, [int]$size, [bool]$rounded, [double]$leafScale) {
  $bmp = New-Object System.Drawing.Bitmap ($size, $size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
  $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
  $g.Clear([System.Drawing.Color]::Transparent)
  $brush = New-Object System.Drawing.SolidBrush ($green)
  if ($rounded) {
    # rx = 6/24 of the size, like the inline favicon
    $r = [single]($size * 6.0 / 24.0); $d = $r * 2; $s = [single]$size
    $rp = New-Object System.Drawing.Drawing2D.GraphicsPath
    $rp.AddArc(0, 0, $d, $d, 180, 90)
    $rp.AddArc($s - $d, 0, $d, $d, 270, 90)
    $rp.AddArc($s - $d, $s - $d, $d, $d, 0, 90)
    $rp.AddArc(0, $s - $d, $d, $d, 90, 90)
    $rp.CloseFigure()
    $g.FillPath($brush, $rp)
    $rp.Dispose()
  } else {
    $g.FillRectangle($brush, 0, 0, $size, $size)
  }
  $brush.Dispose()
  Add-Leaf $g $size $leafScale
  $g.Dispose()
  $file = Join-Path $out $name
  $bmp.Save($file, [System.Drawing.Imaging.ImageFormat]::Png)
  $bmp.Dispose()
  Write-Host ("written: icons\" + $name + " (" + (Get-Item -LiteralPath $file).Length + " bytes)")
}

# "any" icons: rounded square, transparent corners
New-Icon 'icon-192.png' 192 $true 1.0
New-Icon 'icon-512.png' 512 $true 1.0
# maskable: full-bleed square, leaf shrunk to stay inside the 80% safe zone
New-Icon 'icon-maskable-512.png' 512 $false 0.78
# iOS adds its own rounded mask and turns transparency black -> full-bleed square
New-Icon 'apple-touch-icon.png' 180 $false 0.9

$svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="#04170C"/><path d="M6 18c0-7 4.5-12 13-12 0 8.5-5 13-12 13z" fill="#A3E635" stroke="#A3E635" stroke-width="1.2" stroke-linejoin="round"/><path d="M7 17.6L4.6 20" stroke="#A3E635" stroke-width="1.6" stroke-linecap="round"/><path d="M7.8 16.6l7-7.2" stroke="#04170C" stroke-width="1.1" stroke-linecap="round"/></svg>'
[System.IO.File]::WriteAllText((Join-Path $out 'favicon.svg'), $svg + "`n", (New-Object System.Text.UTF8Encoding($false)))
Write-Host "written: icons\favicon.svg"
