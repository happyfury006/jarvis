@echo off
cd /d "%~dp0"
echo Connexion de Jarvis a Google (Agenda + Gmail)...
.venv\Scripts\python -m jarvis_core.google_api
pause
