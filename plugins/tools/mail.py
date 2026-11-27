"""Gmail : lecture et brouillons. Outils PRIVÉS (modèle local uniquement, jamais envoyés à Claude).

Jarvis ne peut PAS envoyer de mail : il crée des brouillons que tu relis et envoies toi-même.
"""
import base64
import html
import re
from email.mime.text import MIMEText
from email.utils import parseaddr

from jarvis_core import google_api
from jarvis_core.plugins import tool


def _gmail():
    return google_api.service("gmail", "v1")


def _headers(msg: dict) -> dict:
    return {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}


def _body(payload: dict) -> str:
    """Texte brut du mail (préférence text/plain, sinon HTML nettoyé)."""
    plain, rich = [], []

    def walk(p):
        mime = p.get("mimeType", "")
        data = p.get("body", {}).get("data")
        if data:
            txt = base64.urlsafe_b64decode(data + "===").decode("utf-8", errors="replace")
            (plain if mime == "text/plain" else rich if mime == "text/html" else plain).append(txt)
        for part in p.get("parts", []) or []:
            walk(part)

    walk(payload)
    if plain:
        text = "\n".join(plain)
    else:
        text = re.sub(r"<(script|style).*?</\1>", "", "\n".join(rich), flags=re.S | re.I)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


@tool(
    "Cherche des mails dans Gmail (syntaxe de recherche Gmail : from:, subject:, newer_than:7d, is:unread…). "
    "Renvoie id, expéditeur, objet, date et un extrait.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "ex. « newer_than:14d (stage OR candidature OR entretien OR internship) »"},
            "max_results": {"type": "integer", "description": "Défaut 10, max 30"},
        },
    },
    private=True, main=False,
)
def mail_search(query: str = "newer_than:7d", max_results: int = 10) -> str:
    try:
        g = _gmail()
    except google_api.NotConnected as e:
        return str(e)
    res = g.users().messages().list(userId="me", q=query, maxResults=min(30, max(1, max_results))).execute()
    ids = [m["id"] for m in res.get("messages", [])]
    if not ids:
        return "Aucun mail trouvé."
    out = []
    for mid in ids:
        m = g.users().messages().get(userId="me", id=mid, format="metadata",
                                     metadataHeaders=["From", "Subject", "Date"]).execute()
        h = _headers(m)
        unread = " (non lu)" if "UNREAD" in m.get("labelIds", []) else ""
        out.append(f"[{mid}] {h.get('date', '')[:22]} — {h.get('from', '')}{unread}\n    Objet : {h.get('subject', '')}\n    {html.unescape(m.get('snippet', ''))[:160]}")
    return "\n".join(out)


@tool(
    "Lit le contenu complet d'un mail (id donné par mail_search).",
    {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
    private=True, main=False,
)
def mail_read(id: str) -> str:
    try:
        m = _gmail().users().messages().get(userId="me", id=id, format="full").execute()
    except google_api.NotConnected as e:
        return str(e)
    h = _headers(m)
    body = _body(m.get("payload", {}))
    if len(body) > 6000:
        body = body[:6000] + "\n[… tronqué]"
    return (f"De : {h.get('from', '')}\nÀ : {h.get('to', '')}\nDate : {h.get('date', '')}\n"
            f"Objet : {h.get('subject', '')}\n\n{body}")


@tool(
    "Crée un BROUILLON de mail dans Gmail (rien n'est envoyé : l'utilisateur relit et envoie lui-même). "
    "Pour répondre à un mail, donne reply_to_id pour rester dans la même conversation.",
    {
        "type": "object",
        "properties": {
            "to": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
            "reply_to_id": {"type": "string", "description": "id du mail auquel on répond (optionnel)"},
        },
        "required": ["to", "subject", "body"],
    },
    private=True, main=False, confirm=True,
)
def mail_draft(to: str, subject: str, body: str, reply_to_id: str = "") -> str:
    try:
        g = _gmail()
    except google_api.NotConnected as e:
        return str(e)
    msg = MIMEText(body, "plain", "utf-8")
    msg["To"] = to
    msg["Subject"] = subject
    draft = {"message": {}}
    if reply_to_id:
        orig = g.users().messages().get(userId="me", id=reply_to_id, format="metadata",
                                        metadataHeaders=["Message-ID", "References"]).execute()
        h = _headers(orig)
        if h.get("message-id"):
            msg["In-Reply-To"] = h["message-id"]
            msg["References"] = (h.get("references", "") + " " + h["message-id"]).strip()
        draft["message"]["threadId"] = orig["threadId"]
    draft["message"]["raw"] = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    g.users().drafts().create(userId="me", body=draft).execute()
    return f"Brouillon créé pour {parseaddr(to)[1] or to} : « {subject} ». Il t'attend dans Gmail > Brouillons."
