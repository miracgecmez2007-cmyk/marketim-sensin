# KB TOPRAK – günlük uydu güncellemesi için Windows Görev Zamanlayıcı görevi oluşturur.
# Bu betik KENDİLİĞİNDEN ÇALIŞMAZ; yalnızca siz çalıştırdığınızda görevi oluşturur.
#
# Kullanım (PowerShell, kb-toprak-model klasöründe):
#   powershell -ExecutionPolicy Bypass -File araclar\uydu_gorevi_olustur.ps1            # her gün 06:30
#   powershell -ExecutionPolicy Bypass -File araclar\uydu_gorevi_olustur.ps1 -Saat 07:15
# Kaldırmak için:
#   Unregister-ScheduledTask -TaskName "KB TOPRAK uydu guncellemesi" -Confirm:$false
param([string]$Saat = "06:30")

$proje = Split-Path -Parent $PSScriptRoot
$python = Join-Path $proje ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Python ortamı bulunamadı: $python" }

$eylem = New-ScheduledTaskAction -Execute $python -Argument "-m uydu.gunluk" -WorkingDirectory $proje
$tetik = New-ScheduledTaskTrigger -Daily -At $Saat
# Bilgisayar o saatte kapalıysa açıldığında çalışır; ağ yoksa bekler
$ayar = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName "KB TOPRAK uydu guncellemesi" -Action $eylem -Trigger $tetik -Settings $ayar `
    -Description "Tarlalar için yeni Sentinel-1/2 görüntülerini işler (python -m uydu.gunluk). Log: logs\uydu.log" | Out-Null
Write-Host "Görev oluşturuldu: her gün $Saat. Log: $proje\logs\uydu.log"
