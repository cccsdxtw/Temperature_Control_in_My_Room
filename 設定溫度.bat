@echo off
call "%~dp0scripts\launch.bat" --settings
if errorlevel 1 pause
exit /b %ERRORLEVEL%
