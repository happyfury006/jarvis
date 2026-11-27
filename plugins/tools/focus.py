"""Sessions de travail concentré (Pomodoro) et temps d'étude par matière. Données : data/focus.json."""
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from jarvis_core import config, jsonstore
from jarvis_core.plugins import tool

TZ = ZoneInfo(config.TIMEZONE)


@tool(
    "Lance une session de travail concentré (Pomodoro) : Jarvis annonce la fin à voix haute et "
    "comptabilise le temps passé sur la matière ou le projet.",
    {
        "type": "object",
        "properties": {
            "sujet": {"type": "string", "description": "Matière ou projet (ex. « réseaux », « rapport de stage »)"},
            "minutes": {"type": "integer", "description": "Durée (défaut 25)"},
            "pause": {"type": "integer", "description": "Pause annoncée à la fin, en minutes (défaut 5)"},
        },
        "required": ["sujet"],
    },
)
def focus_start(sujet: str, minutes: int = 25, pause: int = 5) -> str:
    minutes = max(5, min(180, minutes or 25))
    end = datetime.now(TZ) + timedelta(minutes=minutes)
    with jsonstore.lock():
        d = jsonstore.load("focus", {"sessions": []})
        d["sessions"].append({"sujet": sujet.strip().lower(), "debut": datetime.now(TZ).isoformat(timespec="minutes"),
                              "minutes": minutes})
        jsonstore.save("focus", d)
        rem = jsonstore.load("reminders", [])
        rem.append({"id": uuid.uuid4().hex[:6], "when": end.isoformat(),
                    "text": f"Fin de la session « {sujet} » ({minutes} min). Pause de {pause} minutes, tu l'as méritée."})
        jsonstore.save("reminders", rem)
    return f"Session « {sujet} » lancée : {minutes} min, fin à {end:%H:%M}. Je te préviens."


@tool(
    "Bilan du temps de travail concentré par matière ou projet sur les N derniers jours.",
    {"type": "object", "properties": {"jours": {"type": "integer", "description": "défaut 7"}}},
)
def focus_stats(jours: int = 7) -> str:
    since = date.today() - timedelta(days=max(1, jours) - 1)
    tot = defaultdict(int)
    days = set()
    for s in jsonstore.load("focus", {"sessions": []})["sessions"]:
        d = date.fromisoformat(s["debut"][:10])
        if d >= since:
            tot[s["sujet"]] += s["minutes"]
            days.add(d)
    if not tot:
        return f"Aucune session de travail sur les {jours} derniers jours."
    fmt = lambda m: f"{m // 60} h {m % 60:02d}" if m >= 60 else f"{m} min"  # noqa: E731
    lines = [f"- {k} : {fmt(v)}" for k, v in sorted(tot.items(), key=lambda x: -x[1])]
    return f"{jours} derniers jours : {fmt(sum(tot.values()))} au total, sur {len(days)} jour(s).\n" + "\n".join(lines)
