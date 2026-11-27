"""Agenda Google + rappels locaux."""
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from jarvis_core import config, google_api, jsonstore
from jarvis_core.plugins import tool

TZ = ZoneInfo(config.TIMEZONE)
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def _parse(value: str) -> datetime | date:
    value = value.strip()
    if len(value) == 10:
        return date.fromisoformat(value)
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=TZ)


def _fmt_event(e: dict) -> str:
    start = e["start"].get("dateTime") or e["start"].get("date")
    if "T" in start:
        d = datetime.fromisoformat(start).astimezone(TZ)
        when = f"{JOURS[d.weekday()]} {d:%d/%m %H:%M}"
    else:
        d = date.fromisoformat(start)
        when = f"{JOURS[d.weekday()]} {d:%d/%m} (journée)"
    loc = f" @ {e['location']}" if e.get("location") else ""
    cal = f" [{e['_calendar']}]" if e.get("_calendar") else ""
    return f"- {when} : {e.get('summary', '(sans titre)')}{loc}{cal}"


_cal_cache: dict = {"t": 0.0, "items": []}


def _calendars(svc) -> list[dict]:
    """Agendas affichés dans Google Agenda (principal, fac, partagés…), mis en cache 10 min."""
    import time

    if time.time() - _cal_cache["t"] < 600 and _cal_cache["items"]:
        return _cal_cache["items"]
    try:
        items = svc.calendarList().list().execute().get("items", [])
        cals = [{"id": c["id"], "name": c.get("summaryOverride") or c.get("summary", ""), "primary": c.get("primary", False)}
                for c in items if (c.get("selected") or c.get("primary")) and "#weeknum" not in c["id"]]  # pas les n° de semaine
    except Exception:  # ancienne autorisation sans accès à la liste : agenda principal seulement
        cals = [{"id": "primary", "name": "", "primary": True}]
    _cal_cache.update(t=time.time(), items=cals)
    return cals


def _events(start: datetime, end: datetime, query: str = "", limit: int = 100) -> list[dict]:
    svc = google_api.service("calendar", "v3")
    out = []
    for c in _calendars(svc):
        params = dict(calendarId=c["id"], timeMin=start.isoformat(), timeMax=end.isoformat(),
                      singleEvents=True, orderBy="startTime", maxResults=limit)
        if query:
            params["q"] = query
        try:
            for e in svc.events().list(**params).execute().get("items", []):
                e["_calendar"] = "" if c["primary"] else c["name"]
                out.append(e)
        except Exception:
            continue
    key = lambda e: e["start"].get("dateTime") or e["start"].get("date") + "T00:00:00+00:00"  # noqa: E731
    return sorted(out, key=lambda e: datetime.fromisoformat(key(e).replace("Z", "+00:00")).astimezone(TZ).replace(tzinfo=None))


def upcoming_events(hours: float = 2) -> list[dict]:
    """Utilisé par le planificateur pour annoncer les événements proches (tous les agendas)."""
    now = datetime.now(TZ)
    return _events(now, now + timedelta(hours=hours), limit=20)


@tool(
    "Liste les événements de TOUS les agendas Google de l'utilisateur (principal + emploi du temps de la fac, "
    "agendas partagés…) : cours, partiels, rendez-vous, entretiens.",
    {
        "type": "object",
        "properties": {
            "days": {"type": "integer", "description": "Nombre de jours à partir d'aujourd'hui (défaut 7)"},
            "query": {"type": "string", "description": "Filtre texte optionnel (ex. « partiel »)"},
        },
    },
)
def agenda_list(days: int = 7, query: str = "") -> str:
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        items = _events(start, start + timedelta(days=max(1, days)), query)
    except google_api.NotConnected as e:
        return str(e)
    if not items:
        return f"Rien dans l'agenda sur les {days} prochains jours."
    return "\n".join(_fmt_event(e) for e in items)


@tool(
    "Ajoute un événement à l'agenda Google (cours, révision, entretien, deadline…). "
    "Dates au format ISO : « 2026-11-24T14:00 » ou « 2026-11-24 » pour une journée entière.",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "start": {"type": "string", "description": "Début ISO, heure de Paris"},
            "end": {"type": "string", "description": "Fin ISO (défaut : 1 h après le début)"},
            "location": {"type": "string"},
            "description": {"type": "string"},
            "reminder_minutes": {"type": "integer", "description": "Notification avant l'événement (défaut 30)"},
        },
        "required": ["title", "start"],
    },
    confirm=True,
)
def agenda_add(title: str, start: str, end: str = "", location: str = "", description: str = "", reminder_minutes: int = 30) -> str:
    s = _parse(start)
    if isinstance(s, datetime):
        e = _parse(end) if end else s + timedelta(hours=1)
        body = {"start": {"dateTime": s.isoformat(), "timeZone": config.TIMEZONE},
                "end": {"dateTime": e.isoformat(), "timeZone": config.TIMEZONE}}
    else:
        e = _parse(end) if end else s + timedelta(days=1)
        body = {"start": {"date": s.isoformat()}, "end": {"date": e.isoformat()}}
    body.update(summary=title, location=location, description=description,
                reminders={"useDefault": False, "overrides": [{"method": "popup", "minutes": reminder_minutes}]})
    try:
        ev = google_api.service("calendar", "v3").events().insert(calendarId="primary", body=body).execute()
    except google_api.NotConnected as e:
        return str(e)
    return f"Ajouté à l'agenda : {_fmt_event(ev)[2:]}"


