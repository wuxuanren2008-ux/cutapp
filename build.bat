@echo off
rem build.bat - build a single-file CutApp.exe with PyInstaller.
rem Requires Python 3.10+ with PyInstaller installed (pip install pyinstaller).
cd /d "%~dp0"
python -m PyInstaller --onefile --console --name CutApp --clean --noconfirm cutapp.py
if exist "dist\CutApp.exe" echo [OK] dist\CutApp.exe
