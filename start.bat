@echo off
TITLE RailFlow Launcher

echo ========================================================
echo        RailFlow -- AI Automatic Block Planning
echo       SIH 2026 Problem Statement 26027 Launcher
echo ========================================================
echo.

set ROOT_DIR=%~dp0

echo [1/2] Starting FastAPI Backend Server (Port 8000)...
start "RailFlow - Backend API (FastAPI)" cmd /k "cd /d "%ROOT_DIR%backend" && (if exist railflow\Scripts\activate.bat call railflow\Scripts\activate.bat) && (if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat) && (if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat) && python -m uvicorn app.main:app --reload --port 8000"

echo [2/2] Starting React Frontend Dev Server (Vite)...
start "RailFlow - Frontend (React + Vite)" cmd /k "cd /d "%ROOT_DIR%frontend" && npm run dev"

echo.
echo Waiting for servers to initialize...
timeout /t 3 >nul

echo Opening RailFlow Dashboard in your default browser...
start http://localhost:5173

echo.
echo ========================================================
echo RailFlow is now running!
echo - Frontend: http://localhost:5173
echo - Backend API Docs: http://localhost:8000/docs
echo.
echo Keep the launched command prompt windows open while using RailFlow.
echo Press any key to close this launcher window.
echo ========================================================
pause >nul
