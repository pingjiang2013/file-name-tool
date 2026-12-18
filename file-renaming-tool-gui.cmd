@echo off
rem Double-click this file on Windows to open the file name tool.
cd /d "%~dp0"

where uv >nul 2>nul && where uvw >nul 2>nul
if errorlevel 1 (
    echo Cannot find uv. Install it from https://docs.astral.sh/uv/
    goto :failed
)

rem Install any missing dependencies here, where failures stay visible.
uv sync --quiet --script file-renaming-tool-gui.py
if errorlevel 1 goto :failed

start "" uvw run --quiet file-renaming-tool-gui.py
exit /b 0

:failed
echo.
pause
exit /b 1
