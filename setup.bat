@echo off
setlocal
cd /d "%~dp0"

echo [1/2] Membuat virtual environment .venv ...
if not exist ".venv" (
    python -m venv .venv || goto :error
)

echo [2/2] Menginstal dependensi ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error

echo.
echo Selesai. Jalankan salah satu:
echo   run.bat            (mode teks)
echo   run.bat --voice    (mode suara)
echo   run.bat --gui      (GUI desktop)
echo   run.bat --api      (dashboard web + REST API)
echo   run.bat --telegram (bot Telegram)
goto :eof

:error
echo.
echo Instalasi gagal. Periksa pesan di atas.
exit /b 1
