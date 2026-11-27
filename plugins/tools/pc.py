"""Contrôle du PC : média, volume, Spotify, jeux, fichiers."""
import ctypes
import json
import os
import re
import subprocess
import winreg
from pathlib import Path
from urllib.parse import quote

from jarvis_core import config
from jarvis_core.plugins import tool

# ------------------------------------------------------------------ média
VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}


def _key(vk: int) -> None:
    ctypes.windll.user32.keybd_event(vk, 0, 1, 0)      # appui (touche étendue)
    ctypes.windll.user32.keybd_event(vk, 0, 1 | 2, 0)  # relâchement


@tool(
    "Contrôle la lecture en cours (Spotify, YouTube, lecteur…) : lecture/pause, suivant, précédent, stop.",
    {"type": "object", "properties": {"action": {"type": "string", "enum": list(VK)}}, "required": ["action"]},
)
def media(action: str) -> str:
    if action not in VK:
        return "Action inconnue."
    _key(VK[action])
    return {"play_pause": "Lecture / pause.", "next": "Morceau suivant.", "previous": "Morceau précédent.", "stop": "Lecture arrêtée."}[action]


def _endpoint():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetSpeakers().EndpointVolume


@tool(
    "Règle le volume du PC : niveau précis (0-100), ou monter/baisser/couper/rétablir.",
    {
        "type": "object",
        "properties": {
            "level": {"type": "integer", "description": "Niveau 0-100"},
            "action": {"type": "string", "enum": ["up", "down", "mute", "unmute", "get"]},
        },
    },
)
def volume(level: int = -1, action: str = "") -> str:
    ep = _endpoint()
    cur = round(ep.GetMasterVolumeLevelScalar() * 100)
    if 0 <= level <= 100:
        ep.SetMasterVolumeLevelScalar(level / 100, None)
        ep.SetMute(0, None)
        return f"Volume réglé à {level} %."
    if action == "up":
        new = min(100, cur + 10)
    elif action == "down":
        new = max(0, cur - 10)
    elif action == "mute":
        ep.SetMute(1, None)
        return "Son coupé."
    elif action == "unmute":
        ep.SetMute(0, None)
        return f"Son rétabli ({cur} %)."
    else:
        return f"Volume actuel : {cur} %" + (" (coupé)" if ep.GetMute() else "") + "."
    ep.SetMasterVolumeLevelScalar(new / 100, None)
    return f"Volume : {new} %."


@tool(
    "Ouvre Spotify sur une recherche (titre, artiste, album ou playlist). L'utilisateur lance la lecture.",
    {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
)
def spotify_search(query: str) -> str:
    os.startfile("spotify:search:" + quote(query))
    return f"Spotify ouvert sur « {query} »."


# ------------------------------------------------------------------ jeux
RIOT = Path(r"C:\Riot Games\Riot Client\RiotClientServices.exe")
RIOT_GAMES = {"league of legends": "league_of_legends", "lol": "league_of_legends", "valorant": "valorant"}


def _steam_games() -> dict[str, str]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return {}
    libs = [steam]
    vdf = steam / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        libs += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(errors="ignore"))]
    games = {}
    for lib in libs:
        for acf in (lib / "steamapps").glob("appmanifest_*.acf"):
            txt = acf.read_text(encoding="utf-8", errors="ignore")
            name, appid = re.search(r'"name"\s+"([^"]+)"', txt), re.search(r'"appid"\s+"(\d+)"', txt)
            if name and appid and not re.search(
                r"redistributable|steamworks|proton|\bDLC\b|\bpack\b|soundtrack|leader pass|season pass", name.group(1), re.I
            ):
                games[name.group(1)] = "steam://rungameid/" + appid.group(1)
    return games


def _epic_games() -> dict[str, str]:
    games = {}
    for item in Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests").glob("*.item"):
        try:
            d = json.loads(item.read_text(encoding="utf-8", errors="ignore"))
            games[d["DisplayName"]] = f"com.epicgames.launcher://apps/{d['AppName']}?action=launch&silent=true"
        except (OSError, ValueError, KeyError):
            pass
    return games


