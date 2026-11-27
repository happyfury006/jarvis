"""Chargement des plugins : outils (Python), agents (.md) et skills (SKILL.md).

    plugins/tools/*.py          -> fonctions décorées avec @tool
    plugins/agents/*.md         -> sous-agents (frontmatter YAML + prompt système)
    plugins/skills/<nom>/SKILL.md -> instructions chargées à la demande
    plugins/persona.md          -> personnalisation de Jarvis (optionnel)
"""
from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    func: Callable[..., Any] | None
    private: bool = False  # True = jamais exposé à Claude, uniquement au modèle local
    confirm: bool = False  # True = l'utilisateur doit valider dans l'interface avant exécution
    main: bool = True  # False = réservé aux agents qui le listent (pas proposé directement à Jarvis)


@dataclass
class Agent:
    name: str
    description: str
    system: str
    brain: str = "claude"  # "claude" ou "local"
    model: str | None = None
    tools: list[str] = field(default_factory=list)  # noms d'outils, ou ["*"]
    server_tools: list[str] = field(default_factory=list)  # ex. ["web_search"] (Claude uniquement)
    private: bool = False  # True = ne peut pas être appelé depuis Claude


@dataclass
class Skill:
    name: str
    description: str
    body: str


def tool(
    description: str,
    parameters: dict | None = None,
    *,
    name: str | None = None,
    private: bool = False,
    confirm: bool = False,
    main: bool = True,
):
    """Décorateur pour déclarer un outil Jarvis dans plugins/tools/*.py."""

    def deco(fn):
        fn._jarvis_tool = Tool(
            name=name or fn.__name__,
            description=description,
            parameters=parameters or {"type": "object", "properties": {}},
            func=fn,
            private=private,
            confirm=confirm,
            main=main,
        )
        return fn

    return deco


def _frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return {}, text.strip()
    return (yaml.safe_load(m.group(1)) or {}), m.group(2).strip()


class Registry:
    def __init__(self, root: Path):
        self.root = root
        self.load()

    def load(self) -> None:
        self.tools: dict[str, Tool] = {}
        self.agents: dict[str, Agent] = {}
        self.skills: dict[str, Skill] = {}
        self.errors: list[str] = []
        self.persona = ""

        persona = self.root / "persona.md"
        if persona.exists():
            self.persona = persona.read_text(encoding="utf-8").strip()
        self.personality = ""
        personality = self.root / "personnalite.md"
        if personality.exists():
            self.personality = personality.read_text(encoding="utf-8").strip()

        for path in sorted((self.root / "tools").glob("*.py")):
            if path.name.startswith("_"):
                continue
            try:
                mod_name = f"jarvis_plugin_{path.stem}"
                spec = importlib.util.spec_from_file_location(mod_name, path)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[mod_name] = mod
                spec.loader.exec_module(mod)
                for obj in vars(mod).values():
                    t = getattr(obj, "_jarvis_tool", None)
                    if isinstance(t, Tool):
                        self.tools[t.name] = t
            except Exception as e:  # un plugin cassé ne doit pas bloquer Jarvis
                self.errors.append(f"tools/{path.name} : {e}")

        for path in sorted((self.root / "agents").glob("*.md")):
            try:
                meta, body = _frontmatter(path.read_text(encoding="utf-8"))
                a = Agent(
                    name=meta.get("name", path.stem),
                    description=meta.get("description", ""),
                    system=body,
                    brain=meta.get("brain", "claude"),
                    model=meta.get("model"),
                    tools=list(meta.get("tools") or []),
                    server_tools=list(meta.get("server_tools") or []),
                    private=bool(meta.get("private", False)),
                )
                if a.brain not in ("claude", "local"):
                    raise ValueError("brain doit valoir 'claude' ou 'local'")
                self.agents[a.name] = a
            except Exception as e:
                self.errors.append(f"agents/{path.name} : {e}")

        for path in sorted((self.root / "skills").glob("*/SKILL.md")):
            try:
                meta, body = _frontmatter(path.read_text(encoding="utf-8"))
                s = Skill(meta.get("name", path.parent.name), meta.get("description", ""), body)
                self.skills[s.name] = s
            except Exception as e:
                self.errors.append(f"skills/{path.parent.name} : {e}")

    def summary(self) -> dict:
        return {
            "tools": [
                {"name": t.name, "description": t.description, "private": t.private, "confirm": t.confirm}
                for t in self.tools.values()
            ],
            "agents": [
                {"name": a.name, "description": a.description, "brain": a.brain, "private": a.private}
                for a in self.agents.values()
            ],
            "skills": [{"name": s.name, "description": s.description} for s in self.skills.values()],
            "errors": self.errors,
        }