@tool(
    "Retrouve des événements de l'agenda PRINCIPAL de Julen avec leur identifiant, pour les déplacer "
    "(agenda_move) ou les supprimer (agenda_delete). Les agendas secondaires (abonnements, agendas partagés) "
    "ne sont pas modifiables. Ne touche à un cours que si Julen le demande explicitement.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Texte à chercher dans le titre (ex. « course », « révision »)"},
            "days": {"type": "integer", "description": "Fenêtre en jours à partir d'aujourd'hui (défaut 14)"},
        },
    },
    main=False,
)
def agenda_find(query: str = "", days: int = 14) -> str:
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        svc = google_api.service("calendar", "v3")
        params = dict(calendarId="primary", timeMin=start.isoformat(), timeMax=(start + timedelta(days=max(1, days))).isoformat(),
                      singleEvents=True, orderBy="startTime", maxResults=50)
        if query:
            params["q"] = query
        items = svc.events().list(**params).execute().get("items", [])
    except google_api.NotConnected as e:
        return str(e)
    if not items:
        return "Aucun événement correspondant dans l'agenda principal."
    return "\n".join(f"{_fmt_event(e)}  (id: {e['id']})" for e in items)


@tool(
    "Déplace ou modifie un événement de l'agenda principal (identifiant donné par agenda_find). "
    "Dates ISO, heure de Paris. Les champs vides ne changent pas.",
    {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "start": {"type": "string", "description": "Nouveau début ISO"},
            "end": {"type": "string", "description": "Nouvelle fin ISO (défaut : même durée qu'avant)"},
            "title": {"type": "string"},
            "location": {"type": "string"},
        },
        "required": ["id"],
    },
    confirm=True,
    main=False,
)
def agenda_move(id: str, start: str = "", end: str = "", title: str = "", location: str = "") -> str:
    try:
        svc = google_api.service("calendar", "v3")
        ev = svc.events().get(calendarId="primary", eventId=id).execute()
    except google_api.NotConnected as e:
        return str(e)
    except Exception:
        return "Événement introuvable (utilise agenda_find pour obtenir l'identifiant)."
    if start:
        s = _parse(start)
        old_s = ev["start"].get("dateTime") or ev["start"].get("date")
        old_e = ev["end"].get("dateTime") or ev["end"].get("date")
        if isinstance(s, datetime):
            dur = (datetime.fromisoformat(old_e) - datetime.fromisoformat(old_s)) if "T" in old_s else timedelta(hours=1)
            e = _parse(end) if end else s + dur
            ev["start"] = {"dateTime": s.isoformat(), "timeZone": config.TIMEZONE}
            ev["end"] = {"dateTime": e.isoformat(), "timeZone": config.TIMEZONE}
        else:
            e = _parse(end) if end else s + timedelta(days=1)
            ev["start"], ev["end"] = {"date": s.isoformat()}, {"date": e.isoformat()}
    if title:
        ev["summary"] = title
    if location:
        ev["location"] = location
    ev = svc.events().update(calendarId="primary", eventId=id, body=ev).execute()
    return f"Événement mis à jour : {_fmt_event(ev)[2:]}"


@tool(
    "Supprime un événement de l'agenda principal (identifiant donné par agenda_find).",
    {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
    confirm=True,
    main=False,
)
def agenda_delete(id: str) -> str:
    try:
        svc = google_api.service("calendar", "v3")
        ev = svc.events().get(calendarId="primary", eventId=id).execute()
        svc.events().delete(calendarId="primary", eventId=id).execute()
    except google_api.NotConnected as e:
        return str(e)
    except Exception:
        return "Événement introuvable (utilise agenda_find pour obtenir l'identifiant)."
    return f"Supprimé de l'agenda : {_fmt_event(ev)[2:]}"


# ----------------------------------------------------------------- rappels locaux

def due_reminders() -> list[dict]:
    """Rappels arrivés à échéance (retirés de la liste). Utilisé par le planificateur."""
    now = datetime.now(TZ)
    with jsonstore.lock():
        items = jsonstore.load("reminders", [])
        due = [r for r in items if datetime.fromisoformat(r["when"]) <= now]
        if due:
            jsonstore.save("reminders", [r for r in items if r not in due])
    return due


@tool(
    "Programme un rappel : Jarvis l'annoncera à voix haute au moment voulu (fonctionne sans Google).",
    {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "Ce qu'il faudra rappeler"},
            "when": {"type": "string", "description": "Date et heure ISO, heure de Paris (ex. 2026-11-24T18:30)"},
        },
        "required": ["text", "when"],
    },
)
def remind_me(text: str, when: str) -> str:
    w = _parse(when)
    if not isinstance(w, datetime):
        w = datetime.combine(w, datetime.min.time().replace(hour=9), TZ)
    if w <= datetime.now(TZ):
        return "Cette date est déjà passée : donne une date future."
    with jsonstore.lock():
        items = jsonstore.load("reminders", [])
        items.append({"id": uuid.uuid4().hex[:6], "text": text, "when": w.isoformat()})
        jsonstore.save("reminders", items)
    return f"Rappel programmé le {JOURS[w.weekday()]} {w:%d/%m à %H:%M} : {text}"


@tool("Liste les rappels programmés.")
def reminders_list() -> str:
    items = sorted(jsonstore.load("reminders", []), key=lambda r: r["when"])
    if not items:
        return "Aucun rappel programmé."
    out = []
    for r in items:
        w = datetime.fromisoformat(r["when"])
        out.append(f"- [{r['id']}] {JOURS[w.weekday()]} {w:%d/%m %H:%M} : {r['text']}")
    return "\n".join(out)


@tool(
    "Annule un rappel (identifiant donné par reminders_list).",
    {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
)
def reminder_cancel(id: str) -> str:
    with jsonstore.lock():
        items = jsonstore.load("reminders", [])
        keep = [r for r in items if r["id"] != id]
        jsonstore.save("reminders", keep)
    return "Rappel annulé." if len(keep) < len(items) else "Aucun rappel avec cet identifiant."
