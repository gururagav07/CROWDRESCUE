@echo off
echo Starting CrowdRescue Backend (FastAPI + YOLO11) and Frontend (Vite)...

start "CrowdRescue Backend" cmd /k "cd /d %~dp0..\backend && C:\Users\Asus\anaconda3\envs\crowdrescue\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "CrowdRescue Frontend" cmd /k "set PATH=C:\Users\Asus\.local\nodejs\node-v22.14.0-win-x64;%PATH% && cd /d %~dp0..\frontend && C:\Users\Asus\.local\nodejs\node-v22.14.0-win-x64\npm.cmd run dev"

echo CrowdRescue is starting!
echo   Frontend UI: http://localhost:5173
echo   Backend API: http://127.0.0.1:8000/docs
