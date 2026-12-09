@echo off
call "%~dp0scripts\launch.bat" --pause
if errorlevel 1 pause
exit /b %ERRORLEVEL%
