# KB TOPRAK - PWA icon generator (offline, uses System.Drawing; no internet needed)
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\ikon-uret.ps1
# Writes into ..\icons : icon-192.png, icon-512.png, icon-maskable-512.png,
#                        apple-touch-icon.png (180), favicon.svg
# Design: forest green #1F5E3B background with the app's white leaf mark
# (same path as the inline SVG "leaf" icon, viewBox 0 0 24 24).
# NOTE: keep this file ASCII-only (Windows PowerShell 5.1 reads non-BOM files as ANSI).

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $root 'icons'
if (-not (Test-Path -LiteralPath $out)) { New-Item -ItemType Directory -Path $out | Out-Null }

$green = [System.Drawing.Color]::FromArgb(255, 0x1F, 0x5E, 0x3B)
$white = [System.Drawing.Color]::White

# Leaf mark in 24-unit space:
#   M6 18 C6 11 10.5 6 19 6   C19 14.5 14 19 7 19   and   M6 18 L12 12
function Add-Leaf([System.Drawing.Graphics]$g, [double]$size, [double]$scale) {
  # scale: 1.0 = same proportions as the 24x24 SVG; smaller values shrink around the leaf center
  $u = $size / 24.0
  $cx = 12.5; $cy = 12.5
  $map = {
    param($x, $y)
    New-Object System.Drawing.PointF ([single](($cx + ($x - $cx) * $scale) * $u)), ([single](($cy + ($y - $cy) * $scale) * $u))
  }
  $pen = New-Object System.Drawing.Pen ($white, [single](1.8 * $u * $scale))
  $pen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
  $pen.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
  $pen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round

  $p = New-Object System.Drawing.Drawing2D.GraphicsPath
  $p.AddBezier((& $map 6 18), (& $map 6 11), (& $map 10.5 6), (& $map 19 6))
  $p.AddBezier((& $map 19 6), (& $map 19 14.5), (& $map 14 19), (& $map 7 19))
  $g.DrawPath($pen, $p)
  $g.DrawLine($pen, (& $map 6 18), (& $map 12 12))
  $p.Dispose(); $pen.Dispose()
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

$svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="#1F5E3B"/><path d="M6 18c0-7 4.5-12 13-12 0 8.5-5 13-12 13M6 18l6-6" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
[System.IO.File]::WriteAllText((Join-Path $out 'favicon.svg'), $svg + "`n", (New-Object System.Text.UTF8Encoding($false)))
Write-Host "written: icons\favicon.svg"
