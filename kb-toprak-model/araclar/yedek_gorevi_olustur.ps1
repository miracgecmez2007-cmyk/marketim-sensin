# KB TOPRAK – günlük yedek için Windows Görev Zamanlayıcı görevi oluşturur.
# Bu betik KENDİLİĞİNDEN ÇALIŞMAZ; yalnızca siz çalıştırdığınızda görevi oluşturur.
#
# Kullanım (PowerShell, kb-toprak-model klasöründe):
#   powershell -ExecutionPolicy Bypass -File araclar\yedek_gorevi_olustur.ps1            # her gün 06:00
#   powershell -ExecutionPolicy Bypass -File araclar\yedek_gorevi_olustur.ps1 -Saat 23:30
# Kaldırmak için:
#   Unregister-ScheduledTask -TaskName "KB TOPRAK gunluk yedek" -Confirm:$false
param([string]$Saat = "06:00")

$proje = Split-Path -Parent $PSScriptRoot
$python = Join-Path $proje ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Python ortamı bulunamadı: $python" }

$eylem = New-ScheduledTaskAction -Execute $python -Argument "-m araclar.yedekle" -WorkingDirectory $proje
$tetik = New-ScheduledTaskTrigger -Daily -At $Saat
# Bilgisayar o saatte kapalıysa açıldığında çalışır
$ayar = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "KB TOPRAK gunluk yedek" -Action $eylem -Trigger $tetik -Settings $ayar `
    -Description "Veritabanı ve model dosyalarını yedekler (python -m araclar.yedekle). Yedekler: yedekler\, log: logs\yedek.log" | Out-Null
Write-Host "Görev oluşturuldu: her gün $Saat. Yedekler: $proje\yedekler  Log: $proje\logs\yedek.log"
