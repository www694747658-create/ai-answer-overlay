@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto launch
echo Dependencies are not installed. Please run install.bat first.
pause
exit /b 1
:launch
start "" ".venv\Scripts\pythonw.exe" "app.py"
