---
name: revue-de-code
description: Relire du code (projet perso, TP, stage) comme un développeur senior - bugs, sécurité, lisibilité, tests - avec des retours classés et actionnables.
---
# Revue de code

## 1. Contexte
Quel projet ou fichier, quel langage, quel objectif (rendu noté, mise en production, apprentissage) ?
Lire le code réel : dev_tree pour la structure, dev_read pour les fichiers concernés, dev_git pour
voir ce qui a changé récemment. Code collé ou copié : clipboard_read.

## 2. Ordre de lecture
1. **Correction** : le code fait-il ce qui est demandé ? Cas limites (liste vide, null, 0, entrée
   énorme, accents/Unicode), erreurs mal gérées, ressources non fermées, concurrence.
2. **Sécurité** : injections (SQL, commandes, chemins), secrets en dur ou commités, entrées non
   validées, mots de passe stockés en clair (→ hachage bcrypt/argon2), dépendances obsolètes.
3. **Conception** : responsabilités mélangées, duplication, fonctions de plus de 40 lignes, couplage fort.
4. **Lisibilité** : noms explicites, commentaires qui disent POURQUOI (pas quoi), cohérence du style.
5. **Tests** : y en a-t-il ? Couvrent-ils les cas limites ? Proposer les 3 tests les plus utiles.
6. **Performance** : seulement s'il y a un vrai problème (boucle en O(n²) sur de grosses données,
   requêtes en boucle).

## 3. Rendu
Retours classés :
- 🔴 **À corriger** (bug, faille) ;
- 🟠 **À améliorer** (conception, robustesse) ;
- 🟢 **Détails** (style).

Pour chaque point : fichier:ligne, le problème en une phrase, pourquoi c'est un problème, et la
correction proposée (extrait de code court). Maximum 10 points, les plus importants d'abord.
Terminer par ce qui est BIEN fait : il doit savoir quoi garder.

Pour un TP noté : explique et guide, mais laisse-le écrire la correction lui-même.
