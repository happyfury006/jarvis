# Jarvis v0 — agent texte Gmail + Agenda

Mets ce dossier dans un vrai dossier de projets (pas dans Téléchargements).

## 1. Installer

```bash
cd jarvis
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # puis colle ta clé API Anthropic dedans
```

Clé API : https://console.anthropic.com → API Keys (facturé à l'usage, mets une limite de dépense).

## 2. Accès Google (la partie la plus pénible, ~15 min)

1. https://console.cloud.google.com → créer un projet « jarvis ».
2. *APIs & Services → Library* : activer **Gmail API** et **Google Calendar API**.
3. *OAuth consent screen* : type **External**, remplir le minimum, et t'ajouter
   toi-même dans **Test users** (sinon erreur 403 access_denied).
4. *Credentials → Create credentials → OAuth client ID* → type **Desktop app**.
5. Télécharger le JSON, le renommer `credentials.json` et le mettre dans ce dossier.

Au premier `python agent.py`, un navigateur s'ouvre pour autoriser l'accès →
`token.json` est créé. En mode « Testing », le jeton expire au bout de 7 jours :
supprime `token.json` et relance pour te reconnecter.

## 3. Lancer

```bash
python agent.py
```

Essais :
- « Résume mes mails non lus »
- « Qu'est-ce que j'ai cette semaine ? »
- « Bloque 2h jeudi après-midi pour le projet tuteuré, si c'est libre »
- « Prépare une réponse polie au dernier mail de [quelqu'un] »

## Architecture

```
agent.py         boucle agent (LLM → outil → résultat → LLM ...)
tools_google.py  fonctions Python + schémas JSON des outils
auth.py          OAuth Google
```

**Ajouter un outil** = 3 choses dans `tools_google.py` (ou un nouveau fichier) :
une fonction Python, son schéma dans `TOOLS`, une ligne dans `dispatch`.

## Sécurité

- `.env`, `credentials.json`, `token.json` ne doivent JAMAIS être commités (déjà dans `.gitignore`).
- L'agent ne peut pas envoyer de mail, seulement créer des brouillons.
- Toute création (brouillon, événement) demande ta confirmation dans le terminal.

## Prochaines étapes

1. Outil « déployer mon site » (git pull + build sur OVH via SSH).
2. Passer les outils en serveur **MCP** pour les réutiliser ailleurs.
3. Ajouter la voix : faster-whisper (entrée) + Piper (sortie) autour de `run_turn`.
