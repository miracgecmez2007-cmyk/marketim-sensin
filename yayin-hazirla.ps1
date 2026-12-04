# KB TOPRAK - prepare the publish folder for Cloudflare Pages (direct upload)
# Usage (from this folder):
#   Real launch:  powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1
#   Preview only: powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1 -Taslak
# Result: a fresh "yayin" folder that contains ONLY the files of the public site:
#   index.html (= kb-toprak.html without Google Fonts links), gizlilik.html,
#   manifest.webmanifest, sw.js, icons\*, _headers
# Then drag-and-drop the "yayin" folder into Cloudflare Pages (see docs\YAYIN.md).
# Launch guard: without -Taslak the script STOPS (exit 1, yayin\ is not created or changed) while
#   - gizlilik.html still has the TASLAK banner or [bracket] placeholders (span class="ph"), or
#   - ISLETME.whatsapp in kb-toprak.html is filled but not digits only (10-15 digits, country code).
# An EMPTY ISLETME.whatsapp is only a warning (owner decision: filled later; the app hides the offer buttons).
# With -Taslak it builds anyway, prints a warning and adds a red "Onizleme surumu" ribbon
# (plus noindex) to yayin\index.html and yayin\gizlilik.html, so a draft is never mistaken for the real site.
# Safety: this script deletes and recreates ONLY the "yayin" folder next to it.
# NOTE: keep this file ASCII-only (Windows PowerShell 5.1 reads non-BOM files as ANSI).

param([switch]$Taslak)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $PSScriptRoot).Path.TrimEnd('\')
$out = Join-Path $root 'yayin'
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Fail([string]$msg) {
  Write-Host ("ERROR: " + $msg) -ForegroundColor Red
  exit 1
}

# 1) Required source files
$required = @(
  'kb-toprak.html', 'gizlilik.html', 'manifest.webmanifest', 'sw.js',
  'icons\icon-192.png', 'icons\icon-512.png', 'icons\icon-maskable-512.png',
  'icons\apple-touch-icon.png', 'icons\favicon.svg'
)
$missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $root $_) -PathType Leaf) })
if ($missing.Count -gt 0) {
  Fail ("required file(s) missing: " + ($missing -join ', ') + "`n       (icons can be regenerated with tools\ikon-uret.ps1)")
}

# 1b) Launch guard (checked on the source files, before anything is written)
$srcHtml = [IO.File]::ReadAllText((Join-Path $root 'kb-toprak.html'), [Text.Encoding]::UTF8)
$srcPriv = [IO.File]::ReadAllText((Join-Path $root 'gizlilik.html'), [Text.Encoding]::UTF8)
$problems = @()
$warnings = @()
if ($srcPriv -cmatch 'TASLAK') {
  $problems += 'gizlilik.html still shows the "TASLAK" banner (remove it after the legal review).'
}
if ($srcPriv -match '\[Unvan\]|\[Adres\]|\[E-posta\]') {
  $problems += 'gizlilik.html still has [Unvan] / [Adres] / [E-posta] placeholders.'
}
$ph = @([Text.RegularExpressions.Regex]::Matches($srcPriv, '<span class="ph">([^<]*)</span>') | ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique)
if ($ph.Count -gt 0) {
  $problems += ('gizlilik.html still has ' + $ph.Count + ' bracket placeholder(s): ' + ($ph -join ', '))
}
$isl = [Text.RegularExpressions.Regex]::Match($srcHtml, 'const ISLETME\s*=\s*\{[^}]*\}')
if (-not $isl.Success) {
  $problems += 'const ISLETME = { ... } not found in kb-toprak.html.'
} else {
  $wa = [Text.RegularExpressions.Regex]::Match($isl.Value, 'whatsapp\s*:\s*"([^"]*)"')
  if (-not $wa.Success -or $wa.Groups[1].Value.Trim() -eq '') {
    # Owner decision: WhatsApp may be filled later (the app hides the offer buttons while it is empty) -> warning only
    $warnings += 'ISLETME.whatsapp in kb-toprak.html is empty -> the app hides the offer buttons until it is filled.'
  } elseif ($wa.Groups[1].Value -notmatch '^\d{10,15}$') {
    $problems += ('ISLETME.whatsapp must be digits only with country code (e.g. 905xxxxxxxxx), found: "' + $wa.Groups[1].Value + '"')
  }
}
foreach ($w in $warnings) { Write-Host ("WARNING: " + $w) -ForegroundColor Yellow }
if ($problems.Count -gt 0) {
  if (-not $Taslak) {
    Write-Host ""
    Write-Host "ERROR: not ready for the real launch - nothing was built (yayin\ not created or changed):" -ForegroundColor Red
    foreach ($p in $problems) { Write-Host ("  - " + $p) -ForegroundColor Red }
    Write-Host "Fix the items above (see docs\YAYIN.md), or build a clearly marked preview with -Taslak." -ForegroundColor Red
    exit 1
  }
  Write-Host ""
  Write-Host "################################################################" -ForegroundColor Yellow
  Write-Host "#  PREVIEW BUILD (-Taslak) - NOT THE REAL SITE                 #" -ForegroundColor Yellow
  Write-Host "#  A red 'Onizleme surumu' ribbon is added to every page.       #" -ForegroundColor Yellow
  Write-Host "#  Do NOT announce this address to farmers.                    #" -ForegroundColor Yellow
  Write-Host "################################################################" -ForegroundColor Yellow
  foreach ($p in $problems) { Write-Host ("  open: " + $p) -ForegroundColor Yellow }
  Write-Host ""
} elseif ($Taslak) {
  Write-Host "note: all launch checks pass; -Taslak still marks this build as a preview." -ForegroundColor Yellow
}

