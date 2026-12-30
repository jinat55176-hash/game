@echo off
setlocal
cd /d "%~dp0"

echo.
echo Jashore Phase 1 - playable browser prototype
echo ============================================
echo.

where node >nul 2>nul
if errorlevel 1 (
  echo Node.js LTS is required but was not found.
  echo Download it from: https://nodejs.org/en/download/
  start "" "https://nodejs.org/en/download/"
  echo After installing Node.js, run START.bat again.
  pause
  exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
  echo npm was not found. Reinstall Node.js LTS and run START.bat again.
  pause
  exit /b 1
)

if not exist "node_modules\vite\bin\vite.js" (
  echo Installing the exact locked dependencies. Internet is required once.
  call npm ci
  if errorlevel 1 (
    echo Dependency installation failed. Check your internet connection and npm.
    pause
    exit /b 1
  )
)

echo Starting the game on port 5173...
echo Then open: http://localhost:5173
echo Press Ctrl+C in this window to stop the game.
echo.
call npm run dev -- --port 5173 --strictPort
pause
