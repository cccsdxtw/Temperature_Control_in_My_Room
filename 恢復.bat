@echo off
call "%~dp0scripts\launch.bat" --resume
if errorlevel 1 pause
exit /b %ERRORLEVEL%
