"""Crédit Claude restant (estimé à partir du solde indiqué par l'utilisateur)."""
from jarvis_core import usage
from jarvis_core.plugins import tool


@tool(
    "Enregistre le solde de crédit Claude affiché dans la console Anthropic (Settings > Billing), "
    "par exemple après une recharge. Jarvis en déduira ensuite sa consommation.",
    {"type": "object", "properties": {"amount": {"type": "number", "description": "Solde en dollars"}}, "required": ["amount"]},
)
def set_credit_balance(amount: float) -> str:
    c = usage.credit_set(amount)
    return f"Solde enregistré : {c['amount']:.2f} $. Je décompterai ma consommation à partir de maintenant."


@tool("Donne le crédit Claude restant estimé et la consommation du jour et du mois.")
def get_credit_balance() -> str:
    s = usage.summary()
    c = s["credit"]
    line = (f"Crédit restant estimé : {c['remaining']:.2f} $ (solde de {c['amount']:.2f} $ indiqué le {c['set_at'][:10]}, "
            f"{c['spent_since']:.2f} $ consommés depuis)." if c["known"] else
            "Je ne connais pas ton solde : donne-le-moi une fois (visible sur console.anthropic.com, Settings > Billing).")
    return f"{line} Aujourd'hui : {s['today']['cost']:.3f} $. Ce mois-ci : {s['month']['cost']:.2f} $."
