# J.A.R.V.I.S.

Assistant vocal local avec deux cerveaux :

- **Claude** (API Anthropic) pour le quotidien : rapide, puissant, recherche web.
- **Modèle local** (Ollama) pour le sensible : rien ne quitte la machine.

## Démarrage

1. Installe [Ollama](https://ollama.com), puis : `ollama pull qwen3:8b`
2. Double-clique sur `jarvis.bat` (le premier lancement installe tout et ouvre `.env` :
   colle ta clé `ANTHROPIC_API_KEY`, enregistre, relance).
3. Jarvis s'ouvre dans une fenêtre Edge/Chrome. Clique sur 🎙 (ou Espace) pour parler.

## Qui répond ?

| Situation | Cerveau |
|---|---|
| Mode **Claude** ou **Local** sélectionné | celui choisi |
| Message commençant par `privé:` / `local:` | local |
| Message commençant par `claude:` | Claude |
| Mode **Auto** + mot sensible (`JARVIS_SENSITIVE_KEYWORDS`) | local |
| Mode **Auto** sinon | Claude |

Garanties : les échanges faits en local ne sont jamais renvoyés à Claude ; les outils et
agents marqués `private` ne sont jamais proposés à Claude ; en contexte privé, un agent
« claude » tourne en local.

## Agents

| Agent | Rôle | Cerveau |
|---|---|---|
| organisation | agenda Google, rappels, planning de révisions | Claude |
| briefing | point du jour (météo, agenda, stages, actu IA, patchs) — bouton ☀ | Claude |
| stages | suivi des candidatures, relances, préparation d'entretiens, recherche d'offres | Claude |
| courrier | lit Gmail, détecte les réponses des entreprises, met à jour le suivi, brouillons | **local** |
| tuteur | explications, fiches et quiz à partir de tes cours | Claude |
| dev | lit tes projets, explique les erreurs, git, lance des commandes | Claude |
| chercheur, cine-series, gaming | recherche web, ciné/séries, jeux vidéo | Claude |
| coffre | notes personnelles | **local** |

Les actions qui engagent (ajout à l'agenda, brouillon de mail, commande, suppression)
demandent toujours ta **validation** dans l'interface. Jarvis n'envoie jamais de mail :
il prépare des brouillons dans Gmail.

### Dossiers de cours et de projets

Dans `.env` (plusieurs dossiers séparés par `;`), puis redémarre Jarvis :

```
JARVIS_COURS_DIRS=C:\Users\julen\OneDrive\Bureau\Clermont\Cours
JARVIS_PROJECT_DIRS=C:\Users\julen\Projets
```

### Connexion Google (Agenda + Gmail) — une seule fois

1. Va sur <https://console.cloud.google.com>, crée un projet « Jarvis ».
2. **API et services → Bibliothèque** : active **Google Calendar API** et **Gmail API**.
3. **Google Auth Platform** (écran de consentement OAuth) : type *Externe*, nom « Jarvis »,
   ton adresse mail. Dans **Audience**, ajoute ton adresse comme *utilisateur test*,
   puis passe l'état de publication sur **En production** (sinon il faut se reconnecter tous les 7 jours).
4. **Clients → Créer un client → Application de bureau**, puis télécharge le JSON.
5. Renomme-le `google_credentials.json` et place-le dans `jarvis\data\`.
6. Double-clique sur `connect_google.bat` et autorise Jarvis (Google affiche « application
   non validée » : c'est normal, c'est la tienne → *Paramètres avancés → Accéder à Jarvis*).

Autorisations demandées : agenda (lecture/écriture), Gmail en lecture, et création de brouillons.

## Ajouter tes propres briques (dans `plugins/`)

Après modification, clique sur ↻ dans le panneau Agents (pas besoin de redémarrer).

### Un outil (action Python) — `plugins/tools/mon_outil.py`

```python
from jarvis_core.plugins import tool

@tool("Allume la lumière du salon.",
      {"type": "object", "properties": {"niveau": {"type": "integer"}}, "required": ["niveau"]})
def allumer_salon(niveau: int) -> str:
    ...  # appel à ta domotique, une API, un script…
    return "Lumière allumée."
```

`private=True` dans `@tool(...)` = réservé au modèle local. Les fonctions `async def` marchent aussi.

### Un agent (sous-IA spécialisée) — `plugins/agents/mon_agent.md`

```markdown
---
name: comptable
description: Analyse mes dépenses et prépare mon budget.
brain: local            # claude ou local
model: qwen3:14b        # optionnel
tools: [read_notes]     # outils autorisés, ou ["*"]
server_tools: []        # Claude seulement : web_search, web_fetch
private: true           # jamais appelable depuis Claude
---
Prompt système de l'agent…
```

### Un skill (savoir-faire chargé à la demande) — `plugins/skills/<nom>/SKILL.md`

Frontmatter `name` + `description`, puis les instructions. Jarvis voit la liste et charge
le skill complet seulement quand il en a besoin.

### Personnalité

Édite `plugins/persona.md` (ton prénom, ton style, ton contexte).
