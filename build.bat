@echo off
rem build.bat - build single-file CutApp.exe and UnblockAI.exe with PyInstaller.
rem Requires Python 3.10+ with PyInstaller installed (pip install pyinstaller).
cd /d "%~dp0"
python -m PyInstaller --onefile --console --name CutApp --clean --noconfirm cutapp.py
python -m PyInstaller --onefile --console --name UnblockAI --clean --noconfirm unblock_ai.py
if exist "dist\CutApp.exe" echo [OK] dist\CutApp.exe
if exist "dist\UnblockAI.exe" echo [OK] dist\UnblockAI.exe
