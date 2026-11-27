"""Outils système de base. Modèle à copier pour créer tes propres outils."""
import subprocess
import webbrowser
from datetime import datetime

from jarvis_core.plugins import tool

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


@tool("Donne la date et l'heure actuelles (heure locale).")
def get_datetime() -> str:
    n = datetime.now()
    return f"{JOURS[n.weekday()]} {n.day} {MOIS[n.month - 1]} {n.year}, {n:%H:%M}"


@tool(
    "Ouvre une page web dans le navigateur de l'utilisateur.",
    {
        "type": "object",
        "properties": {"url": {"type": "string", "description": "URL complète en http(s)://"}},
        "required": ["url"],
    },
)
def open_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return "Refusé : seules les adresses http(s) sont autorisées."
    webbrowser.open(url)
    return f"Page ouverte : {url}"


import os

LOCAL = os.environ.get("LOCALAPPDATA", "")

# Liste blanche : Jarvis ne peut lancer QUE ces programmes.
# Une liste = commande ; une chaîne = adresse/protocole ouvert avec os.startfile.
APPS = {
    "bloc-notes": ["notepad"],
    "calculatrice": ["calc"],
    "explorateur": ["explorer"],
    "paint": ["mspaint"],
    "spotify": "spotify:",
    "discord": [os.path.join(LOCAL, "Discord", "Update.exe"), "--processStart", "Discord.exe"],
    "steam": "steam://open/main",
    "vs code": [os.path.join(LOCAL, "Programs", "Microsoft VS Code", "Code.exe")],
    "riot client": [r"C:\Riot Games\Riot Client\RiotClientServices.exe"],
    "gestionnaire des tâches": ["taskmgr"],
    "paramètres": "ms-settings:",
}


@tool(
    "Lance une application sur l'ordinateur (liste autorisée uniquement).",
    {
        "type": "object",
        "properties": {"app": {"type": "string", "enum": list(APPS)}},
        "required": ["app"],
    },
)
def open_app(app: str) -> str:
    if app not in APPS:
        return f"Application non autorisée : {app}"
    target = APPS[app]
    if isinstance(target, str):
        os.startfile(target)
    else:
        subprocess.Popen(target)
    return f"{app} lancé."
