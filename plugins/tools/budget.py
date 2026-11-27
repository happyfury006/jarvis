"""Budget étudiant : outils PRIVÉS (modèle local uniquement). Données : data/budget.json."""
import uuid
from collections import defaultdict
from datetime import date

from jarvis_core import jsonstore
from jarvis_core.plugins import tool

CATS = ["loyer", "courses", "restauration", "transport", "abonnements", "loisirs", "jeux", "santé",
        "études", "vêtements", "sorties", "cadeaux", "imprévus", "épargne",
        "bourse", "apl", "salaire", "aide familiale", "autre revenu", "autre"]
REVENUS = {"bourse", "apl", "salaire", "aide familiale", "autre revenu"}


@tool(
    "Enregistre une dépense ou un revenu dans le budget (montant positif ; le type est déduit de la catégorie).",
    {
        "type": "object",
        "properties": {
            "amount": {"type": "number", "description": "Montant en euros (positif)"},
            "category": {"type": "string", "enum": CATS},
            "label": {"type": "string", "description": "ex. « Carrefour », « Ouigo Lyon-Nice »"},
            "day": {"type": "string", "description": "AAAA-MM-JJ (défaut : aujourd'hui)"},
        },
        "required": ["amount", "category"],
    },
    private=True, main=False,
)
def budget_add(amount: float, category: str, label: str = "", day: str = "") -> str:
    if category not in CATS:
        category = "autre"
    entry = {"id": uuid.uuid4().hex[:5], "amount": abs(float(amount)), "category": category, "label": label,
             "day": day or date.today().isoformat(), "kind": "revenu" if category in REVENUS else "dépense"}
    with jsonstore.lock():
        items = jsonstore.load("budget", [])
        items.append(entry)
        jsonstore.save("budget", items)
    return f"{entry['kind'].capitalize()} enregistrée : {entry['amount']:.2f} € ({category}{' – ' + label if label else ''}) le {entry['day']}."


@tool(
    "Liste les mouvements du budget pour un mois (AAAA-MM, défaut : mois en cours).",
    {"type": "object", "properties": {"month": {"type": "string"}}},
    private=True, main=False,
)
def budget_list(month: str = "") -> str:
    month = month or date.today().isoformat()[:7]
    items = [i for i in jsonstore.load("budget", []) if i["day"].startswith(month)]
    if not items:
        return f"Aucun mouvement en {month}."
    return "\n".join(f"- [{i['id']}] {i['day']} {'+' if i['kind'] == 'revenu' else '-'}{i['amount']:.2f} € {i['category']}"
                     f"{' – ' + i['label'] if i['label'] else ''}" for i in sorted(items, key=lambda x: x["day"]))


@tool(
    "Résumé du budget d'un mois : revenus, dépenses par catégorie, reste à vivre (AAAA-MM, défaut : mois en cours).",
    {"type": "object", "properties": {"month": {"type": "string"}}},
    private=True, main=False,
)
def budget_summary(month: str = "") -> str:
    month = month or date.today().isoformat()[:7]
    items = [i for i in jsonstore.load("budget", []) if i["day"].startswith(month)]
    if not items:
        return f"Aucun mouvement en {month}."
    rev = sum(i["amount"] for i in items if i["kind"] == "revenu")
    dep_by = defaultdict(float)
    for i in items:
        if i["kind"] == "dépense":
            dep_by[i["category"]] += i["amount"]
    dep = sum(dep_by.values())
    lines = [f"Budget {month} : revenus {rev:.2f} €, dépenses {dep:.2f} €, reste {rev - dep:+.2f} €."]
    lines += [f"- {c} : {v:.2f} € ({v / dep * 100:.0f} %)" for c, v in sorted(dep_by.items(), key=lambda x: -x[1])] if dep else []
    return "\n".join(lines)


@tool(
    "Supprime un mouvement du budget (identifiant donné par budget_list).",
    {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
    private=True, main=False,
)
def budget_delete(id: str) -> str:
    with jsonstore.lock():
        items = jsonstore.load("budget", [])
        keep = [i for i in items if i["id"] != id]
        jsonstore.save("budget", keep)
    return "Mouvement supprimé." if len(keep) < len(items) else "Identifiant introuvable."
