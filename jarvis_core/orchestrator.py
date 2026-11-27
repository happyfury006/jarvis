"""Jarvis : choisit le cerveau (Claude ou local), expose outils/agents/skills, garde l'historique.

Règle de confidentialité :
  - Les échanges traités en local ne sont JAMAIS ajoutés à l'historique envoyé à Claude.
  - En contexte privé, un agent « claude » est forcé en local.
  - Les outils/agents marqués `private` ne sont jamais proposés à Claude.
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from datetime import datetime

from . import config, history, jsonstore, memory, models
from .claude_brain import ClaudeBrain
from .local_brain import LocalBrain
from .plugins import Registry, Tool

LOCAL_PREFIXES = ("local:", "privé:", "prive:", "en privé,", "en privé :")
CLAUDE_PREFIXES = ("claude:", "cloud:")


JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def today_fr() -> str:
    n = datetime.now()
    return f"{JOURS[n.weekday()]} {n.day} {MOIS[n.month - 1]} {n.year}"


def now_fr() -> str:
    return f"{today_fr()}, {datetime.now():%H:%M}"


LOCAL_WEB_TOOLS = ["web_research_local", "web_search_local", "fetch_page"]

# Pilotage de l'interface : Jarvis agit directement sur l'écran (notes, vues, panneaux, réglages…)
UI_ACTIONS = {
    "open_note": "ouvrir une note (target : numéro, « dernière », ou mots du sujet)",
    "delete_note": "supprimer une note (target : numéro, « dernière », ou mots du sujet)",
    "clear_notes": "effacer toutes les notes affichées",
    "close": "fermer la note / le panneau / les paramètres ouverts",
    "show_view": "changer de vue (target : graphe | coeur)",
    "open_panel": "ouvrir un détail (target : meteo | conso | systeme | cerveaux)",
    "open_settings": "ouvrir les paramètres (target : memoire | modeles | agents | voix | micro | interface | conso, ou vide)",
    "sidebar": "panneau latéral (target : show | hide)",
    "input_bar": "barre de saisie (target : show | hide)",
    "open_tab": "onglet du panneau latéral (target : archives | stages | systemes | journal)",
    "set_mode": "cerveau utilisé (target : auto | claude | local)",
    "set_model": "modèle (target : nom, ex. haiku, sonnet, opus, qwen3:4b, mistral-nemo)",
    "graph_dim": "graphe en 2D ou 3D (target : 2d | 3d)",
    "graph_rotation": "rotation du graphe 3D (target : on | off)",
    "graph_focus": "mettre en avant un nœud du graphe (target : nom d'agent, d'outil ou de hub)",
    "new_conversation": "démarrer une nouvelle conversation",
    "open_conversation": "rouvrir une conversation des archives (target : mots du titre)",
    "option": "réglage (target : voix on|off, sons on|off, ecoute on|off)",
    "stop_voice": "faire taire Jarvis (arrêter la lecture en cours)",
}


def agent_brain(agent, private: bool) -> str:
    """Cerveau effectif d'un agent.

    1. Agent privé, ou demande traitée en privé -> toujours local (rien ne part chez Claude).
    2. Sinon, le choix fait dans l'interface (onglet Systèmes) s'il existe.
    3. Sinon, le cerveau par défaut déclaré dans le fichier de l'agent.
    """
    if agent.private or private:
        return "local"
    choice = models.agent_choice(agent.name)
    if choice:
        return "claude" if models.is_claude(choice) else "local"
    return agent.brain


def agent_model(agent, brain: str) -> str:
    """Modèle effectif d'un agent pour le cerveau donné."""
    choice = models.agent_choice(agent.name)
    if choice and models.is_claude(choice) == (brain == "claude"):
        return choice
    if agent.model and agent.brain == brain:
        return agent.model
    return models.selected()[brain]


def route(text: str, mode: str) -> tuple[str, str, str]:
    """Renvoie (cerveau, texte nettoyé, raison)."""
    low = text.lower().strip()
    for p in LOCAL_PREFIXES:
        if low.startswith(p):
            return "local", text.strip()[len(p):].strip(), f"préfixe « {p} »"
    for p in CLAUDE_PREFIXES:
        if low.startswith(p):
            return "claude", text.strip()[len(p):].strip(), f"préfixe « {p} »"
    if mode in ("claude", "local"):
        return mode, text, "mode forcé"
    for kw in config.SENSITIVE_KEYWORDS:
        if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", low):
            return "local", text, f"mot sensible « {kw} »"
    return "claude", text, "par défaut"


