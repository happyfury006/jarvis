"""Notes personnelles : outils PRIVÉS, jamais exposés à Claude (modèle local uniquement)."""
from datetime import datetime

from jarvis_core.config import DATA_DIR
from jarvis_core.plugins import tool

NOTES = DATA_DIR / "notes.md"


@tool(
    "Enregistre une note personnelle.",
    {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
    private=True,
)
def add_note(text: str) -> str:
    DATA_DIR.mkdir(exist_ok=True)
    with NOTES.open("a", encoding="utf-8") as f:
        f.write(f"- [{datetime.now():%Y-%m-%d %H:%M}] {text}\n")
    return "Note enregistrée."


@tool("Lit toutes les notes personnelles enregistrées.", private=True)
def read_notes() -> str:
    if not NOTES.exists():
        return "Aucune note pour l'instant."
    return NOTES.read_text(encoding="utf-8")
