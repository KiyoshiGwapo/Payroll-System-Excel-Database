@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo .venv not found. Run: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
  pause & exit /b 1
)
if not exist "data\HR_PAYROLL_DATABASE.xlsx" (
  echo No database yet - creating it...
  set PYTHONPATH=src
  .venv\Scripts\python -m scripts.init_database
  .venv\Scripts\python -m scripts.seed_config
)
set PYTHONPATH=src
.venv\Scripts\python -m payroll.main
if errorlevel 1 pause
