"""Catalogue des modèles (Claude + locaux Ollama) et choix de l'utilisateur.

- Modèle principal de chaque cerveau : data/models.json  {"claude": "...", "local": "..."}
- Modèle par agent :                  data/agent_models.json {"agent": "claude-… | modèle-ollama"}
"""
from __future__ import annotations

import httpx

from . import config, jsonstore

CLAUDE_MODELS = [
    {"id": "claude-opus-5-5", "label": "Opus 5.5", "desc": "Le plus capable : raisonnement, code, agents. 4 $ / 20 $ par M tokens."},
    {"id": "claude-sonnet-5-5", "label": "Sonnet 5.5", "desc": "Rapide et très bon au quotidien, 2x moins cher. 2 $ / 10 $."},
    {"id": "claude-haiku-5-5", "label": "Haiku 5.5", "desc": "Ultra rapide et très économique, pour les tâches simples. 0,10 $ / 0,50 $."},
]
LOCAL_HINTS = {
    "qwen3:4b": "Rapide (~2,5 Go) : voix, petites tâches.",
    "qwen3:8b": "Équilibré (~5 Go) : bon raisonnement, outils.",
    "mistral-nemo": "Mistral AI 12B (~7 Go) : excellent en français, plus lent.",
    "llama3.1:8b": "Meta 8B : polyvalent.",
    "gemma3:12b": "Google 12B : très bon mais remplit la carte graphique.",
}


def is_claude(model_id: str) -> bool:
    return model_id.startswith("claude-")


def local_models() -> list[dict]:
    try:
        r = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=3)
        tags = r.json().get("models", [])
    except Exception:
        tags = []
    out = []
    for m in sorted(tags, key=lambda m: m.get("size", 0)):
        name = m["name"].removesuffix(":latest")
        out.append({"id": name, "label": name, "size_gb": round(m.get("size", 0) / 1e9, 1),
                    "desc": LOCAL_HINTS.get(name, "Modèle local Ollama.")})
    return out


def selected() -> dict:
    s = jsonstore.load("models", {})
    return {"claude": s.get("claude", config.CLAUDE_MODEL), "local": s.get("local", config.OLLAMA_MODEL)}


def select(claude: str | None = None, local: str | None = None) -> dict:
    s = selected()
    if claude:
        if claude not in {m["id"] for m in CLAUDE_MODELS}:
            raise ValueError("modèle Claude inconnu")
        s["claude"] = claude
    if local:
        s["local"] = local
    jsonstore.save("models", s)
    return s


def agent_choice(name: str) -> str | None:
    """Modèle choisi pour un agent (ou None = automatique)."""
    m = jsonstore.load("agent_models", {}).get(name)
    if m:
        return m
    legacy = jsonstore.load("agent_brains", {}).get(name)  # ancien réglage « claude / local »
    if legacy == "claude":
        return selected()["claude"]
    if legacy == "local":
        return selected()["local"]
    return None


def set_agent(name: str, choice: str) -> None:
    with jsonstore.lock():
        d = jsonstore.load("agent_models", {})
        if choice == "auto":
            d.pop(name, None)
        else:
            d[name] = choice
        jsonstore.save("agent_models", d)
        legacy = jsonstore.load("agent_brains", {})
        if name in legacy:
            legacy.pop(name)
            jsonstore.save("agent_brains", legacy)


def catalog() -> dict:
    return {"claude": CLAUDE_MODELS, "local": local_models(), "selected": selected()}
