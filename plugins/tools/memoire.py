"""Outils de mémoire à long terme : Jarvis retient ce qui compte pour Julen."""
from jarvis_core import memory
from jarvis_core.plugins import tool


@tool(
    "Retient durablement un fait utile sur Julen (préférence, projet, habitude, objectif, personne importante…). "
    "À utiliser de toi-même quand il partage quelque chose de durable, sans demander la permission à chaque fois. "
    "Formule le fait à la 3e personne, court et autonome (ex. « Préfère réviser le soir »). "
    "sensitive=true pour tout ce qui touche à la santé, l'argent, l'intime, la famille ou l'identité administrative.",
    {
        "type": "object",
        "properties": {
            "fact": {"type": "string"},
            "category": {"type": "string", "enum": memory.CATEGORIES},
            "sensitive": {"type": "boolean"},
        },
        "required": ["fact", "category"],
    },
)
def remember(fact: str, category: str = "autre", sensitive: bool = False) -> str:
    it = memory.add(fact, category, sensitive)
    return f"Retenu [{it['id']}]{' (sensible, local uniquement)' if it['sensitive'] else ''} : {it['text']}"


@tool(
    "Oublie un souvenir (identifiant, ou texte qu'il contient), quand Julen le demande ou qu'une info est devenue fausse.",
    {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]},
)
def forget(ref: str) -> str:
    gone = memory.delete(ref)
    return ("Oublié : " + " ; ".join(g["text"] for g in gone)) if gone else "Je n'ai rien trouvé à oublier."


def _search(query: str, include_sensitive: bool) -> str:
    q = query.lower()
    hits = [i for i in memory.all_items()
            if (include_sensitive or not i["sensitive"]) and (q in i["text"].lower() or q in i["category"])]
    if not hits:
        return "Rien en mémoire sur ce sujet."
    return "\n".join(f"- [{i['id']}] ({i['category']}{', sensible' if i['sensitive'] else ''}) {i['text']}" for i in hits)


@tool(
    "Cherche dans la mémoire ce que Jarvis sait sur un sujet concernant Julen (souvenirs non sensibles).",
    {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
)
def recall(query: str) -> str:
    return _search(query, include_sensitive=False)


@tool(
    "Cherche dans TOUTE la mémoire, souvenirs sensibles compris (modèle local uniquement).",
    {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    private=True,
)
def recall_private(query: str) -> str:
    return _search(query, include_sensitive=True)
