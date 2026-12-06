@echo off
echo ============================================================
echo   CrowdRescue - Windows Installation Script
echo ============================================================

if not exist ".env" (
    copy ".env.example" ".env"
    echo Created .env from .env.example. Please update secrets before production!
)

echo [1/2] Installing Backend Python dependencies...
cd backend
if exist "C:\Users\Asus\anaconda3\envs\crowdrescue\python.exe" (
    "C:\Users\Asus\anaconda3\envs\crowdrescue\python.exe" -m pip install -r requirements.txt
) else (
    python -m pip install -r requirements.txt
)
cd ..

echo [2/2] Installing Frontend Node dependencies...
cd frontend
if exist "C:\Users\Asus\.local\nodejs\node-v22.14.0-win-x64\npm.cmd" (
    set "PATH=C:\Users\Asus\.local\nodejs\node-v22.14.0-win-x64;%PATH%"
    call "C:\Users\Asus\.local\nodejs\node-v22.14.0-win-x64\npm.cmd" install
) else (
    call npm.cmd install
)
cd ..

echo ============================================================
echo   Installation Complete! Run start_crowdrescue.bat to launch.
echo ============================================================
pause
