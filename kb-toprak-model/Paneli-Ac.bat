@echo off
rem KB TOPRAK - yerel yonetim panelini acar (yalnizca bu bilgisayar: http://127.0.0.1:8077/panel)
rem Pencereyi kapatinca servis de kapanir.
title KB TOPRAK model servisi - http://127.0.0.1:8077/panel
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python ortami bulunamadi: .venv  README "Kurulum" bolumune bakin.
  pause
  exit /b 1
)
start "" /b cmd /c "timeout /t 4 /nobreak >nul & start "" http://127.0.0.1:8077/panel"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8077
pause
