@echo off
if exist "%~dp0reports\index.html" (
  start "" "%~dp0reports\index.html"
) else (
  echo The first full training evaluation is still running. Results will appear here afterward.
  pause
)
