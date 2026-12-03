@echo off
color 0A
title VerdeVia AntiGravity - Avvio Server
echo =======================================================
echo          AVVIO SERVER - VERDEVIA ANTIGRAVITY           
echo =======================================================
echo.

:: Verifica se uv e installato
uv --version >nul 2>&1
if %errorlevel% equ 0 (
    echo [INFO] Rilevato gestore pacchetti 'uv'.
    goto use_uv
)

:: Verifica se Python e installato
python --version >nul 2>&1
if %errorlevel% equ 0 (
    echo [INFO] Rilevato Python standard.
    goto use_python
)

:: Se nessuno dei due e' installato
echo [ERRORE] Python o 'uv' non sono installati o non sono nelle variabili d'ambiente.
echo Installa Python da python.org assicurandoti di spuntare "Add Python to PATH".
pause
exit /b

:use_uv
if not exist ".venv\" (
    echo [INFO] Creazione dell'ambiente virtuale...
    uv venv
)
echo [INFO] Installazione/Aggiornamento dipendenze...
uv pip install -r requirements.txt >nul 2>&1

echo [INFO] Applicazione delle migrazioni del database...
uv run manage.py migrate

echo [INFO] Avvio del server di sviluppo in corso...
echo =======================================================
echo.
echo Puoi aprire il sito su: http://127.0.0.1:8000/
echo Premi CTRL+C per fermare il server.
echo.
uv run manage.py runserver
pause
exit /b

:use_python
if not exist "venv\" (
    echo [INFO] Creazione dell'ambiente virtuale...
    python -m venv venv
)
call venv\Scripts\activate.bat

echo [INFO] Installazione/Aggiornamento dipendenze...
pip install -r requirements.txt >nul 2>&1

echo [INFO] Applicazione delle migrazioni del database...
python manage.py migrate

echo [INFO] Avvio del server di sviluppo in corso...
echo =======================================================
echo.
echo Puoi aprire il sito su: http://127.0.0.1:8000/
echo Premi CTRL+C per fermare il server.
echo.
python manage.py runserver
pause
exit /b
