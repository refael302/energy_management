@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Pulling latest from GitHub (origin/main)...
echo.
git pull origin main
if errorlevel 1 (
    echo.
    echo Pull failed.
    pause
    exit /b 1
)

echo.
echo Project updated from GitHub.
git status -sb
echo.
pause
