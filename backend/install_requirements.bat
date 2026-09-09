@echo off
TITLE RailFlow - Install Backend Dependencies
cd /d "%~dp0"

echo ========================================================
echo Installing RailFlow Backend Requirements
echo ========================================================
echo.

if exist venv\Scripts\python.exe (
    echo [OK] Existing virtual environment found at backend\venv
    echo Running: venv\Scripts\python.exe -m pip install -r requirements.txt
    venv\Scripts\python.exe -m pip install --upgrade pip
    venv\Scripts\python.exe -m pip install -r requirements.txt
) else if exist .venv\Scripts\python.exe (
    echo [OK] Existing virtual environment found at backend\.venv
    echo Running: .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt
) else (
    echo [*] Creating fresh virtual environment at backend\venv...
    python -m venv venv
    echo [*] Installing requirements...
    venv\Scripts\python.exe -m pip install --upgrade pip
    venv\Scripts\python.exe -m pip install -r requirements.txt
)

echo.
echo ========================================================
echo Verification: Testing python-docx import...
if exist venv\Scripts\python.exe (
    venv\Scripts\python.exe -c "import docx; print('[SUCCESS] docx imported successfully! Version:', docx.__version__)"
) else if exist .venv\Scripts\python.exe (
    .venv\Scripts\python.exe -c "import docx; print('[SUCCESS] docx imported successfully! Version:', docx.__version__)"
)
echo ========================================================
echo Done! You can now restart start.bat.
pause
