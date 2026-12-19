@echo off
rem Double-click this once. It creates the Python environment, installs the
rem packages, and runs the setup check. Safe to run again at any time.
cd /d "%~dp0"
echo === Pokemon agent setup ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10+ from python.org
  echo and tick "Add python.exe to PATH" during the install.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating the virtual environment...
  python -m venv .venv
  if errorlevel 1 (
    echo Could not create the virtual environment.
    pause
    exit /b 1
  )
)
echo Installing packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Package install failed. See the messages above.
  pause
  exit /b 1
)
echo.
echo Running the setup check...
".venv\Scripts\python.exe" check_setup.py
echo.
pause
