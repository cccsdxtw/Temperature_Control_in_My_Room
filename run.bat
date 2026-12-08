@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 請先依 README 建立 .venv 並安裝套件。
  exit /b 1
)
".venv\Scripts\python.exe" -m roomfan run
if errorlevel 1 pause
