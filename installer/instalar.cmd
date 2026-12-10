@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
  echo Instala Python 3.10 o posterior desde https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
py -3 "%~dp0install.py"
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
