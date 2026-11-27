---
name: writeup-ctf
description: Rédiger le write-up d'un challenge CTF résolu (ou d'une box d'entraînement) - démarche, outils, preuve, leçons - pour le portfolio et pour retenir.
---
# Write-up CTF

À faire APRÈS résolution, et seulement pour un environnement autorisé (CTF, plateforme d'entraînement,
lab personnel). Pas de write-up d'un CTF encore en cours si le règlement l'interdit : vérifier.

## Structure
```
# <Nom du challenge> — <CTF / plateforme> (<catégorie>, <points ou difficulté>)
## Énoncé
Résumé en 2-3 lignes + fichiers ou service fournis.
## Reconnaissance
Ce qui a été observé en premier (scan, type de fichier, code source, comportement).
## Piste et exploitation
Étapes numérotées : hypothèse → test → résultat. Inclure aussi les fausses pistes
importantes (c'est là qu'on apprend). Commandes et extraits de code courts, commentés.
## Flag
Le format du flag, ou le flag masqué si le CTF est encore ouvert.
## Leçons
- La vulnérabilité en une phrase + son nom (CWE si pertinent).
- Comment la corriger côté défense.
- L'outil ou la technique à retenir.
```

## Conseils
- Écrire pour quelqu'un qui découvre la catégorie : expliquer le « pourquoi » de chaque étape.
- Captures et sorties de commandes réduites au nécessaire.
- Ne jamais publier d'identifiants réels, d'IP privées ou d'informations sur une cible hors CTF.
- Enregistrer avec doc_save (dossier « ctf ») ; proposer d'en faire un article de portfolio s'il est solide.
- Retenir la technique apprise (remember, catégorie « études ») pour la proposer en révision plus tard.