# Preview marking (ASCII source; Turkish letters as HTML entities)
# Static block at the very top (does not cover the app header); a tiny script keeps the
# "[Onizleme]" title prefix when the app changes document.title on route changes.
$ribbon = '<div role="note" style="position:relative;z-index:2147483647;' +
          'background:#B91C1C;color:#fff;font:700 14px/1.35 system-ui,sans-serif;text-align:center;padding:6px 8px;' +
          'letter-spacing:.03em">' +
          '&Ouml;nizleme s&uuml;r&uuml;m&uuml; &mdash; ger&ccedil;ek yay&#305;n de&#287;ildir</div>' +
          '<script>(function(){var P="["+String.fromCharCode(214)+"nizleme] ";function f(){if(document.title.indexOf(P)!==0)document.title=P+document.title;}' +
          'var t=document.querySelector("title");if(t&&window.MutationObserver)new MutationObserver(f).observe(t,{childList:true,characterData:true,subtree:true});' +
          'document.addEventListener("DOMContentLoaded",f);})();</script>'
function Add-PreviewMark([string]$page, [string]$name) {
  $re = New-Object Text.RegularExpressions.Regex('<body\b[^>]*>', 'IgnoreCase')
  if (-not $re.IsMatch($page)) { Fail ("no <body> tag in " + $name + " - cannot add the preview ribbon") }
  $page = $re.Replace($page, ('$0' + "`n" + $script:ribbon), 1)
  $page = ([Text.RegularExpressions.Regex]'<title>').Replace($page, '<title>[&Ouml;nizleme] ', 1)
  $page = ([Text.RegularExpressions.Regex]'(?i)</head>').Replace($page, '<meta name="robots" content="noindex, nofollow">' + "`n</head>", 1)
  return $page
}

# 2) Recreate yayin\ (only that folder, never anything else)
$resolvedOut = [IO.Path]::GetFullPath($out)
if ($resolvedOut -ne ($root + '\yayin')) { Fail ("unexpected output path: " + $resolvedOut) }
if (Test-Path -LiteralPath $resolvedOut) { Remove-Item -LiteralPath $resolvedOut -Recurse -Force }
New-Item -ItemType Directory -Path $resolvedOut | Out-Null
New-Item -ItemType Directory -Path (Join-Path $resolvedOut 'icons') | Out-Null

