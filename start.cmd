@echo off
rem Startet LoadImagesStreams unter Windows mit dem projekteigenen venv - unabhaengig davon,
rem aus welchem Verzeichnis heraus das Skript aufgerufen wird (Gegenstueck zu start.sh).
rem Zusaetzliche Argumente (z.B. --debug) werden durchgereicht.
setlocal
set "py=%~dp0.venv\Scripts\python.exe"
if not exist "%py%" (
    echo Kein venv unter %~dp0.venv gefunden. 1>&2
    echo Einmalig einrichten:  py -m venv .venv ^&^& .venv\Scripts\pip install -e . 1>&2
    exit /b 1
)
"%py%" "%~dp0main.py" %*
exit /b %ERRORLEVEL%
