@echo off
call "%~dp0scripts\launch.bat" --remove-startup
if errorlevel 1 pause
exit /b %ERRORLEVEL%
