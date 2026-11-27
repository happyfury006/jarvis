"""Cours de l'utilisateur : recherche et lecture de ses PDF, slides, docs et notes.

Dossiers configurés dans .env : JARVIS_COURS_DIRS=C:\\chemin\\cours;D:\\autre
"""
import math
import re
from collections import Counter
from pathlib import Path

from jarvis_core import config, jsonstore
from jarvis_core.plugins import tool

EXTS = {".pdf", ".pptx", ".docx", ".txt", ".md"}
_cache: dict[str, tuple[float, list[str]]] = {}  # chemin -> (mtime, pages)


def _roots() -> list[Path]:
    return [Path(p) for p in config.COURS_DIRS if Path(p).exists()]


def _files() -> list[Path]:
    out = []
    for root in _roots():
        out += [p for p in root.rglob("*") if p.suffix.lower() in EXTS and p.is_file()]
    return sorted(out)


def _rel(p: Path) -> str:
    for root in _roots():
        try:
            return str(p.relative_to(root))
        except ValueError:
            pass
    return p.name


def _resolve(name: str) -> Path | None:
    files = _files()
    for p in files:
        if _rel(p).lower() == name.lower():
            return p
    matches = [p for p in files if name.lower() in _rel(p).lower()]
    return matches[0] if len(matches) == 1 else None


def _pages(p: Path) -> list[str]:
    """Texte découpé en « pages » (page PDF, diapo, ou blocs de ~3000 caractères)."""
    key, mtime = str(p), p.stat().st_mtime
    if key in _cache and _cache[key][0] == mtime:
        return _cache[key][1]
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            pages = [(pg.extract_text() or "") for pg in PdfReader(str(p)).pages]
        elif ext == ".pptx":
            from pptx import Presentation
            pages = []
            for slide in Presentation(str(p)).slides:
                texts = [sh.text_frame.text for sh in slide.shapes if sh.has_text_frame]
                if slide.has_notes_slide:
                    texts.append("Notes : " + slide.notes_slide.notes_text_frame.text)
                pages.append("\n".join(texts))
        else:
            if ext == ".docx":
                from docx import Document
                text = "\n".join(par.text for par in Document(str(p)).paragraphs)
            else:
                text = p.read_text(encoding="utf-8", errors="replace")
            pages = [text[i:i + 3000] for i in range(0, max(len(text), 1), 3000)]
    except Exception as e:
        pages = [f"(lecture impossible : {e})"]
    _cache[key] = (mtime, pages)
    return pages


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zà-ÿ0-9_]{3,}", text.lower())]


NO_DIR = ("Aucun dossier de cours configuré. Ajoute JARVIS_COURS_DIRS=C:\\chemin\\vers\\tes\\cours "
          "dans le fichier .env de Jarvis, puis redémarre-le.")


@tool("Liste les fichiers de cours disponibles (PDF, slides, docs, notes).", main=False)
def cours_list() -> str:
    if not _roots():
        return NO_DIR
    files = _files()
    if not files:
        return "Aucun fichier de cours trouvé dans : " + ", ".join(config.COURS_DIRS)
    return "\n".join(f"- {_rel(p)}" for p in files[:300])


@tool(
    "Cherche un sujet dans les cours et renvoie les passages les plus pertinents (fichier + page).",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Mots-clés (ex. « normalisation 3FN dépendances »)"},
            "max_results": {"type": "integer", "description": "Défaut 5"},
        },
        "required": ["query"],
    },
    main=False,
)
def cours_search(query: str, max_results: int = 5) -> str:
    if not _roots():
        return NO_DIR
    q = set(_words(query))
    if not q:
        return "Requête trop courte."
    docs = []
    for p in _files():
        for i, page in enumerate(_pages(p)):
            if page.strip():
                docs.append((p, i, page, Counter(_words(page))))
    if not docs:
        return "Aucun texte exploitable dans les cours."
    n = len(docs)
    df = {w: sum(1 for d in docs if w in d[3]) for w in q}
    scored = []
    for p, i, page, tf in docs:
        length = sum(tf.values()) or 1
        score = sum(tf[w] / (tf[w] + 1.2 * (0.25 + 0.75 * length / 400)) * math.log(1 + n / (1 + df[w])) for w in q if tf[w])
        if score > 0:
            scored.append((score, p, i, page))
    scored.sort(key=lambda x: -x[0])
    out = []
    for score, p, i, page in scored[:max(1, min(10, max_results))]:
        excerpt = re.sub(r"\s+", " ", page)[:700]
        out.append(f"### {_rel(p)} — page/diapo {i + 1}\n{excerpt}")
    return "\n\n".join(out) or "Rien trouvé sur ce sujet dans les cours."


@tool(
    "Lit un fichier de cours (ou certaines pages/diapos).",
    {
        "type": "object",
        "properties": {
            "file": {"type": "string", "description": "Nom ou chemin relatif (cf. cours_list)"},
            "start_page": {"type": "integer", "description": "Défaut 1"},
            "end_page": {"type": "integer", "description": "Défaut : start_page + 9"},
        },
        "required": ["file"],
    },
    main=False,
)
def cours_read(file: str, start_page: int = 1, end_page: int = 0) -> str:
    if not _roots():
        return NO_DIR
    p = _resolve(file)
    if not p:
        return f"Fichier introuvable ou ambigu : {file}"
    pages = _pages(p)
    start = max(1, start_page)
    end = min(len(pages), end_page or start + 9)
    body = "\n\n".join(f"--- page/diapo {i} ---\n{pages[i - 1]}" for i in range(start, end + 1))
    if len(body) > 15000:
        body = body[:15000] + "\n[… tronqué, lis moins de pages à la fois]"
    return f"{_rel(p)} ({len(pages)} pages/diapos)\n\n{body}"
