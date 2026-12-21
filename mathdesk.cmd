@echo off
setlocal
py -3 -I -B -X utf8 "%~dp0cli\mathdesk.py" %*
exit /b %errorlevel%
