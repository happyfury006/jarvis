"""Connexion à Google (Agenda + Gmail) via OAuth.

Mise en place (une seule fois) :
  1. Crée un client OAuth « Application de bureau » sur console.cloud.google.com
     (voir README, section Google) et télécharge le JSON.
  2. Enregistre-le sous  data/google_credentials.json
  3. Lance  connect_google.bat  : ton navigateur s'ouvre, tu autorises Jarvis.
Le jeton est stocké dans data/google_token.json (reste sur ta machine).
"""
from __future__ import annotations

import threading

from .config import DATA_DIR

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",  # voir tous tes agendas (fac, partagés…)
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",  # brouillons uniquement (Jarvis n'envoie rien)
]
CLIENT_FILE = DATA_DIR / "google_credentials.json"
TOKEN_FILE = DATA_DIR / "google_token.json"
_lock = threading.Lock()


class NotConnected(Exception):
    pass


_auth_running = threading.Event()


def status(check: bool = False) -> dict:
    """check=True vérifie aussi que l'autorisation est encore valide (mode Test : 7 jours)."""
    s = {"client_file": CLIENT_FILE.exists(), "connected": TOKEN_FILE.exists(), "valid": None,
         "connecting": _auth_running.is_set()}
    if check and s["connected"]:
        try:
            c = _creds()
            s["valid"] = True
            granted = set(c.granted_scopes or c.scopes or [])
            s["missing_scopes"] = [x.rsplit("/", 1)[-1] for x in SCOPES if x not in granted]
            if s["missing_scopes"]:
                s["valid"] = False  # une autorisation a été ajoutée depuis : il faut se reconnecter
        except Exception:
            s["valid"] = False
    return s


def authorize_in_background() -> bool:
    """Lance la connexion Google (ouvre le navigateur) sans bloquer le serveur."""
    if _auth_running.is_set() or not CLIENT_FILE.exists():
        return False

    def run():
        _auth_running.set()
        try:
            authorize()
        except Exception as e:
            print("[google]", e)
        finally:
            _auth_running.clear()

    threading.Thread(target=run, daemon=True).start()
    return True


def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if not TOKEN_FILE.exists():
        raise NotConnected(
            "Google n'est pas encore connecté. Lance connect_google.bat (voir README, section Google)."
        )
    with _lock:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except Exception:  # jeton révoqué ou expiré (mode Test : 7 jours)
                    raise NotConnected("Autorisation Google expirée : Paramètres ⚙ > Connecter Google (un clic).")
                TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
            else:
                raise NotConnected("Autorisation Google expirée : Paramètres ⚙ > Connecter Google.")
    return creds


def service(api: str, version: str):
    from googleapiclient.discovery import build

    return build(api, version, credentials=_creds(), cache_discovery=False)


def authorize() -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not CLIENT_FILE.exists():
        raise SystemExit(f"Fichier introuvable : {CLIENT_FILE}\nTélécharge le JSON du client OAuth et place-le à cet endroit.")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    DATA_DIR.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    print("Google connecté : Jarvis peut maintenant lire ton agenda et tes mails.")


if __name__ == "__main__":
    authorize()
