@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo Instalando FFmpeg...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
  echo.
  echo FFmpeg instalado. CIERRA esta ventana y vuelve a abrir iniciar.bat
  pause
  exit /b
)
echo Instalando dependencias...
py -m pip install -q -r requirements.txt
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8000"
echo.
echo ClipHunter encendido en http://localhost:8000  (cierra esta ventana para apagarlo)
py -m uvicorn main:app --port 8000
pause
