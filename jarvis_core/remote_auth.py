"""Accès à distance (Mac via Tailscale) protégé par un code.

- Sur le PC (accès direct à 127.0.0.1) : aucun code demandé.
- Via Tailscale (« tailscale serve » ajoute l'en-tête Tailscale-User-Login) : il faut le code
  d'accès (JARVIS_ACCESS_CODE dans .env). Une fois saisi, un cookie signé est valable 30 jours.
- 5 essais ratés -> blocage 10 minutes.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time

from .config import DATA_DIR, ROOT

COOKIE = "jarvis_session"
MAX_AGE = 30 * 24 * 3600
_fails: dict[str, list[float]] = {}


def _secret() -> bytes:
    path = DATA_DIR / "session_secret"
    if not path.exists():
        DATA_DIR.mkdir(exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode()


def access_code() -> str:
    """Code d'accès ; créé dans .env au premier besoin s'il n'existe pas."""
    code = os.environ.get("JARVIS_ACCESS_CODE", "").strip()
    if code:
        return code
    code = "-".join(secrets.choice(["holo", "nova", "orbit", "pixel", "astra", "vega", "comet", "zenith",
                                    "lumen", "quasar", "nebula", "photon"]) for _ in range(2)) + f"-{secrets.randbelow(9000) + 1000}"
    env = ROOT / ".env"
    with env.open("a", encoding="utf-8") as f:
        f.write(f"\n# Code d'accès à Jarvis depuis un autre appareil (Mac via Tailscale)\nJARVIS_ACCESS_CODE={code}\n")
    os.environ["JARVIS_ACCESS_CODE"] = code
    return code


def is_remote(headers, client_host: str | None) -> bool:
    if headers.get("tailscale-user-login"):
        return True
    return client_host not in ("127.0.0.1", "::1", "localhost", None)


def remote_user(headers) -> str:
    return headers.get("tailscale-user-name") or headers.get("tailscale-user-login") or "appareil distant"


def make_token() -> str:
    ts = str(int(time.time()))
    sig = hmac.new(_secret(), ts.encode(), hashlib.sha256).hexdigest()
    return f"{ts}.{sig}"


def valid_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    ts, sig = token.split(".", 1)
    good = hmac.new(_secret(), ts.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good) and ts.isdigit() and time.time() - int(ts) < MAX_AGE


def check_code(code: str, who: str) -> tuple[bool, str]:
    now = time.time()
    recent = [t for t in _fails.get(who, []) if now - t < 600]
    if len(recent) >= 5:
        return False, "Trop d'essais : réessaie dans 10 minutes."
    if hmac.compare_digest(code.strip().lower(), access_code().lower()):
        _fails.pop(who, None)
        return True, ""
    recent.append(now)
    _fails[who] = recent
    return False, f"Code incorrect ({5 - len(recent)} essai(s) restant(s))."


LOGIN_PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>J.A.R.V.I.S. · accès</title>
<style>
:root{color-scheme:dark}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:radial-gradient(ellipse at 50% 40%,#08203a,#02050b 65%);
font:500 16px "Segoe UI",system-ui,sans-serif;color:#d8f4ff}
.box{width:min(380px,90vw);text-align:center;padding:34px 28px;border-radius:22px;border:1px solid rgba(79,216,255,.35);
border-top:2px solid #f2c14e;background:linear-gradient(160deg,rgba(79,216,255,.12),rgba(4,14,26,.9) 45%);box-shadow:0 0 60px rgba(79,216,255,.2)}
.core{width:84px;height:84px;margin:0 auto 18px;border-radius:50%;border:2px solid #f2c14e;
background:radial-gradient(circle,#fff 0,#4fd8ff 40%,transparent 72%);box-shadow:0 0 40px #4fd8ff;animation:b 3s ease-in-out infinite}
@keyframes b{50%{transform:scale(.9);opacity:.8}}
h1{margin:0 0 4px;font-size:22px;letter-spacing:.35em;color:#4fd8ff}
p{margin:0 0 20px;color:#7598ad;font-size:14px}
input{width:100%;box-sizing:border-box;padding:12px 14px;border-radius:999px;border:1px solid rgba(79,216,255,.4);
background:rgba(0,0,0,.4);color:#fff;font-size:17px;text-align:center;letter-spacing:.08em;outline:none}
input:focus{border-color:#4fd8ff;box-shadow:0 0 0 3px rgba(79,216,255,.2)}
button{margin-top:14px;padding:10px 26px;border-radius:999px;border:1px solid #f2c14e;background:rgba(242,193,78,.15);
color:#f2c14e;font-weight:700;letter-spacing:.15em;cursor:pointer}
.err{min-height:20px;margin-top:12px;color:#ff6b7a;font-size:14px}
</style></head><body><form class="box" id="f">
<div class="core"></div><h1>J.A.R.V.I.S.</h1><p>Liaison à distance · identification requise</p>
<input id="c" type="password" autocomplete="current-password" placeholder="Code d'accès" autofocus>
<button>Connexion</button><div class="err" id="e"></div></form>
<script>
document.getElementById("f").onsubmit=async(ev)=>{ev.preventDefault();
const r=await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({code:document.getElementById("c").value})});
if(r.ok){location.replace("/");}else{document.getElementById("e").textContent=(await r.json()).detail||"Refusé";}};
</script></body></html>"""