# 3) index.html = kb-toprak.html without third-party font requests
$html = $srcHtml
$before = $html.Length
$html = [Text.RegularExpressions.Regex]::Replace($html, '(?im)^[ \t]*<link\b[^>]*fonts\.(googleapis|gstatic)\.com[^>]*>[ \t]*\r?\n?', '')
if ($html -match 'fonts\.googleapis\.com|fonts\.gstatic\.com') { Fail "Google Fonts reference still present in index.html" }
if ($html -match '(?i)<(script|link|img|iframe)\b[^>]*\b(src|href)\s*=\s*"https?://') { Fail "index.html still loads an external resource (http/https src or href)" }
if ($html.Length -eq $before) { Write-Host "note: no Google Fonts link found in kb-toprak.html (nothing removed)" -ForegroundColor Yellow }
if ($Taslak) { $html = Add-PreviewMark $html 'index.html' }
[IO.File]::WriteAllText((Join-Path $resolvedOut 'index.html'), $html, $utf8)

# 4) gizlilik.html (preview ribbon only with -Taslak), other files copied as-is
$priv = $srcPriv
if ($Taslak) { $priv = Add-PreviewMark $priv 'gizlilik.html' }
[IO.File]::WriteAllText((Join-Path $resolvedOut 'gizlilik.html'), $priv, $utf8)
foreach ($f in @('manifest.webmanifest', 'sw.js')) {
  Copy-Item -LiteralPath (Join-Path $root $f) -Destination (Join-Path $resolvedOut $f)
}
foreach ($f in @('icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png', 'favicon.svg')) {
  Copy-Item -LiteralPath (Join-Path $root ('icons\' + $f)) -Destination (Join-Path $resolvedOut ('icons\' + $f))
}

# 5) Cloudflare Pages _headers (security headers + no-cache for the app shell and service worker)
$csp = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; " +
       "img-src 'self' data: blob:; font-src 'self'; connect-src 'self' https://*.supabase.co https://api.open-meteo.com; " +
       "manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
$headers = @(
  '/*',
  '  X-Content-Type-Options: nosniff',
  '  Referrer-Policy: strict-origin-when-cross-origin',
  '  Permissions-Policy: camera=(), microphone=(), geolocation=()',
  '  X-Frame-Options: DENY',
  ('  Content-Security-Policy: ' + $csp),
  '',
  '/',
  '  Cache-Control: no-cache',
  '',
  '/index.html',
  '  Cache-Control: no-cache',
  '',
  '/sw.js',
  '  Cache-Control: no-cache',
  ''
) -join "`n"
[IO.File]::WriteAllText((Join-Path $resolvedOut '_headers'), $headers, $utf8)

# 6) Summary
Write-Host ""
Write-Host ("Publish folder: " + $resolvedOut) -ForegroundColor Green
$files = Get-ChildItem -LiteralPath $resolvedOut -Recurse -File | Sort-Object FullName
$total = 0
foreach ($f in $files) {
  $rel = $f.FullName.Substring($resolvedOut.Length + 1)
  Write-Host ("  {0,-32} {1,10:N0} bytes" -f $rel, $f.Length)
  $total += $f.Length
}
Write-Host ("  {0} files, total {1:N0} bytes ({2:N1} KB)" -f $files.Count, $total, ($total / 1KB))
$expected = @('index.html', 'gizlilik.html', 'manifest.webmanifest', 'sw.js', '_headers') + @($required | Where-Object { $_ -like 'icons\*' })
$absent = @($expected | Where-Object { -not (Test-Path -LiteralPath (Join-Path $resolvedOut $_) -PathType Leaf) })
if ($absent.Count -gt 0) { Fail ("output incomplete: " + ($absent -join ', ')) }
if ($Taslak) {
  Write-Host "PREVIEW build ready (-Taslak): pages carry the 'Onizleme surumu' ribbon. Use only for internal testing." -ForegroundColor Yellow
} else {
  Write-Host "OK - upload the 'yayin' folder to Cloudflare Pages." -ForegroundColor Green
}
