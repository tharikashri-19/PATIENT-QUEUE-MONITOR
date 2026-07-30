@echo off
:: ============================================================
:: PQMS - Start DOSBox IPC Bridge
:: Double-click this to start DOSBox properly.
:: ============================================================
set PROJECT_DIR=%~dp0
set PROJECT_DIR=%PROJECT_DIR:~0,-1%
set EMU_DIR=%PROJECT_DIR%\emu
set CONF=%PROJECT_DIR%\dosbox\dosbox.conf

echo ============================================================
echo  PQMS DOSBox IPC Bridge Launcher
echo  EMU DIR: %EMU_DIR%
echo ============================================================

:: Patch dosbox.conf with the correct emu path (forward slashes for DOSBox)
set EMU_FWD=%EMU_DIR:\=/%
powershell -Command "(Get-Content '%CONF%') -replace 'REPLACE_WITH_EMU_ABSOLUTE_PATH', '%EMU_FWD%' | Set-Content '%CONF%'"

:: Create shared folder if missing
if not exist "%EMU_DIR%\shared" mkdir "%EMU_DIR%\shared"

echo Starting DOSBox with IPC loop...
echo Keep this window open while Flask is running!
echo.

dosbox -conf "%CONF%"
pause
