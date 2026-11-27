"""Sport : objectif, journal des séances (salle, natation, course) et progression. Données : data/sport.json."""
from collections import defaultdict
from datetime import date, timedelta

from jarvis_core import jsonstore
from jarvis_core.plugins import tool

ACTIVITES = ["salle", "natation", "course", "marche", "vélo", "autre"]


def _load() -> dict:
    return jsonstore.load("sport", {"profile": {}, "sessions": []})


@tool(
    "Enregistre ou met à jour le profil sportif de Julen : objectif, niveau, disponibilités, contraintes.",
    {
        "type": "object",
        "properties": {
            "objectif": {"type": "string", "description": "ex. « courir 10 km en moins d'1 h d'ici juin », « prendre du muscle »"},
            "echeance": {"type": "string", "description": "AAAA-MM-JJ si l'objectif est daté"},
            "niveau": {"type": "string", "description": "ex. « débute la course depuis 2 semaines, salle depuis 1 an »"},
            "seances_par_semaine": {"type": "integer"},
            "disponibilites": {"type": "string", "description": "ex. « soirs de semaine après 18 h, samedi matin »"},
            "contraintes": {"type": "string", "description": "blessures, matériel, piscine/salle fréquentées, budget"},
        },
    },
    main=False,
)
def sport_profile_set(objectif: str = "", echeance: str = "", niveau: str = "", seances_par_semaine: int = 0,
                      disponibilites: str = "", contraintes: str = "") -> str:
    with jsonstore.lock():
        d = _load()
        p = d["profile"]
        for k, v in dict(objectif=objectif, echeance=echeance, niveau=niveau, seances_par_semaine=seances_par_semaine,
                         disponibilites=disponibilites, contraintes=contraintes).items():
            if v:
                p[k] = v
        p["maj"] = date.today().isoformat()
        jsonstore.save("sport", d)
    return "Profil sportif enregistré : " + " ; ".join(f"{k} = {v}" for k, v in p.items() if k != "maj")


@tool("Affiche le profil sportif (objectif, niveau, disponibilités, contraintes).", main=False)
def sport_profile_get() -> str:
    p = _load()["profile"]
    if not p:
        return "Aucun profil sportif : demande à Julen son objectif, son niveau et ses disponibilités."
    return "\n".join(f"- {k} : {v}" for k, v in p.items())


@tool(
    "Enregistre une séance de sport faite (salle, natation, course…).",
    {
        "type": "object",
        "properties": {
            "activite": {"type": "string", "enum": ACTIVITES},
            "duree_min": {"type": "integer"},
            "distance_km": {"type": "number", "description": "course/natation/vélo (natation : 1,5 = 1500 m)"},
            "intensite": {"type": "integer", "description": "Ressenti de l'effort 1-10"},
            "details": {"type": "string", "description": "ex. « fractionné 6x400 m », « pecs/triceps, développé couché 4x8 à 50 kg »"},
            "day": {"type": "string", "description": "AAAA-MM-JJ (défaut : aujourd'hui)"},
        },
        "required": ["activite"],
    },
)
def sport_log(activite: str, duree_min: int = 0, distance_km: float = 0, intensite: int = 0, details: str = "", day: str = "") -> str:
    s = {"day": day or date.today().isoformat(), "activite": activite if activite in ACTIVITES else "autre",
         "duree_min": duree_min, "distance_km": distance_km, "intensite": intensite, "details": details}
    with jsonstore.lock():
        d = _load()
        d["sessions"].append(s)
        jsonstore.save("sport", d)
    extra = f", {distance_km:g} km" if distance_km else ""
    return f"Séance enregistrée : {s['activite']} {duree_min} min{extra} le {s['day']}. " + _streak_text(d["sessions"])


def _streak_text(sessions) -> str:
    days = {s["day"] for s in sessions}
    weeks, wk = 0, date.today() - timedelta(days=date.today().weekday())
    while any((wk + timedelta(days=i)).isoformat() in days for i in range(7)):
        weeks += 1
        wk -= timedelta(days=7)
    return f"Série en cours : {weeks} semaine(s) consécutive(s) avec au moins une séance." if weeks else ""


@tool(
    "Bilan sportif des N derniers jours : séances, volume par activité, régularité, dernières séances.",
    {"type": "object", "properties": {"days": {"type": "integer", "description": "Défaut 28"}}},
)
def sport_history(days: int = 28) -> str:
    d = _load()
    since = (date.today() - timedelta(days=max(1, days) - 1)).isoformat()
    ss = sorted((s for s in d["sessions"] if s["day"] >= since), key=lambda s: s["day"])
    if not ss:
        return f"Aucune séance sur les {days} derniers jours."
    by = defaultdict(lambda: {"n": 0, "min": 0, "km": 0.0})
    for s in ss:
        b = by[s["activite"]]
        b["n"] += 1
        b["min"] += s.get("duree_min") or 0
        b["km"] += s.get("distance_km") or 0
    lines = [f"{len(ss)} séance(s) sur {days} jours (~{len(ss) / (days / 7):.1f}/semaine)."]
    for a, b in by.items():
        lines.append(f"- {a} : {b['n']} séance(s), {b['min']} min" + (f", {b['km']:g} km" if b["km"] else ""))
    lines.append(_streak_text(d["sessions"]))
    lines.append("Dernières séances :")
    lines += [f"  {s['day']} {s['activite']} {s.get('duree_min') or '?'} min"
              + (f" {s['distance_km']:g} km" if s.get("distance_km") else "")
              + (f" (effort {s['intensite']}/10)" if s.get("intensite") else "")
              + (f" — {s['details']}" if s.get("details") else "") for s in ss[-6:]]
    return "\n".join(x for x in lines if x)
