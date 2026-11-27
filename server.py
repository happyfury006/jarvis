"""Serveur Jarvis : interface web + WebSocket.  Lancer :  python server.py"""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import threading
import webbrowser

import anthropic
import httpx
import psutil
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import time
from datetime import datetime

from jarvis_core import config, google_api, graph, history, jsonstore, memory, models, remote_auth, stt, tts, usage, weather
from jarvis_core.local_brain import LocalBrainError
from jarvis_core.orchestrator import Jarvis
from jarvis_core.plugins import Registry

registry = Registry(config.PLUGINS_DIR)
app = FastAPI(title="Jarvis")
app.mount("/static", StaticFiles(directory=config.WEB_DIR), name="static")
psutil.cpu_percent(None)  # initialise la mesure CPU


NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}
BOOT_ID = f"{time.time():.0f}"


@app.middleware("http")
async def remote_guard(request, call_next):
    """Accès via Tailscale (Mac…) : code d'accès obligatoire. Sur le PC lui-même : rien à saisir."""
    host = request.client.host if request.client else None
    if remote_auth.is_remote(request.headers, host) and request.url.path != "/api/login":
        if not remote_auth.valid_token(request.cookies.get(remote_auth.COOKIE)):
            if request.url.path == "/":
                return Response(remote_auth.LOGIN_PAGE, media_type="text/html", headers=NO_CACHE)
            return JSONResponse({"detail": "identification requise"}, status_code=401)
    return await call_next(request)


@app.post("/api/login")
async def login(request: Request, payload: dict):
    who = request.headers.get("tailscale-user-login", "inconnu")
    ok, msg = remote_auth.check_code(str(payload.get("code", "")), who)
    if not ok:
        raise HTTPException(401, msg)
    resp = JSONResponse({"ok": True})
    resp.set_cookie(remote_auth.COOKIE, remote_auth.make_token(), max_age=remote_auth.MAX_AGE,
                    httponly=True, secure=True, samesite="strict", path="/")
    print(f"[accès distant] connexion de {remote_auth.remote_user(request.headers)}")
    return resp


@app.get("/api/client")
async def client_info(request: Request):
    host = request.client.host if request.client else None
    remote = remote_auth.is_remote(request.headers, host)
    return {"remote": remote, "user": remote_auth.remote_user(request.headers) if remote else "PC"}


@app.middleware("http")
async def no_stale_files(request, call_next):
    """Empêche le navigateur de garder une ancienne version de l'interface en cache."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers.update(NO_CACHE)
    return response


@app.get("/")
async def index():
    # numéro de version sur chaque fichier = toujours la dernière interface après une mise à jour
    html = (config.WEB_DIR / "index.html").read_text(encoding="utf-8")

    def versioned(match):
        path = match.group(1)
        f = config.WEB_DIR / path.split("?")[0]
        v = int(f.stat().st_mtime) if f.exists() else 0
        return f'"/static/{path}?v={v}"'

    import re as _re
    html = _re.sub(r'"/static/([^"?]+)"', versioned, html)
    return Response(html, media_type="text/html", headers=NO_CACHE)


@app.get("/api/plugins")
async def plugins():
    return registry.summary()


@app.post("/api/reload")
async def reload_plugins():
    registry.load()
    return registry.summary()


@app.get("/api/status")
async def status():
    local_ok = False
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            local_ok = (await c.get(f"{config.OLLAMA_URL}/api/tags")).status_code == 200
    except httpx.HTTPError:
        pass
    sel = models.selected()
    return {"claude_model": sel["claude"], "local_model": sel["local"], "local_online": local_ok}


@app.get("/api/system")
async def system():
    mem = psutil.virtual_memory()
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return {
        "cpu": psutil.cpu_percent(None),
        "ram": mem.percent,
        "ram_used_gb": round(mem.used / 1e9, 1),
        "ram_total_gb": round(mem.total / 1e9, 1),
        "battery": None if bat is None else {"percent": round(bat.percent), "plugged": bat.power_plugged},
        "gpu": await asyncio.to_thread(_gpu),
    }


@app.get("/api/weather")
async def get_weather():
    try:
        d = await weather.forecast(config.CITY_LAT, config.CITY_LON)
    except httpx.HTTPError:
        raise HTTPException(503, "météo indisponible")
    cur = d["current"]
    label, icon = weather.describe(cur["weather_code"])
    daily = d["daily"]
    days = []
    for i, day in enumerate(daily["time"]):
        dl, di = weather.describe(daily["weather_code"][i])
        days.append({"date": day, "label": dl, "icon": di, "min": round(daily["temperature_2m_min"][i]),
                     "max": round(daily["temperature_2m_max"][i]), "rain": daily["precipitation_probability_max"][i]})
    return {
        "city": config.CITY,
        "temp": round(cur["temperature_2m"]),
        "feels": round(cur["apparent_temperature"]),
        "label": label,
        "icon": icon,
        "humidity": cur["relative_humidity_2m"],
        "wind": round(cur["wind_speed_10m"]),
        "min": round(daily["temperature_2m_min"][0]),
        "max": round(daily["temperature_2m_max"][0]),
        "rain": daily["precipitation_probability_max"][0],
        "days": days,
    }


clients: set[WebSocket] = set()


async def broadcast(ev: dict) -> None:
    for ws in list(clients):
        try:
            await ws.send_json(ev)
        except Exception:
            clients.discard(ws)


def _plugin(name: str):
    """Module d'un plugin outil chargé par le registre (ex. « agenda »)."""
    import sys
    return sys.modules.get(f"jarvis_plugin_{name}")


