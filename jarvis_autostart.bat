@echo off
rem Démarrage automatique de Jarvis à l'ouverture de session (sans ouvrir de fenêtre d'interface).
rem Pour l'interface : raccourci JARVIS du bureau, ou https://jsg-corsaire.taild41e25.ts.net depuis le Mac.
cd /d "%~dp0"
set JARVIS_NO_WINDOW=1
timeout /t 20 /nobreak >nul
.venv\Scripts\python server.py
