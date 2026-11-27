"""Recherche web et lecture de pages exécutées SUR LE PC (pour le cerveau local).

- La recherche passe par DuckDuckGo : seuls les mots-clés de la requête sortent de la machine.
- Les pages sont téléchargées et nettoyées localement ; leur contenu n'est envoyé à aucune IA en ligne.
Ces outils ne sont proposés qu'au cerveau local (Claude a ses propres outils web).
"""
import ipaddress
import re
import socket
from urllib.parse import urlparse

import httpx

from jarvis_core.plugins import tool

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
MAX_BYTES = 3_000_000


@tool(
    "Recherche sur le web (DuckDuckGo) et renvoie titres, liens et extraits. "
    "Ne mets JAMAIS d'information personnelle dans la requête (noms, mails, adresses, numéros…) : "
    "uniquement des mots-clés génériques.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "max_results": {"type": "integer", "description": "Défaut 6, max 10"},
            "news": {"type": "boolean", "description": "true = chercher dans l'actualité récente"},
        },
        "required": ["query"],
    },
    main=False,
)
def web_search_local(query: str, max_results: int = 6, news: bool = False) -> str:
    from ddgs import DDGS

    n = max(1, min(10, max_results))
    results, last_error = [], None
    # actualités d'abord si demandé, puis recherche classique en secours (fr puis international)
    attempts = ([("news", "fr-fr")] if news else []) + [("text", "fr-fr"), ("text", "wt-wt")]
    for kind, region in attempts:
        try:
            with DDGS() as d:
                results = getattr(d, kind)(query, region=region, max_results=n)
            if results:
                break
        except Exception as e:  # « No results found », limite de requêtes…
            last_error = e
    if not results and last_error:
        return f"Recherche impossible pour l'instant ({type(last_error).__name__}). Réessaie dans un moment."
    if not results:
        return "Aucun résultat."
    from datetime import date

    out = [
        f"(Date du jour : {date.today():%d/%m/%Y}. Ces extraits peuvent être anciens : privilégie les plus récents "
        "et lis la source officielle avec fetch_page avant de donner une info datée.)"
    ]
    for i, r in enumerate(results, 1):
        url = r.get("href") or r.get("url", "")
        date = f" ({r['date'][:10]})" if r.get("date") else ""
        out.append(f"{i}. {r.get('title', '')}{date}\n   {url}\n   {(r.get('body') or '')[:300]}")
    return "\n".join(out)


@tool(
    "OUTIL WEB À UTILISER EN PRIORITÉ : cherche la question sur le web ET lit automatiquement les "
    "meilleures pages, puis renvoie leur contenu. Il ne te reste qu'à répondre à partir de ce contenu "
    "(en citant les sources). Requête = mots-clés génériques, jamais d'info personnelle.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Mots-clés, ex. « Valorant patch notes dernière version »"},
            "pages": {"type": "integer", "description": "Nombre de pages à lire (défaut 3, max 4)"},
        },
        "required": ["query"],
    },
    main=False,
)
def web_research_local(query: str, pages: int = 3) -> str:
    from datetime import date

    from ddgs import DDGS

    results = []
    for region in ("fr-fr", "wt-wt"):
        try:
            with DDGS() as d:
                results = d.text(query, region=region, max_results=8)
            if results:
                break
        except Exception:
            continue
    if not results:
        return "Aucun résultat trouvé (ou recherche momentanément bloquée)."
    skip = ("youtube.com", "tiktok.com", "facebook.com", "instagram.com", "x.com", "twitter.com")
    urls = [r["href"] for r in results if r.get("href") and not any(s in r["href"] for s in skip)]
    out = [f"Date du jour : {date.today():%d/%m/%Y}. Réponds à partir de ces pages ; si elles ne sont pas "
           "à jour ou ne répondent pas, dis-le clairement.\n"]
    read = 0
    for url in urls:
        if read >= max(1, min(4, pages)):
            break
        text = fetch_page(url)
        if len(text) < 300 or text.startswith(("La page répond", "Impossible", "Ce n'est pas", "Adresse")):
            continue
        read += 1
        out.append(f"=== SOURCE {read} ===\n{text[:3500]}")
    if not read:
        out.append("Aucune page lisible. Extraits de recherche :\n" + "\n".join(f"- {r.get('title')} : {r.get('body', '')[:200]} ({r.get('href')})" for r in results[:6]))
    return "\n\n".join(out)


def _public_host(host: str) -> bool:
    """Refuse les adresses locales/privées (protège Jarvis et ton réseau)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


@tool(
    "Lit une page web et renvoie son texte principal (sans menus ni pubs). "
    "À utiliser sur les liens trouvés avec web_search_local.",
    {
        "type": "object",
        "properties": {"url": {"type": "string", "description": "Adresse complète en http(s)://"}},
        "required": ["url"],
    },
    main=False,
)
def fetch_page(url: str) -> str:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return "Adresse invalide : seules les pages http(s) sont autorisées."
    if not _public_host(u.hostname):
        return "Adresse refusée : les adresses locales ou privées ne sont pas autorisées."
    try:
        with httpx.Client(follow_redirects=True, timeout=15, headers={"User-Agent": UA, "Accept-Language": "fr,en;q=0.8"}) as c:
            with c.stream("GET", url) as r:
                if r.status_code >= 400:
                    return f"La page répond avec une erreur {r.status_code}."
                if r.url.host and not _public_host(r.url.host):
                    return "Redirection vers une adresse privée refusée."
                ctype = r.headers.get("content-type", "")
                if "html" not in ctype and "text" not in ctype:
                    return f"Ce n'est pas une page lisible ({ctype or 'type inconnu'})."
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                html = body.decode(r.encoding or "utf-8", errors="replace")
    except httpx.HTTPError as e:
        return f"Impossible de lire la page ({type(e).__name__})."

    import trafilatura

    text = trafilatura.extract(html, url=url, favor_recall=True, include_tables=True) or ""
    if not text.strip():
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style).*?</\1>", "", html, flags=re.S | re.I)))
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    head = f"{title.group(1).strip()}\n{url}\n\n" if title else f"{url}\n\n"
    if len(text) > 8000:
        text = text[:8000] + "\n[… page tronquée]"
    return head + text.strip()
