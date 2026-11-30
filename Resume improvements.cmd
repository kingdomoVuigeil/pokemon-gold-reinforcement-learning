@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m v2.control resume
".venv\Scripts\python.exe" -m v2.pipeline
pause
