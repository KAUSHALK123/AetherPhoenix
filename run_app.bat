@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo   AetherPhoenix AI Desktop Suite - Launcher
echo ===================================================
echo.

set ROOT_DIR=%~dp0
cd /d "%ROOT_DIR%"

echo Select launch environment:
echo   [1] Docker  (Run full stack in Docker containers) [Default]
echo   [2] Local   (Python venv + Vite dev server)
echo   [3] Stop Docker Containers
echo   [4] View Docker Logs
echo   [5] AetherPhoenix Overlay Pill (Throwaway CDP Chrome + Token API :8765 + Electron Pill)
echo.

set /p CHOICE="Enter choice [1-5] (default: 1): "
if "%CHOICE%"=="" set CHOICE=1

if "%CHOICE%"=="1" goto RUN_DOCKER
if "%CHOICE%"=="2" goto RUN_LOCAL
if "%CHOICE%"=="3" goto STOP_DOCKER
if "%CHOICE%"=="4" goto LOGS_DOCKER
if "%CHOICE%"=="5" goto RUN_OVERLAY

echo Invalid choice. Defaulting to Docker...
goto RUN_DOCKER

:RUN_DOCKER
echo.
echo ---------------------------------------------------
echo   Launching via Docker
echo ---------------------------------------------------

:: 1. Check if Docker CLI is installed
where docker >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker is not installed or not added to PATH.
    echo Please install Docker Desktop from https://www.docker.com/products/docker-desktop/
    echo or choose Option 2 to run locally without Docker.
    echo.
    pause
    exit /b 1
)

:: 2. Check if Docker daemon is running
docker info >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker daemon is not running!
    echo Please launch Docker Desktop and wait until it is fully initialized,
    echo then run this script again.
    echo.
    pause
    exit /b 1
)

echo [1/3] Docker daemon is active and running.
echo [2/3] Building and starting containers in background (docker compose up --build -d)...
docker compose up --build -d
if errorlevel 1 (
    echo [ERROR] Failed to start Docker containers.
    pause
    exit /b 1
)

echo.
echo [3/3] Containers started successfully!
docker compose ps
echo.
timeout /t 3 /nobreak >nul
start http://localhost:5173

echo ===================================================
echo   AetherPhoenix is running via Docker!
echo   - Frontend:    http://localhost:5173
echo   - Backend API: http://localhost:8000
echo   - API Docs:    http://localhost:8000/docs
echo ===================================================
echo.
echo Tip: To stop containers later, run this script and choose Option 3.
echo.
pause
exit /b 0

:STOP_DOCKER
echo.
echo Stopping and removing Docker containers...
docker compose down
echo Docker containers stopped.
pause
exit /b 0

:LOGS_DOCKER
echo.
echo Displaying live Docker container logs (Ctrl+C to exit)...
docker compose logs -f
pause
exit /b 0

:RUN_LOCAL
echo.
echo ---------------------------------------------------
echo   Launching Locally (Virtualenv + Vite)
echo ---------------------------------------------------

set BACKEND_DIR=%ROOT_DIR%backend
set FRONTEND_DIR=%ROOT_DIR%frontend
set PY_CMD=python

where py >nul 2>&1
if not errorlevel 1 (
    py -3.13 --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3.13"
)

