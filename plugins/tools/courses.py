"""Liste de courses (data/courses.json)."""
from jarvis_core import jsonstore
from jarvis_core.plugins import tool


@tool(
    "Ajoute un ou plusieurs articles à la liste de courses.",
    {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}}}, "required": ["items"]},
)
def courses_add(items: list) -> str:
    with jsonstore.lock():
        cur = jsonstore.load("courses", [])
        low = {c.lower() for c in cur}
        added = [i.strip() for i in items if i.strip() and i.strip().lower() not in low]
        jsonstore.save("courses", cur + added)
    return f"Ajouté à la liste : {', '.join(added)}." if added else "Déjà dans la liste."


@tool("Affiche la liste de courses.")
def courses_list() -> str:
    cur = jsonstore.load("courses", [])
    return ("Liste de courses : " + ", ".join(cur)) if cur else "La liste de courses est vide."


@tool(
    "Retire des articles de la liste de courses (ou tout si items est vide).",
    {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}}}},
)
def courses_remove(items: list | None = None) -> str:
    with jsonstore.lock():
        cur = jsonstore.load("courses", [])
        if not items:
            jsonstore.save("courses", [])
            return "Liste de courses vidée."
        rm = {i.strip().lower() for i in items}
        jsonstore.save("courses", [c for c in cur if c.lower() not in rm])
    return "Retiré de la liste."
