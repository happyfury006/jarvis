"""Mémoire à long terme de Jarvis sur Julen (data/memory.json, reste sur la machine).

Deux niveaux :
  - souvenir ordinaire (goûts, projets, habitudes)  -> utilisable par Claude et par le modèle local ;
  - souvenir sensible (santé, argent, intime, identité) -> réservé au modèle local, jamais envoyé à Claude.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from . import jsonstore

CATEGORIES = ["identité", "études", "stage", "projets", "goûts", "habitudes", "relations", "santé", "argent", "autre"]
ALWAYS_SENSITIVE = {"santé", "argent"}


def all_items() -> list[dict]:
    return jsonstore.load("memory", [])


def add(text: str, category: str = "autre", sensitive: bool = False, source: str = "jarvis") -> dict:
    text = text.strip()
    if category not in CATEGORIES:
        category = "autre"
    sensitive = bool(sensitive) or category in ALWAYS_SENSITIVE
    with jsonstore.lock():
        items = all_items()
        low = text.lower()
        for it in items:  # évite les doublons exacts
            if it["text"].lower() == low:
                return it
        item = {"id": uuid.uuid4().hex[:6], "text": text, "category": category, "sensitive": sensitive,
                "created": datetime.now().isoformat(timespec="minutes"), "source": source}
        items.append(item)
        jsonstore.save("memory", items)
    return item


def delete(ref: str) -> list[dict]:
    """Supprime par identifiant, ou tous les souvenirs contenant le texte donné."""
    ref_l = ref.lower().strip()
    with jsonstore.lock():
        items = all_items()
        gone = [i for i in items if i["id"] == ref_l] or [i for i in items if ref_l and ref_l in i["text"].lower()]
        jsonstore.save("memory", [i for i in items if i not in gone])
    return gone


def update(ref: str, text: str | None = None, sensitive: bool | None = None, category: str | None = None) -> dict | None:
    with jsonstore.lock():
        items = all_items()
        for it in items:
            if it["id"] == ref:
                if text:
                    it["text"] = text.strip()
                if category in CATEGORIES:
                    it["category"] = category
                if sensitive is not None:
                    it["sensitive"] = bool(sensitive) or it["category"] in ALWAYS_SENSITIVE
                jsonstore.save("memory", items)
                return it
    return None


def for_prompt(private: bool, limit: int = 80) -> str:
    """Bloc à insérer dans le prompt. En mode Claude, les souvenirs sensibles sont exclus."""
    items = [i for i in all_items() if private or not i.get("sensitive")]
    if not items:
        return ""
    items = items[-limit:]
    by_cat: dict[str, list[str]] = {}
    for i in items:
        by_cat.setdefault(i["category"], []).append(i["text"])
    lines = ["## Ce que tu as appris sur Julen (ta mémoire)"]
    for cat in CATEGORIES:
        if cat in by_cat:
            lines.append(f"- {cat} : " + " ; ".join(by_cat[cat]))
    return "\n".join(lines)
