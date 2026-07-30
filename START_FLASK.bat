@echo off
:: ============================================================
:: PQMS - Start Flask Web Server
:: Run AFTER DOSBox is already running and showing the loop.
:: ============================================================
set PROJECT_DIR=%~dp0
set PROJECT_DIR=%PROJECT_DIR:~0,-1%

echo ============================================================
echo  PQMS Flask Web Server
echo  Open browser at: http://localhost:5000
echo ============================================================
echo.

cd /d "%PROJECT_DIR%"

:: Install flask if not present
pip install flask --quiet

echo Starting Flask...
python app.py

pause
