@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Installation de l'environnement Python...
  python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
if not exist .env (
  copy .env.example .env >nul
  echo Fichier .env cree : ajoute ta cle ANTHROPIC_API_KEY puis relance.
  notepad .env
  exit /b
)
.venv\Scripts\python server.py
