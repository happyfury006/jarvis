"""Calcul exact (les modèles de langage se trompent en calcul mental) : expression sûre, sans exécution de code."""
import ast
import math
import operator as op

from jarvis_core.plugins import tool

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.FloorDiv: op.floordiv,
        ast.Mod: op.mod, ast.Pow: op.pow, ast.USub: op.neg, ast.UAdd: op.pos}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "log", "log2", "log10", "exp", "sin", "cos", "tan", "asin", "acos", "atan",
                                        "floor", "ceil", "factorial", "comb", "perm", "gcd", "radians", "degrees")}
_FUNCS.update(abs=abs, round=round, min=min, max=max, sum=lambda *a: sum(a), ln=math.log)
_CONST = {"pi": math.pi, "e": math.e}


def _eval(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.Name) and n.id in _CONST:
        return _CONST[n.id]
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        a, b = _eval(n.left), _eval(n.right)
        if isinstance(n.op, ast.Pow) and abs(b) > 10000:
            raise ValueError("exposant trop grand")
        return _OPS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_eval(n.operand))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords:
        args = [_eval(a) for a in n.args]
        if n.func.id in ("factorial", "comb", "perm") and any(abs(a) > 5000 for a in args):
            raise ValueError("nombre trop grand")
        return _FUNCS[n.func.id](*args)
    raise ValueError("élément non autorisé")


@tool(
    "Calcule exactement une expression mathématique (budget, moyenne de notes, pourcentages, conversions, "
    "complexité…). Syntaxe Python : + - * / // % **, sqrt, log, log2, ln, exp, sin, cos, factorial, comb, pi, e.",
    {"type": "object", "properties": {"expression": {"type": "string", "description": "ex. (14*2 + 11.5*3) / 5"}},
     "required": ["expression"]},
)
def calculate(expression: str) -> str:
    expr = expression.replace("^", "**").replace(",", ".").replace("×", "*").replace("÷", "/")
    try:
        r = _eval(ast.parse(expr, mode="eval").body)
    except ZeroDivisionError:
        return "Division par zéro."
    except Exception as e:
        return f"Expression invalide ({e})."
    if isinstance(r, float):
        r = round(r, 10)
        if r.is_integer() and abs(r) < 1e15:
            r = int(r)
    return f"{expression} = {r}"
