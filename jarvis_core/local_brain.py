"""Cerveau local : modèle Ollama, rien ne quitte la machine."""
from __future__ import annotations

import json
import re
from typing import Awaitable, Callable

import httpx

from . import config
from .plugins import Tool

Emit = Callable[[dict], Awaitable[None]]
Execute = Callable[[str, object], Awaitable[tuple[str, bool]]]

_THINK = re.compile(r"<think>.*?(</think>|$)", re.S)


class LocalBrainError(Exception):
    pass


class LocalBrain:
    async def run(
        self,
        *,
        system: str,
        messages: list,
        tools: list[Tool],
        execute: Execute,
        emit: Emit,
        model: str | None = None,
    ) -> str:
        api_tools = [
            {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
            for t in tools
        ]
        full = ""
        think_ok = True
        timeout = httpx.Timeout(600, connect=5)
        async with httpx.AsyncClient(base_url=config.OLLAMA_URL, timeout=timeout) as client:
            step = 0
            while step < config.LOCAL_MAX_STEPS:
                step += 1
                payload = {
                    "model": model or config.OLLAMA_MODEL,
                    "messages": [{"role": "system", "content": system}] + messages,
                    "stream": True,
                }
                # libère la mémoire de la carte graphique 2 min après la dernière question locale
                payload["keep_alive"] = config.OLLAMA_KEEP_ALIVE
                if think_ok:
                    payload["think"] = config.OLLAMA_THINK
                if api_tools:
                    payload["tools"] = api_tools

                content, tool_calls = "", []
                async with client.stream("POST", "/api/chat", json=payload) as r:
                    if r.status_code != 200:
                        body = (await r.aread()).decode(errors="replace")
                        if "does not support tools" in body and api_tools:
                            api_tools = []  # modèle sans outils : on continue en simple chat
                            step -= 1
                            continue
                        if "think" in body and think_ok:
                            think_ok = False  # modèle sans option de réflexion : on réessaie sans
                            step -= 1
                            continue
                        if r.status_code == 404:
                            raise LocalBrainError(
                                f"Modèle local « {payload['model']} » introuvable. Lance : ollama pull {payload['model']}"
                            )
                        raise LocalBrainError(f"Ollama {r.status_code} : {body[:300]}")
                    async for line in r.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        if "error" in chunk:
                            raise LocalBrainError(chunk["error"])
                        msg = chunk.get("message") or {}
                        if msg.get("content"):
                            content += msg["content"]
                            await emit({"type": "token", "text": msg["content"]})
                        if msg.get("tool_calls"):
                            tool_calls.extend(msg["tool_calls"])

                assistant = {"role": "assistant", "content": content}
                if tool_calls:
                    assistant["tool_calls"] = tool_calls
                messages.append(assistant)
                full += _THINK.sub("", content)

                if not tool_calls:
                    return full.strip()

                for tc in tool_calls:
                    fn = tc.get("function", {})
                    args = fn.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            pass
                    out, _ = await execute(fn.get("name", ""), args)
                    messages.append({"role": "tool", "content": out, "tool_name": fn.get("name", "")})
                full += "\n"

        return full.strip() + "\n(Limite d'étapes atteinte.)"
