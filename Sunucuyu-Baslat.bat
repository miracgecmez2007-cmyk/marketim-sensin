@echo off
title Yerel sunucu - http://localhost:3000
cd /d "%~dp0"
start "" http://localhost:3000/
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0serve.ps1" -Port 3000
pause
