@echo off
setlocal
cd /d "%~dp0" || exit /b 1

py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -B offline.py %*
    goto :finished
)

python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    python -B offline.py %*
    goto :finished
)

echo Python 3.10 atau yang lebih baru diperlukan.
echo Petunjuk tersedia di README.md.
pause
exit /b 1

:finished
if errorlevel 1 (
    echo.
    echo Aplikasi berhenti karena terjadi kesalahan.
    pause
    exit /b 1
)