def _ubisoft_games() -> dict[str, str]:
    games = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs") as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                gid = winreg.EnumKey(k, i)
                with winreg.OpenKey(k, gid) as g:
                    folder = Path(winreg.QueryValueEx(g, "InstallDir")[0].rstrip("/\\")).name
                games[folder] = f"uplay://launch/{gid}/0"
    except OSError:
        pass
    return games


def _all_games() -> dict[str, str]:
    games = {}
    if RIOT.exists():
        games["League of Legends"] = "riot:league_of_legends"
        games["VALORANT"] = "riot:valorant"
    games.update(_steam_games())
    games.update(_epic_games())
    games.update(_ubisoft_games())
    return games


@tool("Liste les jeux installés (Riot, Steam, Epic, Ubisoft).")
def games_list() -> str:
    games = _all_games()
    return "\n".join(f"- {n}" for n in sorted(games)) or "Aucun jeu détecté."


@tool(
    "Lance un jeu installé (League of Legends, Valorant, jeux Steam/Epic/Ubisoft…).",
    {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
)
def launch_game(name: str) -> str:
    games = _all_games()
    key = name.lower().strip()
    target = None
    if key in RIOT_GAMES and RIOT.exists():
        target = "riot:" + RIOT_GAMES[key]
    else:
        words = key.split()
        matches = [n for n in games if all(w in n.lower() for w in words)]
        if len(matches) > 1:
            exact = [n for n in matches if n.lower() == key]
            matches = exact or matches
        if len(matches) > 1:
            return "Plusieurs jeux correspondent : " + ", ".join(matches) + ". Lequel ?"
        if matches:
            name, target = matches[0], games[matches[0]]
    if not target:
        return f"Jeu introuvable : {name}. Jeux installés : " + ", ".join(sorted(games))
    if target.startswith("riot:"):
        subprocess.Popen([str(RIOT), f"--launch-product={target[5:]}", "--launch-patchline=live"])
    else:
        os.startfile(target)
    return f"Lancement de {name}. Bon jeu !"


# ------------------------------------------------------------------ fichiers
BLOCKED = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".lnk", ".scr", ".com", ".reg"}


@tool(
    "Cherche des fichiers ou dossiers par nom dans le Bureau, les Documents et les Téléchargements.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Mots du nom de fichier (ex. « cv stage »)"},
            "extension": {"type": "string", "description": "Filtre optionnel, ex. « pdf »"},
        },
        "required": ["query"],
    },
)
def search_files(query: str, extension: str = "") -> str:
    words = [w for w in query.lower().split() if w]
    ext = ("." + extension.lower().lstrip(".")) if extension else ""
    hits = []
    for root in config.SEARCH_DIRS:
        base = Path(root)
        if not base.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            depth = len(Path(dirpath).relative_to(base).parts)
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "$RECYCLE.BIN") and depth < 6]
            for n in dirnames + filenames:
                low = n.lower()
                if all(w in low for w in words) and (not ext or low.endswith(ext)):
                    hits.append(str(Path(dirpath) / n))
                    if len(hits) >= 25:
                        return "\n".join(hits) + "\n[… plus de résultats, affine la recherche]"
    return "\n".join(dict.fromkeys(hits)) or "Aucun fichier trouvé."


@tool(
    "Ouvre un fichier (PDF, document, image…) ou un dossier avec l'application par défaut.",
    {"type": "object", "properties": {"path": {"type": "string", "description": "Chemin complet"}}, "required": ["path"]},
)
def open_path(path: str) -> str:
    p = Path(path)
    if not p.exists():
        return f"Introuvable : {path}"
    if p.is_file() and p.suffix.lower() in BLOCKED:
        return "Par sécurité, je n'ouvre pas les programmes ni les scripts."
    os.startfile(str(p))
    return f"Ouvert : {p.name}"
