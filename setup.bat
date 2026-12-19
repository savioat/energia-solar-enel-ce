@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"
echo.
if not "%EXIT_CODE%"=="0" (
  echo Ocorreu um erro durante a configuracao (codigo %EXIT_CODE%).
)
pause
exit /b %EXIT_CODE%
