"""Journal et bien-être : outils PRIVÉS (modèle local uniquement). Données : data/journal.json."""
from datetime import date, timedelta

from jarvis_core import jsonstore
from jarvis_core.plugins import tool


@tool(
    "Enregistre l'entrée du journal du jour (résumé, humeur/énergie sur 10, heures de sommeil).",
    {
        "type": "object",
        "properties": {
            "summary": {"type": "string", "description": "Résumé de la journée en quelques phrases"},
            "mood": {"type": "integer", "description": "Humeur 1-10"},
            "energy": {"type": "integer", "description": "Énergie 1-10"},
            "sleep_hours": {"type": "number"},
            "positive": {"type": "string", "description": "Une chose positive"},
            "intention": {"type": "string", "description": "Intention pour demain"},
        },
        "required": ["summary"],
    },
    private=True, main=False,
)
def journal_add(summary: str, mood: int = 0, energy: int = 0, sleep_hours: float = 0, positive: str = "", intention: str = "") -> str:
    entry = {"day": date.today().isoformat(), "summary": summary, "mood": mood, "energy": energy,
             "sleep_hours": sleep_hours, "positive": positive, "intention": intention}
    with jsonstore.lock():
        items = [i for i in jsonstore.load("journal", []) if i["day"] != entry["day"]]  # une entrée par jour
        items.append(entry)
        jsonstore.save("journal", items)
    return "Entrée du journal enregistrée pour aujourd'hui."


@tool(
    "Relit le journal des N derniers jours et donne la tendance (humeur, énergie, sommeil).",
    {"type": "object", "properties": {"days": {"type": "integer", "description": "Défaut 7"}}},
    private=True, main=False,
)
def journal_read(days: int = 7) -> str:
    since = (date.today() - timedelta(days=max(1, days) - 1)).isoformat()
    items = sorted((i for i in jsonstore.load("journal", []) if i["day"] >= since), key=lambda i: i["day"])
    if not items:
        return "Aucune entrée sur cette période."
    avg = lambda k: sum(i[k] for i in items if i.get(k)) / max(1, sum(1 for i in items if i.get(k)))  # noqa: E731
    lines = [f"{len(items)} entrée(s). Moyennes : humeur {avg('mood'):.1f}/10, énergie {avg('energy'):.1f}/10, "
             f"sommeil {avg('sleep_hours'):.1f} h."]
    for i in items:
        lines.append(f"- {i['day']} (humeur {i.get('mood') or '?'}, énergie {i.get('energy') or '?'}) : {i['summary']}"
                     + (f" | + {i['positive']}" if i.get("positive") else ""))
    return "\n".join(lines)
