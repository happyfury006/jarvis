---
name: debug-methodique
description: Déboguer méthodiquement une erreur ou un comportement inattendu dans un projet.
---
# Débogage méthodique

1. **Reproduire** : commande exacte, entrée, résultat obtenu vs attendu. Lis le message
   d'erreur EN ENTIER (la vraie cause est souvent dans la première ligne de la pile qui
   concerne son code, pas la dernière).
2. **Localiser** : remonter la pile jusqu'au fichier:ligne du projet ; lire le code réel
   (dev_read), chercher les usages (dev_search).
3. **Hypothèses** : 2-3 causes possibles classées par probabilité ; pour chacune, le test
   le plus rapide qui la confirme ou l'élimine (print/log, assertion, cas minimal).
4. **Corriger** : le correctif minimal, en avant/après, avec l'explication du pourquoi.
5. **Vérifier** : relancer (dev_run, avec validation), et proposer un test qui empêchera
   la régression.
6. **Retenir** : en une phrase, la leçon (ex. « toujours fermer le curseur JDBC »).
Ne propose jamais de « réécrire tout le fichier » quand une modification ciblée suffit.
