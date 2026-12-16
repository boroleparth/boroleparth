@echo off
rem Runs the agent. Double-click: runs until you press Ctrl+C in this window.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" agent.py %*
pause
