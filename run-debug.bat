@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto launch
echo Dependencies are not installed. Please run install.bat first.
pause
exit /b 1
:launch
".venv\Scripts\python.exe" "app.py"
echo.
echo Program exited. Check the messages above and logs\app.log.
pause
