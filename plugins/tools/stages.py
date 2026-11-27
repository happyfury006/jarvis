"""Suivi des candidatures de stage (data/stages.json, reste sur la machine)."""
import uuid
from datetime import date, datetime

from jarvis_core import jsonstore
from jarvis_core.plugins import tool

STATUTS = ["à postuler", "postulé", "relancé", "entretien", "test technique", "offre reçue",
           "accepté", "refusé", "sans réponse", "abandonné"]
ACTIFS = {"à postuler", "postulé", "relancé", "entretien", "test technique", "offre reçue"}


def load() -> list[dict]:
    return jsonstore.load("stages", [])


def _save(items):
    jsonstore.save("stages", items)


def _find(items, ref: str):
    ref_l = ref.lower().strip()
    for s in items:
        if s["id"] == ref_l:
            return s
    matches = [s for s in items if ref_l in s["entreprise"].lower()]
    return matches[0] if len(matches) == 1 else None


def _line(s: dict) -> str:
    bits = [f"[{s['id']}] {s['entreprise']} — {s['poste']} : {s['statut']}"]
    if s.get("date_candidature"):
        bits.append(f"postulé le {s['date_candidature']}")
    if s.get("prochaine_etape"):
        bits.append(f"prochaine étape : {s['prochaine_etape']}")
    if s.get("date_relance"):
        bits.append(f"relance prévue le {s['date_relance']}")
    return " · ".join(bits)


def a_relancer(jours: int = 10) -> list[dict]:
    """Candidatures « postulé » sans nouvelles depuis `jours` jours (pour le briefing)."""
    today = date.today()
    out = []
    for s in load():
        if s["statut"] in ("postulé", "relancé") and s.get("date_candidature"):
            last = date.fromisoformat(s.get("derniere_maj", s["date_candidature"])[:10])
            if (today - last).days >= jours:
                out.append(s)
    return out


@tool(
    "Ajoute une candidature de stage au suivi.",
    {
        "type": "object",
        "properties": {
            "entreprise": {"type": "string"},
            "poste": {"type": "string"},
            "lien": {"type": "string", "description": "URL de l'offre"},
            "lieu": {"type": "string"},
            "statut": {"type": "string", "enum": STATUTS},
            "date_candidature": {"type": "string", "description": "AAAA-MM-JJ (défaut : aujourd'hui si statut « postulé »)"},
            "contact": {"type": "string", "description": "Nom / e-mail du recruteur"},
            "notes": {"type": "string"},
        },
        "required": ["entreprise", "poste"],
    },
)
def stage_add(entreprise: str, poste: str, lien: str = "", lieu: str = "", statut: str = "postulé",
              date_candidature: str = "", contact: str = "", notes: str = "") -> str:
    if statut not in STATUTS:
        return f"Statut inconnu. Choix : {', '.join(STATUTS)}"
    if statut == "postulé" and not date_candidature:
        date_candidature = date.today().isoformat()
    s = {
        "id": uuid.uuid4().hex[:5], "entreprise": entreprise, "poste": poste, "lien": lien, "lieu": lieu,
        "statut": statut, "date_candidature": date_candidature, "contact": contact, "notes": notes,
        "prochaine_etape": "", "date_relance": "", "historique": [f"{date.today()} : {statut}"],
        "derniere_maj": datetime.now().isoformat(timespec="minutes"),
    }
    with jsonstore.lock():
        items = load()
        items.append(s)
        _save(items)
    return "Candidature ajoutée : " + _line(s)


@tool(
    "Met à jour une candidature (statut, prochaine étape, notes…). "
    "`ref` = identifiant ou nom de l'entreprise.",
    {
        "type": "object",
        "properties": {
            "ref": {"type": "string"},
            "statut": {"type": "string", "enum": STATUTS},
            "prochaine_etape": {"type": "string", "description": "ex. « entretien RH le 2026-12-02 à 10h »"},
            "date_relance": {"type": "string", "description": "AAAA-MM-JJ"},
            "notes": {"type": "string", "description": "Ajouté aux notes existantes"},
            "contact": {"type": "string"},
        },
        "required": ["ref"],
    },
)
def stage_update(ref: str, statut: str = "", prochaine_etape: str = "", date_relance: str = "",
                 notes: str = "", contact: str = "") -> str:
    with jsonstore.lock():
        items = load()
        s = _find(items, ref)
        if not s:
            return f"Candidature introuvable ou ambiguë : « {ref} ». Utilise l'identifiant (stage_list)."
        if statut:
            if statut not in STATUTS:
                return f"Statut inconnu. Choix : {', '.join(STATUTS)}"
            if statut != s["statut"]:
                s["historique"].append(f"{date.today()} : {statut}")
            s["statut"] = statut
        if prochaine_etape:
            s["prochaine_etape"] = prochaine_etape
        if date_relance:
            s["date_relance"] = date_relance
        if contact:
            s["contact"] = contact
        if notes:
            s["notes"] = (s.get("notes", "") + f"\n[{date.today()}] {notes}").strip()
        s["derniere_maj"] = datetime.now().isoformat(timespec="minutes")
        _save(items)
    return "Mis à jour : " + _line(s)


@tool(
    "Liste les candidatures de stage (toutes, ou seulement les actives).",
    {
        "type": "object",
        "properties": {
            "actives_seulement": {"type": "boolean", "description": "Défaut : true"},
            "details": {"type": "boolean", "description": "Inclure notes, contact, lien et historique"},
        },
    },
)
def stage_list(actives_seulement: bool = True, details: bool = False) -> str:
    items = load()
    if actives_seulement:
        items = [s for s in items if s["statut"] in ACTIFS]
    if not items:
        return "Aucune candidature" + (" active." if actives_seulement else ".")
    lines = []
    for s in items:
        lines.append(_line(s))
        if details:
            for k in ("lieu", "lien", "contact", "notes"):
                if s.get(k):
                    lines.append(f"    {k} : {s[k]}")
            lines.append("    historique : " + " → ".join(s.get("historique", [])))
    relance = a_relancer()
    if relance:
        lines.append("\nSans nouvelles depuis 10 jours ou plus (à relancer ?) : " + ", ".join(s["entreprise"] for s in relance))
    return "\n".join(lines)


@tool(
    "Supprime une candidature du suivi.",
    {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]},
    confirm=True,
)
def stage_delete(ref: str) -> str:
    with jsonstore.lock():
        items = load()
        s = _find(items, ref)
        if not s:
            return f"Candidature introuvable : {ref}"
        items.remove(s)
        _save(items)
    return f"Supprimé : {s['entreprise']} — {s['poste']}"
