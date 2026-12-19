@echo off
REM SYNWAVE-TEST - written by SYNWAVE-DOCS/tools/sync_ci_tools.py
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"
python -m synwave_sim
if errorlevel 1 exit /b 1