:: Ensure backend virtual environment and dependencies
cd /d "%BACKEND_DIR%"
if not exist ".venv\Scripts\python.exe" (
    echo [0/4] Creating backend Python virtual environment with %PY_CMD%...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo Failed to create backend virtual environment.
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\pip.exe" (
    echo [0/4] Bootstrapping pip inside the backend virtual environment...
    ".venv\Scripts\python.exe" -m ensurepip --upgrade
    if errorlevel 1 (
        echo Failed to bootstrap pip.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install backend dependencies.
    pause
    exit /b 1
)

:: Ensure frontend dependencies
cd /d "%FRONTEND_DIR%"
if not exist "node_modules" (
    echo [0/4] Installing frontend dependencies...
    call npm install
    if errorlevel 1 (
        echo Failed to install frontend dependencies.
        pause
        exit /b 1
    )
) else (
    echo [0/4] Frontend dependencies already installed.
)

:: Launch Backend
echo [1/3] Starting FastAPI Backend on http://localhost:8000...
cd /d "%BACKEND_DIR%"
if exist ".venv\Scripts\uvicorn.exe" (
    start "AetherPhoenix Backend" /min cmd /c "set PYTHONPATH=%ROOT_DIR%;%BACKEND_DIR%&& .venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
) else (
    start "AetherPhoenix Backend" /min cmd /c "set PYTHONPATH=%ROOT_DIR%;%BACKEND_DIR%&& python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
)

:: Launch Frontend
echo [2/3] Starting Vite Frontend on http://localhost:5173...
cd /d "%FRONTEND_DIR%"
start "AetherPhoenix Frontend" /min cmd /c "npm run dev -- --host 0.0.0.0 --port 5173"

:: Open Browser
echo [3/3] Launching AetherPhoenix in browser...
timeout /t 5 /nobreak >nul
start http://localhost:5173

echo.
echo ===================================================
echo   AetherPhoenix is running locally!
echo   - Frontend:    http://localhost:5173
echo   - Backend API: http://localhost:8000
echo   - API Docs:    http://localhost:8000/docs
echo ===================================================
echo.
echo Press any key to close this launcher window (services will remain running)...
pause >nul
exit /b 0

:RUN_OVERLAY
echo.
echo ---------------------------------------------------
echo   Launching AetherPhoenix Floating Overlay + CDP Browser
echo ---------------------------------------------------

set "OV_PY=python"
if exist "C:\Python313\python.exe" (
    set "OV_PY=C:\Python313\python.exe"
) else if exist "%ROOT_DIR%backend\.venv\Scripts\python.exe" (
    set "OV_PY=%ROOT_DIR%backend\.venv\Scripts\python.exe"
)

if "%AETHER_OVERLAY_TOKEN%"=="" set "AETHER_OVERLAY_TOKEN=aether-local-overlay-token"
set "AETHER_OVERLAY_API=http://127.0.0.1:8765"
set "AETHER_CDP_URL=http://127.0.0.1:9222"
set "PLANNER_MODE=llm"
set "PYTHONPATH=%ROOT_DIR%;%ROOT_DIR%backend"

:: 0. Close any previous Electron pill & throwaway CDP browser so only one clean instance runs
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.Name -in @('electron.exe','chrome.exe','msedge.exe','python.exe') -and ($_.CommandLine -match 'overlay|api\.server:app|aether-cdp-profile') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

:: 1. Launch throwaway CDP browser profile on port 9222
echo [1/3] Ensuring Vite Frontend on http://localhost:5173 and launching CDP browser ...
netstat -ano | findstr "LISTENING" | findstr ":5173 " >nul 2>&1
if errorlevel 1 (
    pushd frontend
    start "AetherPhoenix Frontend" /min cmd /c "npm run dev -- --host 0.0.0.0 --port 5173"
    popd
    timeout /t 3 /nobreak >nul
)
set "BROWSER_BIN="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "BROWSER_BIN=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if "!BROWSER_BIN!"=="" if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_BIN=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if "!BROWSER_BIN!"=="" (
    echo [WARN] Chrome/Edge executable not found at default paths; Overlay API will auto-launch Playwright if needed.
) else (
    start "AetherPhoenix Throwaway Browser (CDP)" "!BROWSER_BIN!" --remote-debugging-port=9222 --user-data-dir="%TEMP%\aether-cdp-profile" --no-first-run --no-default-browser-check --disable-session-crashed-bubble --hide-crash-restore-bubble http://localhost:5173
)

:: 2. Free any stale process on port 8765, then start localhost token-protected Overlay API
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8765 " ^| findstr "LISTENING"') do (
    echo Stopping stale Overlay API process PID %%p on port 8765...
    taskkill /PID %%p /F >nul 2>&1
)
echo [2/3] Starting Token-Protected Overlay API on http://127.0.0.1:8765 ...
cd /d "%ROOT_DIR%"
start "AetherPhoenix Overlay API" /min "%OV_PY%" -m uvicorn api.server:app --host 127.0.0.1 --port 8765

:: 3. Ensure overlay npm dependencies & launch Electron pill (clear ELECTRON_RUN_AS_NODE if set by IDE shell)
cd /d "%ROOT_DIR%overlay"
if not exist "node_modules\electron\dist\electron.exe" (
    echo Installing Electron overlay dependencies...
    call npm install --no-audit --no-fund
    if errorlevel 1 (
        echo [ERROR] Failed to install Electron overlay dependencies.
        pause
        exit /b 1
    )
)

timeout /t 2 /nobreak >nul
echo [3/3] Launching Electron Dynamic-Island Overlay Pill...
set "ELECTRON_RUN_AS_NODE="
start "AetherPhoenix Overlay Pill" cmd /c "node_modules\.bin\electron.cmd ."

echo.
echo ===================================================
echo   AetherPhoenix Floating Overlay is running!
echo   - Summon / Hide:   Ctrl+Shift+Space
echo   - Emergency Stop:  Ctrl+Shift+Esc
echo   - Overlay API:     http://127.0.0.1:8765
echo   - CDP Browser:     http://127.0.0.1:9222
echo ===================================================
echo.
echo Tip: Ensure LLM_PROVIDER and your API key are set in .env or backend\.env.
echo Press any key to close this launcher window (services remain running)...
pause >nul
exit /b 0
