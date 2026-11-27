"""Documents produits par Jarvis (fiches, rapports, lettres, comptes-rendus) enregistrés en Markdown
dans Documents\\Jarvis (modifiable avec JARVIS_DOCS_DIR). Jamais d'écrasement d'un fichier existant."""
import base64
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from jarvis_core.plugins import tool

DOCS = Path(os.getenv("JARVIS_DOCS_DIR") or Path.home() / "Documents" / "Jarvis")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _slug(s: str) -> str:
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE).strip()
    return re.sub(r"[\s]+", "-", s)[:70] or "document"


@tool(
    "Enregistre un document rédigé (fiche de révision, rapport, lettre, compte-rendu, programme…) en fichier "
    "Markdown dans Documents\\Jarvis\\<dossier>, pour que Julen le garde, l'imprime ou le retouche.",
    {
        "type": "object",
        "properties": {
            "titre": {"type": "string"},
            "contenu": {"type": "string", "description": "Texte complet en Markdown"},
            "dossier": {"type": "string", "description": "Sous-dossier : « revisions », « stages », « rapports », « admin »…"},
            "ouvrir": {"type": "boolean", "description": "Ouvrir le fichier sur le PC après l'enregistrement"},
        },
        "required": ["titre", "contenu"],
    },
    main=False,
)
def doc_save(titre: str, contenu: str, dossier: str = "", ouvrir: bool = False) -> str:
    folder = DOCS / _slug(dossier) if dossier else DOCS
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{datetime.now():%Y-%m-%d} {_slug(titre)}"
    path = folder / f"{base}.md"
    i = 2
    while path.exists():
        path = folder / f"{base} ({i}).md"
        i += 1
    body = contenu if contenu.lstrip().startswith("#") else f"# {titre}\n\n{contenu}"
    path.write_text(body, encoding="utf-8")
    if ouvrir:
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception:
            pass
    return f"Enregistré : {path}"


@tool(
    "Liste les documents enregistrés par Jarvis (les plus récents d'abord), ou lit l'un d'eux.",
    {
        "type": "object",
        "properties": {
            "lire": {"type": "string", "description": "Nom (ou morceau du nom) du document à lire ; vide = lister"},
        },
    },
    main=False,
)
def doc_list(lire: str = "") -> str:
    if not DOCS.exists():
        return "Aucun document enregistré pour l'instant."
    files = sorted(DOCS.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    if lire:
        q = lire.lower()
        f = next((p for p in files if q in p.name.lower()), None)
        if not f:
            return "Document introuvable."
        text = f.read_text(encoding="utf-8", errors="replace")
        return f"{f.relative_to(DOCS)} :\n\n{text[:12000]}" + ("\n\n[… tronqué]" if len(text) > 12000 else "")
    if not files:
        return "Aucun document enregistré pour l'instant."
    return "\n".join(f"- {p.relative_to(DOCS)}" for p in files[:30])


@tool(
    "Lit le texte actuellement copié dans le presse-papiers du PC (pour le résumer, le traduire, le corriger…).",
    main=True,
)
def clipboard_read() -> str:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=8, creationflags=NO_WINDOW).stdout
    except Exception as e:
        return f"Presse-papiers illisible ({e})."
    out = (out or "").strip()
    if not out:
        return "Le presse-papiers est vide (ou contient une image)."
    return out[:15000] + ("\n[… tronqué]" if len(out) > 15000 else "")


@tool(
    "Copie un texte dans le presse-papiers du PC (Julen n'a plus qu'à le coller).",
    {"type": "object", "properties": {"texte": {"type": "string"}}, "required": ["texte"]},
    main=True,
)
def clipboard_write(texte: str) -> str:
    texte = texte[:20000]
    b64 = base64.b64encode(texte.encode("utf-8")).decode()
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Set-Clipboard -Value ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}')))"],
                       timeout=8, creationflags=NO_WINDOW, check=True, capture_output=True)
    except Exception as e:
        return f"Copie impossible ({e})."
    return f"Copié dans le presse-papiers ({len(texte)} caractères)."
