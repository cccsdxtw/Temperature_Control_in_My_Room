@echo off
call "%~dp0scripts\launch.bat" %*
if errorlevel 1 pause
exit /b %ERRORLEVEL%
