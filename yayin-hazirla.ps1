# KB TOPRAK - prepare the publish folder for Cloudflare Pages (direct upload)
# Usage (from this folder):
#   powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1
# Result: a fresh "yayin" folder that contains ONLY the files of the public site:
#   index.html (= kb-toprak.html without Google Fonts links), gizlilik.html,
#   manifest.webmanifest, sw.js, icons\*, _headers
# Then drag-and-drop the "yayin" folder into Cloudflare Pages (see docs\YAYIN.md).
# Safety: this script deletes and recreates ONLY the "yayin" folder next to it.
# NOTE: keep this file ASCII-only (Windows PowerShell 5.1 reads non-BOM files as ANSI).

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

# 2) Recreate yayin\ (only that folder, never anything else)
$resolvedOut = [IO.Path]::GetFullPath($out)
if ($resolvedOut -ne ($root + '\yayin')) { Fail ("unexpected output path: " + $resolvedOut) }
if (Test-Path -LiteralPath $resolvedOut) { Remove-Item -LiteralPath $resolvedOut -Recurse -Force }
New-Item -ItemType Directory -Path $resolvedOut | Out-Null
New-Item -ItemType Directory -Path (Join-Path $resolvedOut 'icons') | Out-Null

# 3) index.html = kb-toprak.html without third-party font requests
$html = [IO.File]::ReadAllText((Join-Path $root 'kb-toprak.html'), [Text.Encoding]::UTF8)
$before = $html.Length
$html = [Text.RegularExpressions.Regex]::Replace($html, '(?im)^[ \t]*<link\b[^>]*fonts\.(googleapis|gstatic)\.com[^>]*>[ \t]*\r?\n?', '')
if ($html -match 'fonts\.googleapis\.com|fonts\.gstatic\.com') { Fail "Google Fonts reference still present in index.html" }
if ($html -match '(?i)<(script|link|img|iframe)\b[^>]*\b(src|href)\s*=\s*"https?://') { Fail "index.html still loads an external resource (http/https src or href)" }
if ($html.Length -eq $before) { Write-Host "note: no Google Fonts link found in kb-toprak.html (nothing removed)" -ForegroundColor Yellow }
[IO.File]::WriteAllText((Join-Path $resolvedOut 'index.html'), $html, $utf8)

# 4) Other files, copied as-is
foreach ($f in @('gizlilik.html', 'manifest.webmanifest', 'sw.js')) {
  Copy-Item -LiteralPath (Join-Path $root $f) -Destination (Join-Path $resolvedOut $f)
}
foreach ($f in @('icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png', 'favicon.svg')) {
  Copy-Item -LiteralPath (Join-Path $root ('icons\' + $f)) -Destination (Join-Path $resolvedOut ('icons\' + $f))
}

# 5) Cloudflare Pages _headers (security headers + no-cache for the app shell and service worker)
$csp = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; " +
       "img-src 'self' data: blob:; font-src 'self'; connect-src 'self' https://*.supabase.co; " +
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

# 6) Reminders (warnings only)
$m = [Text.RegularExpressions.Regex]::Match($html, 'const ISLETME\s*=\s*\{[^}]*\}')
if ($m.Success -and $m.Value -match 'whatsapp:\s*""') {
  Write-Host "WARNING: ISLETME.whatsapp is empty -> the offer form cannot be sent. Fill ISLETME in kb-toprak.html before going live." -ForegroundColor Yellow
}
$priv = [IO.File]::ReadAllText((Join-Path $resolvedOut 'gizlilik.html'), [Text.Encoding]::UTF8)
if ($priv -match '\[Unvan\]|\[Adres\]|\[E-posta\]') {
  Write-Host "WARNING: gizlilik.html still has [Unvan]/[Adres]/[E-posta] placeholders (legal review pending)." -ForegroundColor Yellow
}

# 7) Summary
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
Write-Host "OK - upload the 'yayin' folder to Cloudflare Pages." -ForegroundColor Green
