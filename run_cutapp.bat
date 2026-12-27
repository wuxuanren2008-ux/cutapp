@echo off
rem run_cutapp.bat - double-click launcher: resident screen switcher.
rem Hotkey Ctrl+Alt+X brings the LockDown window to the front.
cd /d "%~dp0"
set "PY=C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -I -B -X utf8 cutapp.py --target "LockDown" --key ctrl+alt+x
pause
