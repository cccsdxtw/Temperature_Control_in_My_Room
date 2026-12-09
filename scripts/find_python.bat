@echo off
set "PYEXE="
set "PYARGS="

where py >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 (
    set "PYEXE=py"
    set "PYARGS=-3"
    exit /b 0
  )
)

where python >nul 2>&1
if not errorlevel 1 (
  for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined PYEXE (
      echo %%P | findstr /i "\\WindowsApps\\" >nul
      if errorlevel 1 (
        "%%P" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
        if not errorlevel 1 set "PYEXE=%%P"
      )
    )
  )
)
if defined PYEXE exit /b 0

for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do (
  if not defined PYEXE if exist "%%~D\python.exe" (
    "%%~D\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYEXE=%%~D\python.exe"
  )
)
if defined PYEXE exit /b 0

for /d %%D in ("%ProgramFiles%\Python3*") do (
  if not defined PYEXE if exist "%%~D\python.exe" (
    "%%~D\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYEXE=%%~D\python.exe"
  )
)
if defined PYEXE exit /b 0

exit /b 1
