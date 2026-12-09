@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo   Answer Overlay - Install Dependencies
echo ========================================
echo.

set "PY="
where py >nul 2>nul
if errorlevel 1 goto try_python

py -3.11 -c "import sys" >nul 2>nul
if errorlevel 1 goto use_py3
set "PY=py -3.11"
goto have_py

:use_py3
set "PY=py -3"
goto have_py

:try_python
where python >nul 2>nul
if errorlevel 1 goto no_python
set "PY=python"

:have_py
if exist ".venv\Scripts\python.exe" goto check_version
echo Creating virtual environment...
%PY% -m venv .venv
if errorlevel 1 goto venv_error

:check_version
".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if (3, 10) <= sys.version_info[:2] < (3, 13) else 1)"
if errorlevel 1 goto version_error

echo Installing dependencies. The first run downloads about 150-300 MB...
echo.
".venv\Scripts\python.exe" -m pip install -r requirements.txt --index-url https://pypi.org/simple --no-cache-dir --timeout 60
if errorlevel 1 goto try_mirror
goto verify

:try_mirror
echo.
echo Official PyPI failed. Trying the Tsinghua mirror...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --index-url https://pypi.tuna.tsinghua.edu.cn/simple --no-cache-dir --timeout 60
if errorlevel 1 goto install_error

:verify
echo.
echo Checking imports...
".venv\Scripts\python.exe" -c "import customtkinter, rapidocr_onnxruntime, mss, requests, PIL, numpy, cv2, onnxruntime; print('All dependencies are ready.')"
if errorlevel 1 goto verify_error

echo.
echo ========================================
echo   Installation complete.
echo   Next: double-click run.bat
echo ========================================
echo.
pause
exit /b 0

:no_python
echo [ERROR] Python not found.
echo Install Python 3.10 - 3.12 and check "Add Python to PATH".
echo Download: https://www.python.org/downloads/windows/
pause
exit /b 1

:venv_error
echo [ERROR] Failed to create the virtual environment.
pause
exit /b 1

:version_error
echo [ERROR] Python 3.10 - 3.12 is required.
echo Delete the .venv folder, install Python 3.11, then run this script again.
pause
exit /b 1

:install_error
echo [ERROR] Dependency installation failed. See the messages above.
pause
exit /b 1

:verify_error
echo [ERROR] Import check failed. Delete .venv and run install.bat again.
pause
exit /b 1
