"""Projets de dev : exploration en lecture, git, et commandes (avec confirmation).

Dossiers configurés dans .env : JARVIS_PROJECT_DIRS=C:\\chemin\\projets;D:\\autre
Chaque sous-dossier direct est considéré comme un projet.
"""
import fnmatch
import re
import shutil
import subprocess
from pathlib import Path

from jarvis_core import config
from jarvis_core.plugins import tool

IGNORE = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".idea", ".vs",
          "target", "bin", "obj", ".next", ".gradle"}
NO_DIR = ("Aucun dossier de projets configuré. Ajoute JARVIS_PROJECT_DIRS=C:\\chemin\\vers\\tes\\projets "
          "dans le fichier .env de Jarvis, puis redémarre-le.")


def _projects() -> dict[str, Path]:
    out = {}
    for root in config.PROJECT_DIRS:
        r = Path(root)
        if r.exists():
            for p in r.iterdir():
                if p.is_dir() and not p.name.startswith("."):
                    out[p.name] = p
    return out


def _project(name: str) -> Path:
    projects = _projects()
    if name in projects:
        return projects[name]
    matches = [p for n, p in projects.items() if name.lower() in n.lower()]
    if len(matches) == 1:
        return matches[0]
    raise ValueError(f"Projet introuvable ou ambigu : {name}. Projets : {', '.join(projects) or 'aucun'}")


def _safe(root: Path, rel: str) -> Path:
    target = (root / rel).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError("Chemin hors du projet refusé.")
    return target


@tool("Liste les projets de dev de l'utilisateur.", main=False)
def dev_projects() -> str:
    if not config.PROJECT_DIRS:
        return NO_DIR
    projects = _projects()
    if not projects:
        return "Aucun projet trouvé dans : " + ", ".join(config.PROJECT_DIRS)
    lines = []
    for name, p in sorted(projects.items()):
        markers = [m for m in ("package.json", "pyproject.toml", "requirements.txt", "pom.xml", "build.gradle",
                               "Cargo.toml", "go.mod", "CMakeLists.txt", "composer.json", ".git") if (p / m).exists()]
        lines.append(f"- {name}" + (f" ({', '.join(markers)})" if markers else ""))
    return "\n".join(lines)


@tool(
    "Affiche l'arborescence d'un projet (ou d'un sous-dossier).",
    {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "path": {"type": "string", "description": "Sous-dossier relatif (défaut : racine)"},
            "depth": {"type": "integer", "description": "Profondeur (défaut 3)"},
        },
        "required": ["project"],
    },
    main=False,
)
def dev_tree(project: str, path: str = "", depth: int = 3) -> str:
    root = _project(project)
    base = _safe(root, path)
    lines, count = [], 0

    def walk(d: Path, level: int):
        nonlocal count
        if level > depth or count > 400:
            return
        for p in sorted(d.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
            if p.name in IGNORE or p.name.startswith(".") and p.name not in (".env.example", ".gitignore"):
                continue
            count += 1
            lines.append("  " * level + p.name + ("/" if p.is_dir() else ""))
            if p.is_dir():
                walk(p, level + 1)

    walk(base, 0)
    return "\n".join(lines) + ("\n[… arborescence tronquée]" if count > 400 else "")


@tool(
    "Lit un fichier d'un projet (avec numéros de ligne).",
    {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "path": {"type": "string", "description": "Chemin relatif au projet"},
            "start": {"type": "integer"},
            "end": {"type": "integer"},
        },
        "required": ["project", "path"],
    },
    main=False,
)
def dev_read(project: str, path: str, start: int = 1, end: int = 0) -> str:
    f = _safe(_project(project), path)
    if not f.is_file():
        return f"Fichier introuvable : {path}"
    if f.stat().st_size > 2_000_000:
        return "Fichier trop gros pour être lu."
    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, start)
    end = min(len(lines), end or start + 299)
    body = "\n".join(f"{i:5} | {lines[i - 1]}" for i in range(start, end + 1))
    return f"{path} (lignes {start}-{end} sur {len(lines)})\n{body}"


@tool(
    "Cherche un motif (regex) dans les fichiers d'un projet.",
    {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "pattern": {"type": "string"},
            "glob": {"type": "string", "description": "Filtre de fichiers, ex. « *.py »"},
        },
        "required": ["project", "pattern"],
    },
    main=False,
)
def dev_search(project: str, pattern: str, glob: str = "") -> str:
    root = _project(project)
    try:
        rx = re.compile(pattern, re.I)
    except re.error as e:
        return f"Regex invalide : {e}"
    hits = []
    for f in root.rglob("*"):
        if any(part in IGNORE for part in f.relative_to(root).parts) or not f.is_file():
            continue
        if glob and not fnmatch.fnmatch(f.name, glob):
            continue
        if f.stat().st_size > 1_000_000:
            continue
        try:
            for i, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{f.relative_to(root)}:{i}: {line.strip()[:200]}")
                    if len(hits) >= 80:
                        return "\n".join(hits) + "\n[… résultats tronqués]"
        except OSError:
            continue
    return "\n".join(hits) or "Aucun résultat."


@tool(
    "État git d'un projet : branche, fichiers modifiés, derniers commits.",
    {"type": "object", "properties": {"project": {"type": "string"}}, "required": ["project"]},
    main=False,
)
def dev_git(project: str) -> str:
    root = _project(project)
    git = shutil.which("git")
    if not git:
        return "Git n'est pas installé sur ce PC (https://git-scm.com/download/win)."
    if not (root / ".git").exists():
        return "Ce projet n'est pas un dépôt git."
    def run(*args):
        r = subprocess.run([git, *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        return (r.stdout or r.stderr).strip()
    return (f"Branche : {run('branch', '--show-current')}\n\nStatut :\n{run('status', '--short') or '(propre)'}\n\n"
            f"Derniers commits :\n{run('log', '--oneline', '-10')}\n\nModifs non commitées :\n{run('diff', '--stat') or '(aucune)'}")


@tool(
    "Exécute une commande dans le dossier d'un projet (tests, build, script…). "
    "L'utilisateur doit valider chaque commande. Délai max 120 s.",
    {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "command": {"type": "string", "description": "Commande PowerShell, ex. « python main.py » ou « npm test »"},
        },
        "required": ["project", "command"],
    },
    main=False, confirm=True,
)
def dev_run(project: str, command: str) -> str:
    root = _project(project)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", command], cwd=root, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120)
    except subprocess.TimeoutExpired:
        return "Commande arrêtée : plus de 120 secondes."
    out = (r.stdout + ("\n[stderr]\n" + r.stderr if r.stderr.strip() else "")).strip()
    if len(out) > 8000:
        out = "[… début tronqué]\n" + out[-8000:]
    return f"Code de sortie : {r.returncode}\n{out or '(aucune sortie)'}"
