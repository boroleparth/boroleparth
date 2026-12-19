@echo off
rem Opens the game so you can play by hand and see the state the agent reads.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" state.py %*
pause
