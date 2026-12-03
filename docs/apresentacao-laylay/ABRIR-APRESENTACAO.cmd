@echo off
setlocal
cd /d "%~dp0"
set "LAYLAY_DEMO_PYTHON=%~dp0..\..\.venv314\Scripts\python.exe"
if not exist "%LAYLAY_DEMO_PYTHON%" set "LAYLAY_DEMO_PYTHON=python"

echo.
echo   Apresentacao da Laylay
echo   Abra http://127.0.0.1:8878/ no Chrome.
echo   Mantenha esta janela aberta durante a apresentacao.
echo.
"%LAYLAY_DEMO_PYTHON%" -m http.server 8878 --bind 127.0.0.1 --directory "%CD%"
if errorlevel 1 pause
