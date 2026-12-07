@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" app.py --serve --airflow
) else (
  python app.py --serve --airflow
)
pause
