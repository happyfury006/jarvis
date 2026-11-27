"""Outils Gmail et Google Calendar exposés à l'agent.

Règle de sécurité : tout ce qui modifie quelque chose (événement, brouillon)
demande une confirmation dans le terminal. Aucun envoi de mail direct :
l'agent prépare des brouillons, c'est toi qui cliques sur « Envoyer ».
"""
import base64
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo

TZ = "Europe/Paris"


def _confirm(action: str) -> bool:
    print(f"\n⚠️  L'agent veut : {action}")
    return input("   Confirmer ? (o/n) ").strip().lower() in ("o", "oui", "y", "yes")


# ---------------------------------------------------------------- Gmail

def _header(headers, name):
    return next((h["value"] for h in headers if h["name"].lower() == name.lower()), "")


def list_emails(gmail, query: str = "is:unread", max_results: int = 10):
    """Liste les mails correspondant à une recherche Gmail (syntaxe de la barre de recherche)."""
    res = gmail.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
    out = []
    for m in res.get("messages", []):
        msg = gmail.users().messages().get(
            userId="me", id=m["id"], format="metadata",
            metadataHeaders=["From", "Subject", "Date"],
        ).execute()
        h = msg["payload"]["headers"]
        out.append({
            "id": msg["id"],
            "thread_id": msg["threadId"],
            "from": _header(h, "From"),
            "subject": _header(h, "Subject"),
            "date": _header(h, "Date"),
            "snippet": msg.get("snippet", ""),
        })
    return out


def _extract_text(payload) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")
    for part in payload.get("parts", []) or []:
        text = _extract_text(part)
        if text:
            return text
    return ""


def read_email(gmail, message_id: str):
    """Lit le contenu texte complet d'un mail."""
    msg = gmail.users().messages().get(userId="me", id=message_id, format="full").execute()
    h = msg["payload"]["headers"]
    body = _extract_text(msg["payload"]) or msg.get("snippet", "")
    return {
        "from": _header(h, "From"),
        "to": _header(h, "To"),
        "subject": _header(h, "Subject"),
        "date": _header(h, "Date"),
        "message_id_header": _header(h, "Message-ID"),
        "thread_id": msg["threadId"],
        "body": body[:8000],  # on tronque pour ne pas exploser le contexte
    }


def create_draft(gmail, to: str, subject: str, body: str,
                 thread_id: str | None = None, in_reply_to: str | None = None):
    """Crée un brouillon (jamais envoyé automatiquement)."""
    if not _confirm(f"créer un brouillon pour {to} — « {subject} »"):
        return {"status": "refusé par l'utilisateur"}
    mime = MIMEText(body, "plain", "utf-8")
    mime["to"] = to
    mime["subject"] = subject
    if in_reply_to:
        mime["In-Reply-To"] = in_reply_to
        mime["References"] = in_reply_to
    raw = base64.urlsafe_b64encode(mime.as_bytes()).decode()
    message = {"raw": raw}
    if thread_id:
        message["threadId"] = thread_id
    draft = gmail.users().drafts().create(userId="me", body={"message": message}).execute()
    return {"status": "brouillon créé", "draft_id": draft["id"]}


# ---------------------------------------------------------------- Calendar

def list_events(calendar, days_ahead: int = 7, start_date: str | None = None):
    """Liste les événements à partir d'une date (YYYY-MM-DD, défaut : aujourd'hui)."""
    tz = ZoneInfo(TZ)
    if start_date:
        start = datetime.fromisoformat(start_date).replace(tzinfo=tz)
    else:
        start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=days_ahead)
    res = calendar.events().list(
        calendarId="primary",
        timeMin=start.isoformat(), timeMax=end.isoformat(),
        singleEvents=True, orderBy="startTime", maxResults=50,
    ).execute()
    return [{
        "id": e["id"],
        "title": e.get("summary", "(sans titre)"),
        "start": e["start"].get("dateTime", e["start"].get("date")),
        "end": e["end"].get("dateTime", e["end"].get("date")),
        "location": e.get("location", ""),
    } for e in res.get("items", [])]


def create_event(calendar, title: str, start: str, end: str,
                 description: str = "", location: str = ""):
    """Crée un événement. start/end au format ISO : 2026-11-20T14:00:00."""
    if not _confirm(f"créer l'événement « {title} » du {start} au {end}"):
        return {"status": "refusé par l'utilisateur"}
    event = calendar.events().insert(calendarId="primary", body={
        "summary": title,
        "description": description,
        "location": location,
        "start": {"dateTime": start, "timeZone": TZ},
        "end": {"dateTime": end, "timeZone": TZ},
    }).execute()
    return {"status": "créé", "id": event["id"], "link": event.get("htmlLink")}


# ---------------------------------------------------------------- Schémas pour le LLM

TOOLS = [
    {
        "name": "list_emails",
        "description": "Liste des mails Gmail. 'query' utilise la syntaxe de recherche Gmail "
                       "(ex: 'is:unread', 'from:recruteur@x.com', 'newer_than:2d subject:stage').",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": "is:unread"},
                "max_results": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "read_email",
        "description": "Lit le contenu complet d'un mail à partir de son id (obtenu via list_emails).",
        "input_schema": {
            "type": "object",
            "properties": {"message_id": {"type": "string"}},
            "required": ["message_id"],
        },
    },
    {
        "name": "create_draft",
        "description": "Crée un BROUILLON Gmail (jamais envoyé). Pour répondre à un mail, "
                       "passe thread_id et in_reply_to (= message_id_header de read_email).",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "thread_id": {"type": "string"},
                "in_reply_to": {"type": "string"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "list_events",
        "description": "Liste les événements de l'agenda principal sur N jours.",
        "input_schema": {
            "type": "object",
            "properties": {
                "days_ahead": {"type": "integer", "default": 7},
                "start_date": {"type": "string", "description": "YYYY-MM-DD, défaut aujourd'hui"},
            },
        },
    },
    {
        "name": "create_event",
        "description": "Crée un événement dans l'agenda (fuseau Europe/Paris). "
                       "Vérifie d'abord les conflits avec list_events.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "start": {"type": "string", "description": "ISO, ex 2026-11-20T14:00:00"},
                "end": {"type": "string", "description": "ISO, ex 2026-11-20T16:00:00"},
                "description": {"type": "string"},
                "location": {"type": "string"},
            },
            "required": ["title", "start", "end"],
        },
    },
]


def dispatch(name: str, args: dict, gmail, calendar):
    """Route un appel d'outil du LLM vers la bonne fonction Python."""
    if name == "list_emails":
        return list_emails(gmail, **args)
    if name == "read_email":
        return read_email(gmail, **args)
    if name == "create_draft":
        return create_draft(gmail, **args)
    if name == "list_events":
        return list_events(calendar, **args)
    if name == "create_event":
        return create_event(calendar, **args)
    return {"error": f"outil inconnu : {name}"}
