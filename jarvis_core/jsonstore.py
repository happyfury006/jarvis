"""Petits fichiers JSON dans data/ (écriture atomique, accès protégé par un verrou)."""
from __future__ import annotations

import json
import threading

from .config import DATA_DIR

_lock = threading.RLock()


def load(name: str, default):
    path = DATA_DIR / f"{name}.json"
    with _lock:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default


def save(name: str, data) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"{name}.json"
    with _lock:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def lock():
    return _lock
