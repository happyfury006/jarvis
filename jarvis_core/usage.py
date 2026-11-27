"""Suivi de la consommation Claude (tokens + coût estimé), stocké dans data/usage.json."""
from __future__ import annotations

from datetime import date

from . import jsonstore

# $ par million de tokens : (entrée, sortie, lecture cache, écriture cache 5 min)
PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25),
    "claude-opus-4-8": (5.0, 25.0, 0.50, 6.25),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
WEB_SEARCH = 0.01  # $ par recherche web


def _price(model: str):
    for k, v in PRICES.items():
        if model.startswith(k):
            return v
    return PRICES["claude-opus-5-5"]


def record(model: str, usage) -> dict:
    """Enregistre l'usage d'une réponse et renvoie le détail (pour l'interface)."""
    g = lambda name: int(getattr(usage, name, 0) or 0)  # noqa: E731
    inp, out = g("input_tokens"), g("output_tokens")
    cr, cw = g("cache_read_input_tokens"), g("cache_creation_input_tokens")
    stu = getattr(usage, "server_tool_use", None)
    searches = int(getattr(stu, "web_search_requests", 0) or 0) if stu else 0
    p = _price(model)
    cost = (inp * p[0] + out * p[1] + cr * p[2] + cw * p[3]) / 1e6 + searches * WEB_SEARCH
    delta = {"input": inp, "output": out, "cache_read": cr, "cache_write": cw,
             "searches": searches, "cost": cost, "requests": 1}
    today = date.today().isoformat()
    with jsonstore.lock():
        data = jsonstore.load("usage", {})
        day = data.setdefault(today, {k: 0 for k in delta})
        for k, v in delta.items():
            day[k] = day.get(k, 0) + v
        jsonstore.save("usage", data)
    return {**delta, "model": model}


def total_cost() -> float:
    return sum(v.get("cost", 0) for v in jsonstore.load("usage", {}).values())


def credit_set(amount: float) -> dict:
    """Mémorise le solde affiché dans la console Anthropic (l'API ne le fournit pas)."""
    from datetime import datetime

    jsonstore.save("credit", {"amount": float(amount), "set_at": datetime.now().isoformat(timespec="minutes"),
                              "cost_at_set": total_cost()})
    return credit_get()


def credit_get() -> dict:
    c = jsonstore.load("credit", {})
    if not c:
        return {"known": False}
    spent = max(0.0, total_cost() - c.get("cost_at_set", 0))
    return {"known": True, "amount": c["amount"], "set_at": c["set_at"], "spent_since": round(spent, 4),
            "remaining": round(c["amount"] - spent, 4)}


def summary() -> dict:
    data = jsonstore.load("usage", {})
    today = date.today().isoformat()
    month = today[:7]
    zero = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "searches": 0, "cost": 0.0, "requests": 0}
    m = dict(zero)
    for d, v in data.items():
        if d.startswith(month):
            for k in m:
                m[k] += v.get(k, 0)
    days = sorted(data.items())[-14:]
    return {"today": {**zero, **data.get(today, {})}, "month": m, "credit": credit_get(),
            "history": [{"date": d, "cost": round(v.get("cost", 0), 4),
                         "tokens": v.get("input", 0) + v.get("output", 0)} for d, v in days]}
