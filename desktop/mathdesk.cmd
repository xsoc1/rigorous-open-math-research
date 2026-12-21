@echo off
setlocal
set "PATH=%PATH%;%~dp0git\cmd"
"%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0cli\mathdesk.py" %*
exit /b %errorlevel%
