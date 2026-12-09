@echo off
where winget >nul 2>&1
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0say.ps1" -Name InstallingPython
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
exit /b %ERRORLEVEL%
