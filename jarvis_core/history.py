"""Archives des conversations : data/conversations/<id>.json (restent sur la machine)."""
from __future__ import annotations

import json
import re
import time
import uuid

from .config import DATA_DIR

CONV_DIR = DATA_DIR / "conversations"
_ID = re.compile(r"^[\w-]{1,64}$")


def new_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def _path(cid: str):
    if not _ID.match(cid or ""):
        raise ValueError("identifiant de conversation invalide")
    return CONV_DIR / f"{cid}.json"


def save(state: dict) -> None:
    CONV_DIR.mkdir(parents=True, exist_ok=True)
    path = _path(state["id"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load(cid: str) -> dict | None:
    try:
        return json.loads(_path(cid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def delete(cid: str) -> bool:
    try:
        _path(cid).unlink()
        return True
    except (OSError, ValueError):
        return False


def list_all() -> list[dict]:
    if not CONV_DIR.exists():
        return []
    items = []
    for p in CONV_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        tr = d.get("transcript", [])
        items.append(
            {
                "id": d["id"],
                "title": d.get("title") or "Sans titre",
                "updated": d.get("updated", 0),
                "count": len(tr),
                "private": any(m.get("brain") == "local" for m in tr),
            }
        )
    return sorted(items, key=lambda x: x["updated"], reverse=True)
