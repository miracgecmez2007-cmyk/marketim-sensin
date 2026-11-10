# Simple local web server for this folder: http://localhost:3000
# Usage: double-click Sunucuyu-Baslat.bat, or run:
#   powershell -NoProfile -ExecutionPolicy Bypass -File serve.ps1 [-Port 3000]
# Stop with Ctrl+C or by closing the window.
param([int]$Port = 3000)

$root = (Resolve-Path -LiteralPath $PSScriptRoot).Path.TrimEnd('\')
$mime = @{
  '.html'='text/html; charset=utf-8'; '.htm'='text/html; charset=utf-8'; '.css'='text/css; charset=utf-8'
  '.js'='text/javascript; charset=utf-8'; '.json'='application/json; charset=utf-8'; '.md'='text/plain; charset=utf-8'
  '.txt'='text/plain; charset=utf-8'; '.csv'='text/csv; charset=utf-8'; '.svg'='image/svg+xml'
  '.png'='image/png'; '.jpg'='image/jpeg'; '.jpeg'='image/jpeg'; '.gif'='image/gif'; '.webp'='image/webp'
  '.ico'='image/x-icon'; '.pdf'='application/pdf'; '.woff2'='font/woff2'; '.woff'='font/woff'
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$Port/")
try { $listener.Start() } catch {
  Write-Host "Port $Port could not be opened (it may already be in use): $($_.Exception.Message)" -ForegroundColor Red
  exit 1
}
Write-Host "Server running: http://localhost:$Port/  (folder: $root)" -ForegroundColor Green
Write-Host "Press Ctrl+C or close this window to stop."

try {
  while ($listener.IsListening) {
    $ctx = $listener.GetContext()
    $req = $ctx.Request; $res = $ctx.Response
    try {
      $isHead = $req.HttpMethod -eq 'HEAD'
      if (-not $isHead -and $req.HttpMethod -ne 'GET') {
        $res.StatusCode = 405; $res.Headers.Add('Allow', 'GET, HEAD')
        Write-Host ("405 " + $req.HttpMethod + " " + $req.Url.AbsolutePath) -ForegroundColor Yellow
        continue
      }
      $rel = [Uri]::UnescapeDataString($req.Url.AbsolutePath).TrimStart('/').Replace('/', '\')
      $path = [IO.Path]::GetFullPath((Join-Path $root $rel))
      # Only files inside the folder; never hidden entries such as .claude or .git
      $inside = ($path -eq $root) -or $path.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)
      $hidden = @($path.Substring([Math]::Min($root.Length, $path.Length)).Split('\') | Where-Object { $_.StartsWith('.') }).Count -gt 0
      if (-not $inside -or $hidden) {
        $res.StatusCode = 403; $path = $null
        Write-Host ("403 " + $req.Url.AbsolutePath) -ForegroundColor Yellow
      } elseif (Test-Path -LiteralPath $path -PathType Container) {
        $path = Join-Path $path 'index.html'
      }
      if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) {
        $ext = [IO.Path]::GetExtension($path).ToLowerInvariant()
        $res.ContentType = $(if ($mime.ContainsKey($ext)) { $mime[$ext] } else { 'application/octet-stream' })
        $res.Headers.Add('Cache-Control', 'no-store')
        if ($isHead) {
          $res.ContentLength64 = (Get-Item -LiteralPath $path).Length
        } else {
          $bytes = [IO.File]::ReadAllBytes($path)
          $res.ContentLength64 = $bytes.Length
          $res.OutputStream.Write($bytes, 0, $bytes.Length)
        }
        Write-Host ("200 " + $req.HttpMethod + " " + $req.Url.AbsolutePath)
      } elseif ($res.StatusCode -ne 403) {
        $res.StatusCode = 404
        $res.ContentType = 'text/plain; charset=utf-8'
        if (-not $isHead) {
          $msg = [Text.Encoding]::UTF8.GetBytes('404 - not found')
          $res.OutputStream.Write($msg, 0, $msg.Length)
        }
        Write-Host ("404 " + $req.Url.AbsolutePath) -ForegroundColor Yellow
      }
    } catch {
      Write-Host ("ERROR " + $_.Exception.Message) -ForegroundColor Red
      try { $res.StatusCode = 500 } catch {}
    } finally {
      $res.Close()
    }
  }
} finally {
  $listener.Stop()
}
