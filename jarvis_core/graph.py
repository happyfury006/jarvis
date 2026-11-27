"""Construit le « cerveau » de Jarvis sous forme de graphe (nœuds + liens) pour l'interface."""
from __future__ import annotations

from collections import Counter

from . import history, jsonstore, models
from .orchestrator import agent_brain
from .plugins import Registry

# Regroupement des outils en « hubs » thématiques
TOOL_HUBS = {
    "Agenda & rappels": ["agenda_list", "agenda_add", "agenda_find", "agenda_move", "agenda_delete",
                         "remind_me", "reminders_list", "reminder_cancel"],
    "Tâches & focus": ["todo_add", "todo_list", "todo_done", "todo_edit", "focus_start", "focus_stats"],
    "Révisions": ["flashcards_add", "flashcards_due", "flashcards_answer", "flashcards_stats"],
    "Documents": ["doc_save", "doc_list", "clipboard_read", "clipboard_write", "calculate"],
    "Diagnostic PC": ["pc_status", "pc_check", "process_close"],
    "Stages": ["stage_add", "stage_update", "stage_list", "stage_delete"],
    "Mails": ["mail_search", "mail_read", "mail_draft"],
    "Cours": ["cours_list", "cours_search", "cours_read"],
    "Dev": ["dev_projects", "dev_tree", "dev_read", "dev_search", "dev_git", "dev_run"],
    "PC & médias": ["media", "volume", "spotify_search", "games_list", "launch_game", "search_files",
                    "open_path", "open_app", "open_url"],
    "Infos": ["get_datetime", "get_weather", "get_credit_balance", "set_credit_balance"],
    "Web local": ["web_research_local", "web_search_local", "fetch_page"],
    "Coffre": ["add_note", "read_notes"],
    "Mémoire": ["remember", "forget", "recall", "recall_private"],
    "Budget": ["budget_add", "budget_list", "budget_summary", "budget_delete"],
    "Journal": ["journal_add", "journal_read"],
    "Courses": ["courses_add", "courses_list", "courses_remove"],
    "Sport": ["sport_profile_set", "sport_profile_get", "sport_log", "sport_history"],
}


def build(registry: Registry) -> dict:
    nodes: dict[str, dict] = {}
    links: list[dict] = []

    def node(id_, label, type_, desc="", **extra):
        nodes.setdefault(id_, {"id": id_, "label": label, "type": type_, "desc": desc, **extra})

    def link(a, b, kind=""):
        if a in nodes and b in nodes and a != b:
            links.append({"source": a, "target": b, "kind": kind})

    node("jarvis", "J.A.R.V.I.S.", "core", "Le cœur : reçoit tes demandes et choisit qui s'en occupe.")
    sel = models.selected()
    node("brain:claude", f"Claude · {sel['claude']}", "brain", "Cerveau cloud : puissant, rapide.")
    node("brain:local", f"Local · {sel['local']}", "brain", "Cerveau local : rien ne quitte ta machine.")
    link("jarvis", "brain:claude", "brain")
    link("jarvis", "brain:local", "brain")
    node("persona", "Profil de Julen", "memory", "plugins/persona.md : ce que Jarvis sait de toi.")
    link("jarvis", "persona")

    # hubs d'outils
    tool_hub = {}
    for hub, names in TOOL_HUBS.items():
        hid = "hub:" + hub
        node(hid, hub, "hub", f"Regroupe les outils : {', '.join(names)}")
        link("jarvis", hid, "hub")
        for n in names:
            tool_hub[n] = hid
    for t in registry.tools.values():
        tid = "tool:" + t.name
        node(tid, t.name, "tool", t.description, private=t.private, confirm=t.confirm)
        hub = tool_hub.get(t.name)
        if not hub:
            hub = "hub:Autres outils"
            node(hub, "Autres outils", "hub", "Outils ajoutés par tes plugins.")
            link("jarvis", hub, "hub")
        link(hub, tid, "tool")

    # agents
    for a in registry.agents.values():
        aid = "agent:" + a.name
        brain = agent_brain(a, False)
        node(aid, a.name, "agent", a.description, brain=brain, private=a.private, default_brain=a.brain)
        link("jarvis", aid, "agent")
        link(aid, "brain:" + brain, "brain")
        for tname in a.tools:
            link(aid, "tool:" + tname, "uses")
        for st in a.server_tools:
            sid = "web:" + st
            node(sid, st.replace("_", " "), "tool", "Outil web hébergé par Anthropic (Claude uniquement).")
            link(aid, sid, "uses")

    # skills
    for s in registry.skills.values():
        sid = "skill:" + s.name
        node(sid, s.name, "skill", s.description)
        link("jarvis", sid, "skill")

    # candidatures
    for s in jsonstore.load("stages", []):
        cid = "stage:" + s["id"]
        node(cid, s["entreprise"], "stage", f"{s['poste']} — {s['statut']}" +
             (f" · {s['prochaine_etape']}" if s.get("prochaine_etape") else ""), statut=s["statut"])
        link("agent:stages" if "agent:stages" in nodes else "hub:Stages", cid, "stage")

    # conversations récentes -> ce qu'elles ont utilisé
    usage = Counter()
    for c in history.list_all()[:80]:
        state = history.load(c["id"]) or {}
        cid = "conv:" + c["id"]
        used = set()
        for m in state.get("transcript", []):
            for t in m.get("tools", []) or []:
                used.add(t)
        node(cid, c["title"][:48], "conversation", f"{c['count'] // 2} échange(s)", private=c["private"],
             updated=c["updated"])
        link("brain:local" if c["private"] else "brain:claude", cid, "conv")
        for t in used:
            target = "agent:" + t if "agent:" + t in nodes else "tool:" + t
            link(cid, target, "used")
            usage[target] += 1

    # taille des nœuds = nombre de connexions
    degree = Counter()
    for l in links:
        degree[l["source"]] += 1
        degree[l["target"]] += 1
    for n in nodes.values():
        n["degree"] = degree[n["id"]]
        n["uses"] = usage.get(n["id"], 0)
    return {"nodes": list(nodes.values()), "links": links}
