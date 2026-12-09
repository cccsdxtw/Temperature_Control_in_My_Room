@echo off
call "%~dp0scripts\launch.bat" --setup
if errorlevel 1 pause
exit /b %ERRORLEVEL%
