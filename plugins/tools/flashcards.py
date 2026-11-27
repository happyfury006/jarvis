"""Fiches de révision à répétition espacée (méthode Leitner, 5 boîtes). Données : data/flashcards.json."""
import uuid
from collections import Counter
from datetime import date, timedelta

from jarvis_core import jsonstore
from jarvis_core.plugins import tool

INTERVALLES = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}  # boîte -> jours avant la prochaine révision


def _load() -> list:
    return jsonstore.load("flashcards", [])


@tool(
    "Ajoute des cartes de révision (question/réponse) dans un paquet (une matière). "
    "Les cartes reviennent selon la répétition espacée.",
    {
        "type": "object",
        "properties": {
            "paquet": {"type": "string", "description": "Matière, ex. « réseaux », « BDD »"},
            "cartes": {
                "type": "array",
                "items": {"type": "object", "properties": {"q": {"type": "string"}, "r": {"type": "string"}}, "required": ["q", "r"]},
            },
        },
        "required": ["paquet", "cartes"],
    },
    main=False,
)
def flashcards_add(paquet: str, cartes: list) -> str:
    today = date.today().isoformat()
    with jsonstore.lock():
        items = _load()
        known = {(c["paquet"], c["q"].strip().lower()) for c in items}
        new = [{"id": uuid.uuid4().hex[:6], "paquet": paquet.strip().lower(), "q": c["q"].strip(), "r": c["r"].strip(),
                "boite": 1, "prochaine": today} for c in cartes
               if c.get("q") and (paquet.strip().lower(), c["q"].strip().lower()) not in known]
        jsonstore.save("flashcards", items + new)
    return f"{len(new)} carte(s) ajoutée(s) au paquet « {paquet} »." + (" (doublons ignorés)" if len(new) < len(cartes) else "")


@tool(
    "Donne les cartes à réviser aujourd'hui (questions + réponses attendues, à NE PAS montrer avant que Julen ait répondu).",
    {
        "type": "object",
        "properties": {"paquet": {"type": "string", "description": "Paquet (vide = tous)"}, "nombre": {"type": "integer", "description": "défaut 10"}},
    },
    main=False,
)
def flashcards_due(paquet: str = "", nombre: int = 10) -> str:
    today = date.today().isoformat()
    due = [c for c in _load() if c["prochaine"] <= today and (not paquet or c["paquet"] == paquet.strip().lower())]
    if not due:
        return "Rien à réviser aujourd'hui" + (f" dans « {paquet} »." if paquet else ".")
    due.sort(key=lambda c: (c["boite"], c["prochaine"]))
    sel = due[: max(1, nombre)]
    return f"{len(due)} carte(s) à réviser, voici les {len(sel)} premières :\n" + "\n".join(
        f"- [{c['id']}] ({c['paquet']}, boîte {c['boite']}) Q : {c['q']}  ||  R attendue : {c['r']}" for c in sel)


@tool(
    "Enregistre le résultat de Julen sur une carte : réussie (elle monte d'une boîte et revient plus tard) "
    "ou ratée (elle retourne en boîte 1, à revoir demain).",
    {"type": "object", "properties": {"id": {"type": "string"}, "reussie": {"type": "boolean"}}, "required": ["id", "reussie"]},
    main=False,
)
def flashcards_answer(id: str, reussie: bool) -> str:
    with jsonstore.lock():
        items = _load()
        c = next((x for x in items if x["id"] == id), None)
        if not c:
            return "Carte introuvable."
        c["boite"] = min(5, c["boite"] + 1) if reussie else 1
        c["prochaine"] = (date.today() + timedelta(days=INTERVALLES[c["boite"]])).isoformat()
        jsonstore.save("flashcards", items)
    return f"Carte en boîte {c['boite']}, prochaine révision le {date.fromisoformat(c['prochaine']):%d/%m}."


@tool("État des paquets de révision : nombre de cartes, maîtrise, cartes dues aujourd'hui.", main=False)
def flashcards_stats() -> str:
    items = _load()
    if not items:
        return "Aucune carte de révision pour l'instant."
    today = date.today().isoformat()
    out = []
    for p in sorted({c["paquet"] for c in items}):
        cs = [c for c in items if c["paquet"] == p]
        boxes = Counter(c["boite"] for c in cs)
        due = sum(c["prochaine"] <= today for c in cs)
        out.append(f"- {p} : {len(cs)} cartes, {boxes[4] + boxes[5]} maîtrisées (boîte 4-5), {due} à revoir aujourd'hui")
    return "\n".join(out)
