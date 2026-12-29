@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto failed
)
".venv\Scripts\python.exe" -c "import argon2,email_validator,fastapi,uvicorn,sqlalchemy,psycopg,httpx,dotenv,websockets.asyncio.client,pywebpush" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
)
if not exist "frontend\dist\index.html" (
  pushd frontend
  call npm.cmd ci || goto failed
  call npm.cmd run build || goto failed
  popd
)
echo Open http://127.0.0.1:8000/ in your browser. Keep this window open.
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
if not errorlevel 1 exit /b
:failed
pause
