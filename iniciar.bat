@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente virtual nao encontrado. Executando configuracao inicial...
  call "%~dp0setup.bat"
  if errorlevel 1 exit /b %ERRORLEVEL%
)
".venv\Scripts\python.exe" -m enel_ce_solar.web.server --open-browser %*
if errorlevel 1 (
  echo.
  echo O servidor encerrou com erro.
  pause
)