class Jarvis:
    def __init__(self, registry: Registry):
        self.registry = registry
        self.claude = ClaudeBrain()
        self.local = LocalBrain()
        self.pending_confirms: dict[str, asyncio.Future] = {}
        self.remote = False  # True quand Julen utilise l'interface depuis un autre appareil (Mac)
        self.reset()

    def reset(self) -> None:
        self.id = history.new_id()
        self.title = ""
        self.transcript: list[dict] = []  # ce qu'affiche l'interface
        self.claude_messages: list = []  # uniquement les échanges faits avec Claude
        self.local_messages: list = []  # tout (reste sur la machine)

    # ---------- sauvegarde ----------

    def to_dict(self) -> dict:
        def plain(msg: dict) -> dict:
            c = msg["content"]
            if isinstance(c, list):
                c = [b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else b for b in c]
            return {**msg, "content": c}

        return {
            "id": self.id,
            "title": self.title,
            "updated": time.time(),
            "transcript": self.transcript,
            "claude_messages": [plain(m) for m in self.claude_messages],
            "local_messages": self.local_messages,
        }

    def load_state(self, d: dict) -> None:
        self.id = d["id"]
        self.title = d.get("title", "")
        self.transcript = d.get("transcript", [])
        self.claude_messages = d.get("claude_messages", [])
        self.local_messages = d.get("local_messages", [])

    # ---------- prompt & outils ----------

    def _agents_for(self, private: bool):
        return [a for a in self.registry.agents.values() if private or not a.private]

    def system_prompt(self, private: bool) -> str:
        lines = [
            "Tu es JARVIS, l'assistant personnel de Julen. Tu réponds en français, de façon concise et "
            "naturelle. Tes réponses sont souvent lues à voix haute : évite les tableaux et le markdown "
            "chargé, sauf demande explicite ou contenu destiné à l'écran (fiche, code, liste longue).",
            "Tu peux utiliser des outils, confier une tâche à un agent spécialisé (outil delegate_to_agent) "
            "et charger un skill (outil load_skill) avant d'appliquer la compétence qu'il décrit.",
        ]
        agents = self._agents_for(private)
        if agents:
            lines.append("\nAgents disponibles :")
            lines += [f"- {a.name} : {a.description} [cerveau : {agent_brain(a, private)}, "
                      f"modèle : {agent_model(a, agent_brain(a, private))}]" for a in agents]
        if self.registry.skills:
            lines.append("\nSkills disponibles :")
            lines += [f"- {s.name} : {s.description}" for s in self.registry.skills.values()]
        lines.append(f"\nNous sommes le {today_fr()}. Pour l'heure exacte, utilise get_datetime.")
        lines.append(
            "Certaines actions (agenda, brouillons de mail, commandes…) demandent une validation de "
            "l'utilisateur dans l'interface : propose-les normalement, il verra une demande de confirmation."
        )
        if getattr(self, "remote", False):
            lines.append(
                "\nJulen te parle depuis son MacBook (à distance, via Tailscale). Les outils qui agissent sur "
                "l'ordinateur (volume, média, Spotify, jeux, applications, fichiers) agissent sur son PC Windows, "
                "pas sur le Mac : précise-le quand c'est utile (ex. « j'ai lancé la musique sur ton PC »)."
            )
        if private:
            lines.append("\nMODE PRIVÉ : tu tournes en local, rien ne quitte la machine.")
        else:
            lines.append(
                "\nLes informations personnelles sensibles sont traitées par un modèle local. "
                "Si l'utilisateur partage ce genre d'information, rappelle-lui qu'il peut préfixer "
                "sa demande par « privé: » ou passer en mode Local."
            )
        if self.registry.personality:
            lines.append("\n" + self.registry.personality)
        if self.registry.persona:
            lines.append("\n" + self.registry.persona)
        mem = memory.for_prompt(private)  # en mode Claude : sans les souvenirs sensibles
        if mem:
            lines.append("\n" + mem)
        return "\n".join(lines)

    def tools_for(
        self, private: bool, allowed: list[str] | None = None, depth: int = 0, web: bool = False
    ) -> list[Tool]:
        tools = [t for t in self.registry.tools.values() if private or not t.private]
        if allowed is not None and "*" not in allowed:
            tools = [t for t in tools if t.name in allowed]
        elif allowed is None:
            tools = [t for t in tools if t.main]  # Jarvis lui-même : outils « rapides » ; le reste via les agents
        if private and web:
            # Cerveau local : recherche web exécutée sur le PC (Claude a ses propres outils web)
            names = {t.name for t in tools}
            tools += [self.registry.tools[n] for n in LOCAL_WEB_TOOLS if n in self.registry.tools and n not in names]
        agents = self._agents_for(private)
        if depth == 0 and agents:
            tools.append(
                Tool(
                    "delegate_to_agent",
                    "Confie une tâche à un agent spécialisé et renvoie son résultat. "
                    "Donne à l'agent une consigne complète et autonome.",
                    {
                        "type": "object",
                        "properties": {
                            "agent": {"type": "string", "enum": [a.name for a in agents]},
                            "task": {"type": "string", "description": "Consigne détaillée pour l'agent"},
                        },
                        "required": ["agent", "task"],
                    },
                    None,
                )
            )
        if depth == 0:
            tools.append(
                Tool(
                    "ui_action",
                    "Agit directement sur l'interface de Jarvis à l'écran quand Julen le demande, quelle que soit "
                    "la formulation (« montre-moi la note sur la météo », « passe en vue graphe », « cache le menu », "
                    "« mets le graphe en 2D », « ouvre ma mémoire »…). Plusieurs appels possibles pour plusieurs "
                    "actions. Après l'action, confirme en quelques mots. Actions : "
                    + " ; ".join(f"{k} = {v}" for k, v in UI_ACTIONS.items()),
                    {
                        "type": "object",
                        "properties": {
                            "action": {"type": "string", "enum": list(UI_ACTIONS)},
                            "target": {"type": "string", "description": "Précision selon l'action (voir la liste)"},
                        },
                        "required": ["action"],
                    },
                    None,
                )
            )
        if self.registry.skills:
            tools.append(
                Tool(
                    "load_skill",
                    "Charge les instructions détaillées d'un skill avant de l'appliquer.",
                    {
                        "type": "object",
                        "properties": {"name": {"type": "string", "enum": list(self.registry.skills)}},
                        "required": ["name"],
                    },
                    None,
                )
            )
        return tools

    # ---------- exécution ----------

    def _executor(self, emit, private: bool, depth: int, tools: list[Tool]):
        allowed = {t.name for t in tools}

        async def execute(name: str, args) -> tuple[str, bool]:
            if not isinstance(args, dict):
                return "Arguments invalides : objet JSON attendu.", True
            await emit({"type": "tool", "name": name, "input": args})
            err = False
            try:
                if name not in allowed:
                    out, err = f"Outil non disponible ici : {name}", True
                elif name == "delegate_to_agent":
                    out = await self._delegate(args.get("agent", ""), args.get("task", ""), emit, private)
                elif name == "ui_action":
                    action, target = str(args.get("action", "")), str(args.get("target", ""))
                    if action not in UI_ACTIONS:
                        out, err = f"Action d'interface inconnue : {action}", True
                    else:
                        await emit({"type": "ui", "action": action, "target": target})
                        out = f"Fait à l'écran : {UI_ACTIONS[action].split(' (')[0]}" + (f" ({target})" if target else "") + "."
                elif name == "load_skill":
                    skill = self.registry.skills.get(args.get("name", ""))
                    out, err = (skill.body, False) if skill else ("Skill inconnu.", True)
                else:
                    t = self.registry.tools[name]
                    missing = [k for k in t.parameters.get("required", []) if k not in args]
                    if missing:
                        out, err = f"Paramètres manquants : {', '.join(missing)}", True
                    elif t.confirm and not await self._ask_confirm(t, args, emit):
                        out, err = "L'utilisateur a refusé (ou n'a pas validé) cette action. Ne la relance pas sans qu'il le demande.", True
                    elif asyncio.iscoroutinefunction(t.func):
                        out = str(await t.func(**args))
                    else:
                        out = str(await asyncio.to_thread(t.func, **args))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                out, err = f"Erreur : {e}", True
            await emit({"type": "tool_result", "name": name, "ok": not err, "preview": out[:240]})
            return out, err

        return execute

    async def _ask_confirm(self, t: Tool, args: dict, emit) -> bool:
        """Demande à l'utilisateur de valider l'action dans l'interface (3 min max)."""
        cid = uuid.uuid4().hex[:10]
        fut = asyncio.get_running_loop().create_future()
        self.pending_confirms[cid] = fut
        await emit({"type": "confirm", "id": cid, "name": t.name, "description": t.description, "args": args})
        try:
            return bool(await asyncio.wait_for(fut, timeout=180))
        except asyncio.TimeoutError:
            return False
        finally:
            self.pending_confirms.pop(cid, None)

    def resolve_confirm(self, cid: str, ok: bool) -> None:
        fut = self.pending_confirms.get(cid)
        if fut and not fut.done():
            fut.set_result(ok)

    async def _delegate(self, name: str, task: str, emit, private: bool) -> str:
        agent = self.registry.agents.get(name)
        if agent is None or (agent.private and not private):
            return f"Agent indisponible : {name}"
        brain = agent_brain(agent, private)
        sub_private = brain == "local"

        async def sub_emit(ev: dict) -> None:
            if ev["type"] == "token":
                await emit({"type": "agent_token", "agent": name, "text": ev["text"]})
            else:
                await emit({**ev, "agent": name})

        # Un agent prévu pour chercher sur le web garde cette capacité en local (outils exécutés sur le PC)
        web = sub_private and any(s in ("web_search", "web_fetch") for s in agent.server_tools)
        tools = self.tools_for(sub_private, allowed=agent.tools, depth=1, web=web)
        execute = self._executor(sub_emit, sub_private, depth=1, tools=tools)
        await emit({"type": "agent", "agent": name, "status": "start", "brain": brain, "model": agent_model(agent, brain)})
        msgs = [{"role": "user", "content": task}]
        system = f"{agent.system}\n\nDate et heure actuelles : {now_fr()} (fuseau Europe/Paris)."
        if self.registry.persona:
            system += "\n\n" + self.registry.persona
        mem = memory.for_prompt(sub_private)  # agent sur Claude : sans les souvenirs sensibles
        if mem:
            system += "\n\n" + mem
        system += ("\n\nTu fais partie de JARVIS : garde son ton (tutoiement, flegme, une touche d'ironie "
                   "bienveillante) sauf si ta mission demande d'être neutre. Si Julen te confie un fait durable "
                   "sur lui, tu peux le retenir avec remember (si l'outil t'est donné).")
        try:
            if brain == "claude":
                out = await self.claude.run(
                    system=system, messages=msgs, tools=tools, server_tools=agent.server_tools,
                    execute=execute, emit=sub_emit, model=agent_model(agent, "claude"),
                )
            else:
                out = await self.local.run(
                    system=system, messages=msgs, tools=tools, execute=execute, emit=sub_emit,
                    model=agent_model(agent, "local"),
                )
        finally:
            await emit({"type": "agent", "agent": name, "status": "end", "brain": brain})
        return out or "(aucun résultat)"

    # ---------- point d'entrée ----------

    async def handle(self, text: str, mode: str, emit) -> str:
        brain, text, reason = route(text, mode)
        if not text:
            return ""
        private = brain == "local"
        await emit({"type": "brain", "brain": brain, "reason": reason, "model": models.selected()[brain]})
        used: list[str] = []

        async def tracking_emit(ev: dict) -> None:
            if ev["type"] == "tool" and "agent" not in ev:
                used.append(ev["input"].get("agent") if ev["name"] == "delegate_to_agent" else ev["name"])
            await emit(ev)

        tools = self.tools_for(private, web=private)
        execute = self._executor(tracking_emit, private, depth=0, tools=tools)
        answer = await self._run(brain, text, tools, execute, tracking_emit)

        if not self.title:
            self.title = text[:70]
        self.transcript += [
            {"role": "user", "text": text, "brain": brain, "t": time.time()},
            {"role": "jarvis", "text": answer, "brain": brain, "reason": reason, "tools": used, "t": time.time()},
        ]
        return answer

    async def _run(self, brain, text, tools, execute, emit) -> str:
        user = {"role": "user", "content": text}

        if brain == "claude":
            n = len(self.claude_messages)
            self.claude_messages.append(user)
            try:
                answer = await self.claude.run(
                    system=self.system_prompt(False), messages=self.claude_messages, tools=tools,
                    server_tools=config.SERVER_TOOLS, execute=execute, emit=emit,
                    model=models.selected()["claude"],
                )
            except BaseException:
                del self.claude_messages[n:]  # historique toujours valide après une erreur/annulation
                raise
            self.local_messages += [user, {"role": "assistant", "content": answer}]
        else:
            n = len(self.local_messages)
            self.local_messages.append(user)
            try:
                answer = await self.local.run(
                    system=self.system_prompt(True), messages=self.local_messages, tools=tools,
                    execute=execute, emit=emit, model=models.selected()["local"],
                )
            except BaseException:
                del self.local_messages[n:]
                raise
        return answer
