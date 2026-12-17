@echo off
echo ===================================================
echo   Starting Stefab Smart Planning System...
echo ===================================================
echo.

echo [1/2] Starting Backend Server (FastAPI)...
start "Stefab Backend" cmd /k "cd stefab-backend && venv\Scripts\activate && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

echo [2/2] Starting Frontend App (React/Vite)...
start "Stefab Frontend" cmd /k "cd stefab-planning && npm run dev"

echo.
echo Both services are starting up in separate windows!
echo - Backend API:  http://localhost:8000
echo - Frontend UI:  http://localhost:5173
echo.
echo Keep those two new terminal windows open while you work.
echo Close them when you are done.
