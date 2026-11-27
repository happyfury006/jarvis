"""Liste de tâches (to-do) avec échéances et priorités. Données : data/taches.json."""
import uuid
from datetime import date, datetime

from jarvis_core import jsonstore
from jarvis_core.plugins import tool

PRIO = {"haute": 0, "normale": 1, "basse": 2}


def _fmt(t: dict) -> str:
    due = ""
    if t.get("echeance"):
        d = date.fromisoformat(t["echeance"])
        delta = (d - date.today()).days
        due = " · " + ("⚠ en retard" if delta < 0 else "aujourd'hui" if delta == 0 else "demain" if delta == 1
                       else f"dans {delta} j") + f" ({d:%d/%m})"
    prio = " ❗" if t.get("priorite") == "haute" else ""
    proj = f" [{t['projet']}]" if t.get("projet") else ""
    return f"- [{t['id']}]{prio} {t['texte']}{proj}{due}"


@tool(
    "Ajoute une tâche à la to-do de Julen (devoir, rendu, démarche, chose à faire), avec échéance et priorité optionnelles.",
    {
        "type": "object",
        "properties": {
            "texte": {"type": "string"},
            "echeance": {"type": "string", "description": "AAAA-MM-JJ"},
            "priorite": {"type": "string", "enum": list(PRIO)},
            "projet": {"type": "string", "description": "ex. « fac », « stage », « BDE », « perso »"},
        },
        "required": ["texte"],
    },
)
def todo_add(texte: str, echeance: str = "", priorite: str = "normale", projet: str = "") -> str:
    if echeance:
        try:
            date.fromisoformat(echeance)
        except ValueError:
            return "Échéance invalide : format AAAA-MM-JJ attendu."
    t = {"id": uuid.uuid4().hex[:5], "texte": texte.strip(), "echeance": echeance, "priorite": priorite if priorite in PRIO else "normale",
         "projet": projet.strip(), "cree": datetime.now().isoformat(timespec="minutes"), "fait": None}
    with jsonstore.lock():
        items = jsonstore.load("taches", [])
        items.append(t)
        jsonstore.save("taches", items)
    return "Tâche ajoutée : " + _fmt(t)[2:]


@tool(
    "Liste les tâches de Julen, les plus urgentes d'abord (en retard, échéance proche, priorité haute).",
    {
        "type": "object",
        "properties": {
            "projet": {"type": "string", "description": "Filtrer par projet"},
            "faites": {"type": "boolean", "description": "true = les tâches terminées récemment"},
        },
    },
)
def todo_list(projet: str = "", faites: bool = False) -> str:
    items = jsonstore.load("taches", [])
    items = [t for t in items if bool(t.get("fait")) == faites and (not projet or t.get("projet", "").lower() == projet.lower())]
    if not items:
        return "Aucune tâche terminée." if faites else "Aucune tâche en cours. Tout est fait, ou rien n'a été noté."
    if faites:
        items = sorted(items, key=lambda t: t["fait"], reverse=True)[:15]
        return "\n".join(f"- ✔ {t['texte']} ({t['fait'][:10]})" for t in items)
    items.sort(key=lambda t: (t.get("echeance") or "9999", PRIO.get(t.get("priorite"), 1)))
    return f"{len(items)} tâche(s) en cours :\n" + "\n".join(_fmt(t) for t in items)


@tool(
    "Marque une ou plusieurs tâches comme faites (identifiants donnés par todo_list).",
    {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}}, "required": ["ids"]},
)
def todo_done(ids: list) -> str:
    done = []
    with jsonstore.lock():
        items = jsonstore.load("taches", [])
        for t in items:
            if t["id"] in ids and not t.get("fait"):
                t["fait"] = datetime.now().isoformat(timespec="minutes")
                done.append(t["texte"])
        jsonstore.save("taches", items)
    return ("Terminé : " + " ; ".join(done)) if done else "Aucune tâche trouvée avec ces identifiants."


@tool(
    "Modifie (texte, échéance, priorité, projet) ou supprime une tâche.",
    {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "supprimer": {"type": "boolean"},
            "texte": {"type": "string"},
            "echeance": {"type": "string", "description": "AAAA-MM-JJ, ou « aucune »"},
            "priorite": {"type": "string", "enum": list(PRIO)},
            "projet": {"type": "string"},
        },
        "required": ["id"],
    },
)
def todo_edit(id: str, supprimer: bool = False, texte: str = "", echeance: str = "", priorite: str = "", projet: str = "") -> str:
    with jsonstore.lock():
        items = jsonstore.load("taches", [])
        t = next((x for x in items if x["id"] == id), None)
        if not t:
            return "Aucune tâche avec cet identifiant."
        if supprimer:
            items.remove(t)
            jsonstore.save("taches", items)
            return f"Tâche supprimée : {t['texte']}"
        if texte:
            t["texte"] = texte
        if echeance:
            t["echeance"] = "" if echeance == "aucune" else echeance
        if priorite in PRIO:
            t["priorite"] = priorite
        if projet:
            t["projet"] = projet
        jsonstore.save("taches", items)
    return "Tâche modifiée : " + _fmt(t)[2:]
