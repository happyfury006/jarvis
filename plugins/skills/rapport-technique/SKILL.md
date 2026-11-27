---
name: rapport-technique
description: Rédiger un rapport de stage, de projet ou de TP, ou un compte-rendu technique - plan, contenu de chaque partie, style, pièges qui coûtent des points.
---
# Rapport technique

## 1. Cadrer avant d'écrire
Demande (ou retrouve) : type de rapport, consignes de l'école (nombre de pages, plan imposé, date de
rendu), public (tuteur entreprise, jury ISIMA, prof de TP), et la matière disponible : code, notes,
résultats, captures. Crée une tâche avec l'échéance (todo_add) si elle n'existe pas.

## 2. Plans types
**Rapport de stage** : remerciements · introduction (contexte, mission, problématique en une phrase) ·
présentation de l'entreprise et de l'équipe (court) · travail réalisé (une partie par grande tâche :
besoin → solution → choix techniques justifiés → résultat) · difficultés et solutions · bilan technique
et personnel (compétences acquises, lien avec la formation, projet pro) · conclusion · glossaire, annexes.

**Rapport de projet** : introduction et objectifs · cahier des charges · conception (architecture,
diagrammes UML ou schéma de données) · réalisation (points techniques marquants, extraits de code
courts et commentés) · tests et validation · gestion de projet (répartition, planning prévu/réel, outils) ·
bilan et améliorations possibles.

**Compte-rendu de TP** : objectif · démarche · résultats (tableaux, mesures, captures) · analyse
(ce que montrent les résultats, écarts avec l'attendu) · réponses aux questions · conclusion.

## 3. Style
- Une idée par paragraphe, première phrase = l'idée. Phrases courtes. Présent ou passé composé, « nous »
  ou « je » selon l'usage de l'école (demande), mais jamais de mélange.
- Justifier chaque choix technique (« nous avons choisi PostgreSQL car… plutôt que… »).
- Chiffrer : temps de réponse, nombre d'utilisateurs, couverture de tests, gains.
- Figures et tableaux numérotés, légendés, cités dans le texte. Code : extraits de 10-20 lignes maximum,
  le reste en annexe ou sur le dépôt.
- Sigles définis à la première utilisation, glossaire si nombreux.

## 4. Ce qui coûte des points
Paraphraser l'entreprise pendant 5 pages · raconter son stage jour par jour · aucun recul critique ·
fautes d'orthographe · figures illisibles · conclusion qui recopie l'introduction · informations
confidentielles de l'entreprise (vérifier ce qui peut être publié).

## 5. Méthode de travail
Plan validé avec Julen → rédaction partie par partie (relecture à chaque fois) → introduction et
conclusion en DERNIER → relecture (skill « relecture-correction ») → doc_save dossier « rapports ».
Ne rien inventer : tout résultat inconnu devient [À COMPLÉTER : …].
