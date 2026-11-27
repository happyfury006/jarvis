import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


CLAUDE_MODEL = os.getenv("JARVIS_CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = os.getenv("JARVIS_CLAUDE_EFFORT", "low")
CLAUDE_MAX_TOKENS = int(os.getenv("JARVIS_CLAUDE_MAX_TOKENS", "64000"))
SERVER_TOOLS = _list("JARVIS_SERVER_TOOLS", "web_search")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
# Réflexion longue du modèle local (qwen3…) : plus juste mais beaucoup plus lent. false = réponses rapides
OLLAMA_THINK = os.getenv("JARVIS_OLLAMA_THINK", "false").lower() in ("1", "true", "yes", "oui")
OLLAMA_KEEP_ALIVE = os.getenv("JARVIS_OLLAMA_KEEP_ALIVE", "2m")  # durée en mémoire GPU après usage
LOCAL_MAX_STEPS = int(os.getenv("JARVIS_LOCAL_MAX_STEPS", "8"))

SENSITIVE_KEYWORDS = [
    k.lower()
    for k in _list(
        "JARVIS_SENSITIVE_KEYWORDS",
        "mot de passe,password,confidentiel,privé,secret,médical,santé,bancaire,iban,"
        "salaire,impôts,sécurité sociale,diagnostic,code pin,"
        "mail,mails,e-mail,e-mails,email,emails,courriel,courriels,boîte mail,gmail",
    )
]

# Reconnaissance vocale locale (faster-whisper). auto = large-v3-turbo sur GPU, small sur CPU
WHISPER_MODEL = os.getenv("JARVIS_WHISPER_MODEL", "auto")
WHISPER_DEVICE = os.getenv("JARVIS_WHISPER_DEVICE", "auto")  # auto | cuda | cpu

CITY = os.getenv("JARVIS_CITY", "Clermont-Ferrand")
CITY_LAT = float(os.getenv("JARVIS_LAT", "45.7772"))
CITY_LON = float(os.getenv("JARVIS_LON", "3.0870"))

TIMEZONE = os.getenv("JARVIS_TIMEZONE", "Europe/Paris")

# Dossiers lus par les agents (séparés par « ; » pour en mettre plusieurs)
COURS_DIRS = [p for p in os.getenv("JARVIS_COURS_DIRS", "").split(";") if p.strip()]
PROJECT_DIRS = [p for p in os.getenv("JARVIS_PROJECT_DIRS", "").split(";") if p.strip()]
SEARCH_DIRS = [p for p in os.getenv("JARVIS_SEARCH_DIRS", "").split(";") if p.strip()] or [
    str(Path.home() / "OneDrive" / "Bureau"),
    str(Path.home() / "OneDrive" / "Documents"),
    str(Path.home() / "Downloads"),
    str(Path.home() / "Desktop"),
    str(Path.home() / "Documents"),
]

PORT = int(os.getenv("JARVIS_PORT", "8765"))
PLUGINS_DIR = ROOT / "plugins"
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"
