@echo off
setlocal
set "PATH=%PATH%;%~dp0git\cmd"
"%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0plugins\math-research-workflow\scripts\math_harness.py" %*
exit /b %errorlevel%
