"""Jarvis v0 — agent texte avec outils Gmail + Calendar.

Lancement :  python agent.py
Quitter   :  'exit' ou Ctrl+C
"""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import anthropic
from dotenv import load_dotenv

from auth import get_services
from tools_google import TOOLS, dispatch

load_dotenv()

MODEL = os.getenv("JARVIS_MODEL", "claude-sonnet-5-5")
MAX_STEPS = 15  # garde-fou : nombre max d'appels d'outils par demande


def system_prompt() -> str:
    now = datetime.now(ZoneInfo("Europe/Paris"))
    return (
        "Tu es Jarvis, l'assistant personnel de Julen. Tu réponds en français, de façon brève.\n"
        f"Date et heure actuelles : {now:%A %d %B %Y, %H:%M} (Europe/Paris).\n"
        "Règles :\n"
        "- Utilise les outils plutôt que de deviner.\n"
        "- Avant de créer un événement, vérifie les conflits avec list_events.\n"
        "- Tu ne peux pas envoyer de mail : tu crées des brouillons.\n"
        "- Si une demande est ambiguë (date, destinataire), demande avant d'agir."
    )


def run_turn(client, messages, gmail, calendar):
    """Boucle agent : le LLM appelle des outils jusqu'à produire une réponse finale."""
    for _ in range(MAX_STEPS):
        resp = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            system=system_prompt(),
            tools=TOOLS,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})

        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")

        results = []
        for block in resp.content:
            if block.type != "tool_use":
                continue
            print(f"  🔧 {block.name}({json.dumps(block.input, ensure_ascii=False)})")
            try:
                out = dispatch(block.name, block.input, gmail, calendar)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(out, ensure_ascii=False, default=str),
                })
            except Exception as e:  # on renvoie l'erreur au LLM pour qu'il s'adapte
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": f"Erreur : {e}",
                    "is_error": True,
                })
        messages.append({"role": "user", "content": results})

    return "(Arrêt : trop d'étapes pour cette demande.)"


def main():
    client = anthropic.Anthropic()  # lit ANTHROPIC_API_KEY
    gmail, calendar = get_services()
    messages = []
    print("Jarvis v0 prêt. Tape 'exit' pour quitter.\n")
    while True:
        try:
            user = input("toi > ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if user.lower() in ("exit", "quit"):
            break
        if not user:
            continue
        messages.append({"role": "user", "content": user})
        print(f"\njarvis > {run_turn(client, messages, gmail, calendar)}\n")


if __name__ == "__main__":
    main()
