@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo .venv not found. Run: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
  pause & exit /b 1
)
set PYTHONPATH=src
.venv\Scripts\python -m scripts.seed_demo
if errorlevel 1 pause & exit /b 1
echo Demo users: staff, boss, admin
.venv\Scripts\python -m payroll.main --db "Temporary Files\demo_payroll.xlsx"
if errorlevel 1 pause
