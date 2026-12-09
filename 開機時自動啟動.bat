@echo off
call "%~dp0scripts\launch.bat" --startup
if errorlevel 1 pause
exit /b %ERRORLEVEL%