async def scheduler() -> None:
    """Toutes les 30 s : rappels échus ; toutes les 5 min : événements Google à venir."""
    announced: set[str] = set()
    events: list[dict] = []
    last_fetch = 0.0
    while True:
        try:
            agenda = _plugin("agenda")
            if agenda:
                for r in await asyncio.to_thread(agenda.due_reminders):
                    await broadcast({"type": "notify", "kind": "reminder", "title": "Rappel", "text": r["text"]})
                if google_api.status()["connected"]:
                    if time.time() - last_fetch > 300:
                        events = await asyncio.to_thread(agenda.upcoming_events, 2)
                        last_fetch = time.time()
                    now = datetime.now().astimezone()
                    for e in events:
                        start = e["start"].get("dateTime")
                        if not start or e["id"] in announced:
                            continue
                        minutes = (datetime.fromisoformat(start) - now).total_seconds() / 60
                        if 0 <= minutes <= 10:
                            announced.add(e["id"])
                            await broadcast({"type": "notify", "kind": "event", "title": "Agenda",
                                             "text": f"Dans {max(1, round(minutes))} minutes : {e.get('summary', 'un événement')}."})
        except Exception as e:
            print("[scheduler]", e)
        await asyncio.sleep(30)


@app.on_event("startup")
async def _warm_stt():
    stt.warmup()  # charge Whisper en arrière-plan dès le démarrage
    remote_auth.access_code()  # crée le code d'accès à distance s'il n'existe pas encore
    asyncio.create_task(scheduler())


@app.get("/api/stages")
async def stages_list():
    mod = _plugin("stages")
    return mod.load() if mod else []


@app.get("/api/usage")
async def usage_summary():
    return usage.summary()


@app.post("/api/credit")
async def set_credit(payload: dict):
    try:
        amount = float(str(payload.get("amount", "")).replace(",", "."))
    except ValueError:
        raise HTTPException(400, "montant invalide")
    return usage.credit_set(amount)


_gpu_cache: dict = {}


