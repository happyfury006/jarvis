"""Cerveau Claude : boucle agentique en streaming avec outils."""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

from anthropic import AsyncAnthropic

from . import config, usage
from .plugins import Tool

Emit = Callable[[dict], Awaitable[None]]
Execute = Callable[[str, object], Awaitable[tuple[str, bool]]]

# Outils hébergés par Anthropic (aucun code à écrire côté Jarvis)
SERVER_TOOLS = {
    "web_search": {"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
    "web_fetch": {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 5},
}
# Haiku utilise les versions de base des outils web
HAIKU_SERVER_TOOLS = {
    "web_search": {"type": "web_search_20250305", "name": "web_search", "max_uses": 5},
    "web_fetch": {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 5},
}


class ClaudeBrain:
    def __init__(self) -> None:
        self._client: AsyncAnthropic | None = None

    @property
    def client(self) -> AsyncAnthropic:
        # Créé à la première utilisation : Jarvis démarre même sans clé API.
        if self._client is None:
            self._client = AsyncAnthropic()
        return self._client

    async def run(
        self,
        *,
        system: str,
        messages: list,
        tools: list[Tool],
        server_tools: list[str],
        execute: Execute,
        emit: Emit,
        model: str | None = None,
    ) -> str:
        """`messages` se termine par le message utilisateur ; il est complété en place."""
        start = len(messages)
        model = model or config.CLAUDE_MODEL
        haiku = "haiku" in model
        server_defs = HAIKU_SERVER_TOOLS if haiku else SERVER_TOOLS
        api_tools = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.parameters,
                "eager_input_streaming": True,
            }
            for t in tools
        ] + [server_defs[n] for n in server_tools if n in server_defs]

        params = dict(
            model=model,
            max_tokens=config.CLAUDE_MAX_TOKENS,
            system=system,
            output_config={"effort": config.CLAUDE_EFFORT},
            cache_control={"type": "ephemeral"},
        )
        if not haiku:
            # Si Claude refuse (classifieurs de sécurité), le serveur bascule sur un autre modèle.
            # (Haiku 5.5 n'a pas de bascule côté serveur.)
            params.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if api_tools:
            params["tools"] = api_tools

        spoken: list[str] = []
        json_retries = 0
        while True:
            try:
                async with self.client.beta.messages.stream(messages=messages, **params) as stream:
                    async for event in stream:
                        if event.type == "text":
                            spoken.append(event.text)
                            await emit({"type": "token", "text": event.text})
                        elif event.type == "content_block_start" and event.content_block.type == "server_tool_use":
                            await emit({"type": "tool", "name": event.content_block.name, "input": {}})
                    response = await stream.get_final_message()
                json_retries = 0
                try:
                    await emit({"type": "usage", **usage.record(response.model, response.usage)})
                except Exception as e:  # le suivi ne doit jamais casser une réponse
                    print("[usage]", e)
            except ValueError:
                # JSON d'outil illisible pendant le streaming : on relance le tour.
                json_retries += 1
                if json_retries > 2:
                    raise
                continue

            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason == "refusal":
                del messages[start - 1 :]
                return "".join(spoken) or "Je ne peux pas traiter cette demande."
            if response.stop_reason == "max_tokens" and tool_uses:
                del messages[start - 1 :]
                return "".join(spoken) + "\n(Réponse tronquée.)"

            # On renvoie le contenu tel quel (blocs de réflexion compris) : obligatoire pour la suite.
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "pause_turn":
                continue
            if not tool_uses:
                return "".join(spoken).strip()

            outputs = await asyncio.gather(*(execute(b.name, b.input) for b in tool_uses))
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err}
                        for b, (out, err) in zip(tool_uses, outputs)
                    ],
                }
            )
            spoken.append("\n")
