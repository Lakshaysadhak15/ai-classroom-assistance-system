@echo off
REM One-time setup: creates a virtual environment, installs dependencies, downloads + verifies the models.
cd /d "%~dp0"
py -3.11 -m venv .venv || (echo Python 3.11 not found. Install it from python.org and tick "Add to PATH". & exit /b 1)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo Dependency installation failed. See README Troubleshooting. & exit /b 1)
python scripts\download_models.py
echo.
echo Setup finished. Start the app with run.bat