def _gpu() -> dict | None:
    if time.time() - _gpu_cache.get("t", 0) < 5:
        return _gpu_cache.get("v")
    v = None
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            out = subprocess.run([exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout
            name, used, total, util, temp = [x.strip() for x in out.splitlines()[0].split(",")]
            num = lambda s: float(s) if s.replace(".", "", 1).isdigit() else 0.0  # noqa: E731 ([N/A] possible)
            v = {"name": name, "used_gb": round(num(used) / 1024, 1), "total_gb": round(num(total) / 1024, 1),
                 "util": round(num(util)), "temp": round(num(temp))}
        except Exception:
            v = None
    _gpu_cache.update(t=time.time(), v=v)
    return v


@app.get("/api/system/details")
async def system_details():
    def collect():
        procs = []
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                procs.append((p.info["memory_info"].rss, p.info["name"]))
            except (psutil.Error, AttributeError, TypeError):
                pass
        merged: dict[str, int] = {}
        for rss, name in procs:
            merged[name] = merged.get(name, 0) + rss
        top = sorted(merged.items(), key=lambda x: -x[1])[:8]
        disk = psutil.disk_usage("C:\\")
        return {
            "cpu": psutil.cpu_percent(None), "cores": psutil.cpu_count(), "ram": psutil.virtual_memory().percent,
            "top": [{"name": n, "mb": round(b / 1e6)} for n, b in top],
            "disk": {"used_gb": round(disk.used / 1e9), "total_gb": round(disk.total / 1e9), "percent": disk.percent},
            "gpu": _gpu(), "uptime_h": round((time.time() - psutil.boot_time()) / 3600, 1),
        }
    return await asyncio.to_thread(collect)


@app.get("/api/graph")
async def brain_graph():
    return await asyncio.to_thread(graph.build, registry)


@app.get("/api/memory")
async def memory_list():
    return {"items": memory.all_items(), "categories": memory.CATEGORIES}


@app.post("/api/memory")
async def memory_add(payload: dict):
    text = str(payload.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "souvenir vide")
    return memory.add(text, str(payload.get("category", "autre")), bool(payload.get("sensitive")), source="toi")


@app.patch("/api/memory/{mid}")
async def memory_update(mid: str, payload: dict):
    it = memory.update(mid, text=payload.get("text"), sensitive=payload.get("sensitive"), category=payload.get("category"))
    if not it:
        raise HTTPException(404, "souvenir introuvable")
    return it


@app.delete("/api/memory/{mid}")
async def memory_delete(mid: str):
    if not memory.delete(mid):
        raise HTTPException(404, "souvenir introuvable")
    return {"ok": True}


@app.get("/api/models")
async def models_catalog():
    return await asyncio.to_thread(models.catalog)


@app.post("/api/models")
async def models_select(payload: dict):
    try:
        return models.select(claude=payload.get("claude"), local=payload.get("local"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/agents/brains")
async def agent_brains():
    from jarvis_core.orchestrator import agent_brain, agent_model

    out = []
    for a in registry.agents.values():
        brain = agent_brain(a, False)
        out.append({"name": a.name, "default": a.brain, "choice": models.agent_choice(a.name) or "auto",
                    "brain": brain, "model": agent_model(a, brain), "private": a.private,
                    "web": bool(a.server_tools), "description": a.description})
    return out


@app.post("/api/agents/brains")
async def set_agent_brain(payload: dict):
    name, choice = str(payload.get("name", "")), str(payload.get("choice", "auto"))
    agent = registry.agents.get(name)
    if not agent:
        raise HTTPException(400, "agent inconnu")
    if agent.private and models.is_claude(choice):
        raise HTTPException(400, "agent privé : il reste en local")
    models.set_agent(name, choice)
    return {"ok": True}


@app.get("/api/google")
async def google_status():
    return await asyncio.to_thread(google_api.status, True)


@app.post("/api/google/connect")
async def google_connect():
    """Ouvre la page d'autorisation Google dans le navigateur (connexion ou reconnexion)."""
    if not google_api.status()["client_file"]:
        raise HTTPException(400, "Fichier data/google_credentials.json manquant (étape 5).")
    return {"started": google_api.authorize_in_background()}
    threading.Thread(target=lambda: tts.synthesize("Prêt.", "pierre"), daemon=True).start()


@app.get("/api/stt")
async def stt_status():
    return stt.info()


@app.post("/api/transcribe")
async def transcribe(request: Request, rate: int = 16000):
    pcm = await request.body()
    if len(pcm) > 16000 * 2 * 60:
        raise HTTPException(413, "audio trop long")
    try:
        text = await asyncio.to_thread(stt.transcribe, pcm, rate)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return {"text": text}


@app.get("/api/lexicon")
async def lexicon():
    """Lexique de prononciation (plugins/prononciation.txt) : [[écrit, prononcé], …]."""
    path = config.PLUGINS_DIR / "prononciation.txt"
    pairs = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                written, spoken = (s.strip() for s in line.split("=", 1))
                if written and spoken:
                    pairs.append([written, spoken])
    # les expressions les plus longues d'abord (« La casa de papel » avant « La »)
    return sorted(pairs, key=lambda p: -len(p[0]))


@app.get("/api/voices")
async def voices():
    return tts.available()


@app.post("/api/tts")
async def text_to_speech(payload: dict):
    text = str(payload.get("text", "")).strip()[:1000]
    if not text:
        raise HTTPException(400, "texte vide")
    length = min(2.0, max(0.5, float(payload.get("length_scale", 1.0))))
    try:
        wav = await asyncio.to_thread(tts.synthesize, text, str(payload.get("voice", "tom")), length)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(wav, media_type="audio/wav")


@app.get("/api/conversations")
async def conversations():
    return history.list_all()


@app.delete("/api/conversations/{cid}")
async def delete_conversation(cid: str):
    if not history.delete(cid):
        raise HTTPException(404, "conversation introuvable")
    return {"ok": True}


def friendly(e: Exception) -> str:
    if isinstance(e, anthropic.AuthenticationError):
        return "Clé API Anthropic invalide ou absente : vérifie ANTHROPIC_API_KEY dans .env."
    if isinstance(e, anthropic.RateLimitError):
        return "Limite de requêtes Claude atteinte, réessaie dans un instant."
    if isinstance(e, anthropic.APIConnectionError):
        return "Impossible de joindre l'API Claude (connexion internet ?)."
    if isinstance(e, anthropic.APIStatusError):
        return f"Erreur API Claude ({e.status_code}) : {e.message}"
    if isinstance(e, httpx.ConnectError):
        return f"Le modèle local ne répond pas : Ollama est-il lancé sur {config.OLLAMA_URL} ?"
    if isinstance(e, LocalBrainError):
        return str(e)
    return f"{type(e).__name__} : {e}"


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    host = ws.client.host if ws.client else None
    remote = remote_auth.is_remote(ws.headers, host)
    if remote and not remote_auth.valid_token(ws.cookies.get(remote_auth.COOKIE)):
        await ws.close(code=4401)  # identification requise
        return
    await ws.accept()
    clients.add(ws)
    # identifiant de démarrage : la page se recharge seule si le serveur a été mis à jour/redémarré
    await ws.send_json({"type": "hello", "boot": BOOT_ID})
    jarvis = Jarvis(registry)
    jarvis.remote = remote
    task: asyncio.Task | None = None

    async def emit(ev: dict) -> None:
        await ws.send_json(ev)

    async def send_conversation() -> None:
        await emit({"type": "conversation", "id": jarvis.id, "title": jarvis.title, "messages": jarvis.transcript})

    async def process(text: str, mode: str) -> None:
        try:
            answer = await jarvis.handle(text, mode, emit)
            if jarvis.transcript:
                history.save(jarvis.to_dict())
            await emit({"type": "done", "text": answer})
            await emit({"type": "saved", "id": jarvis.id, "title": jarvis.title})
        except asyncio.CancelledError:
            try:
                await emit({"type": "done", "text": "", "cancelled": True})
            except Exception:
                pass
            raise
        except Exception as e:
            await emit({"type": "error", "message": friendly(e)})

    async def cancel_running() -> None:
        if task and not task.done():
            task.cancel()
            try:
                await task
            except BaseException:
                pass

    try:
        while True:
            data = await ws.receive_json()
            kind = data.get("type")
            if kind == "message":
                if task and not task.done():
                    await emit({"type": "error", "message": "Je suis encore sur la demande précédente."})
                    continue
                task = asyncio.create_task(process(str(data.get("text", "")), data.get("mode", "auto")))
            elif kind in ("note_hide", "notes_clear"):
                # masque une note (paire question/réponse) ou toutes : elles restent dans l'historique de l'IA
                pairs = range(len(jarvis.transcript) // 2)
                targets = pairs if kind == "notes_clear" else [int(data.get("index", -1))]
                for k in targets:
                    if 0 <= k < len(jarvis.transcript) // 2:
                        jarvis.transcript[2 * k]["hidden"] = True
                        jarvis.transcript[2 * k + 1]["hidden"] = True
                if jarvis.transcript:
                    history.save(jarvis.to_dict())
            elif kind == "confirm_reply":
                jarvis.resolve_confirm(str(data.get("id", "")), bool(data.get("ok")))
            elif kind == "stop":
                await cancel_running()
            elif kind in ("new", "reset"):
                await cancel_running()
                jarvis.reset()
                await send_conversation()
            elif kind == "load":
                await cancel_running()
                state = history.load(str(data.get("id", "")))
                if state:
                    jarvis.load_state(state)
                else:
                    jarvis.reset()
                await send_conversation()
    except WebSocketDisconnect:
        if task and not task.done():
            task.cancel()
    finally:
        clients.discard(ws)


def free_port(start: int) -> int:
    """Premier port libre à partir de `start` (un autre programme peut occuper le port habituel)."""
    import socket

    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                print(f"[jarvis] port {port} déjà utilisé, j'essaie le suivant…")
    raise SystemExit("Aucun port libre trouvé.")


def open_window(port: int) -> None:
    url = f"http://localhost:{port}"
    # Edge/Chrome en mode « app » = fenêtre sans barre d'adresse, comme une appli desktop
    for exe in ("msedge", "chrome"):
        path = shutil.which(exe)
        if path:
            subprocess.Popen([path, f"--app={url}"])
            return
    for path in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ):
        try:
            subprocess.Popen([path, f"--app={url}"])
            return
        except OSError:
            continue
    webbrowser.open(url)


if __name__ == "__main__":
    for err in registry.errors:
        print("[plugin]", err)
    # Jarvis tourne déjà (démarrage automatique) ? On ouvre juste sa fenêtre, sans en lancer un second.
    try:
        if httpx.get(f"http://127.0.0.1:{config.PORT}/api/client", timeout=2).status_code == 200:
            print(f"[jarvis] déjà en marche sur le port {config.PORT} : ouverture de la fenêtre.")
            if not os.environ.get("JARVIS_NO_WINDOW"):
                open_window(config.PORT)
            raise SystemExit(0)
    except httpx.HTTPError:
        pass
    port = free_port(config.PORT)
    print(f"[jarvis] interface : http://localhost:{port}")
    if not os.environ.get("JARVIS_NO_WINDOW"):  # redémarrage : la fenêtre déjà ouverte se recharge seule
        threading.Timer(1.5, open_window, args=(port,)).start()
    # 127.0.0.1 uniquement : Jarvis peut agir sur ta machine, il ne doit pas être exposé au réseau.
    uvicorn.run(app, host="127.0.0.1", port=port)
