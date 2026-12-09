@echo off
cd /d "%~dp0\.."
chcp 65001 >nul
call "%~dp0find_python.bat"
if not defined PYEXE (
  call "%~dp0install_python.bat"
  call "%~dp0find_python.bat"
)
if not defined PYEXE (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0say.ps1" -Name NeedPython
  exit /b 0
)
"%PYEXE%" %PYARGS% "%~dp0start_here.py" %*
exit /b %ERRORLEVEL%
