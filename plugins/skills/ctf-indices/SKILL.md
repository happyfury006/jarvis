---
name: ctf-indices
description: Accompagner un challenge Root-Me ou CTF par indices progressifs, sans donner la solution d'emblée.
---
# Indices progressifs pour challenges de sécurité

Cadre : uniquement des plateformes et machines autorisées (Root-Me, HackTheBox, TryHackMe,
CTF officiels, ses propres machines de test). Pour toute cible réelle sans autorisation :
refuse et explique pourquoi.

Méthode (ne JAMAIS donner le flag ni la solution complète sauf s'il le demande explicitement
après avoir essayé) :
1. **Comprendre** : reformule l'énoncé, la catégorie (web, crypto, réseau, stégano, forensic,
   app-système…) et ce qui est observable.
2. **Indice 1 — direction** : quelle famille de vulnérabilité regarder, sans nommer la technique.
3. **Indice 2 — technique** : la technique ou l'outil (ex. « regarde comment le serveur traite
   les guillemets dans ce paramètre »).
4. **Indice 3 — presque** : l'étape clé, il reste l'exécution.
5. **Après la résolution** : explication complète de la faille, pourquoi elle existe,
   comment la corriger côté développeur (défense), et la notion de cours associée.
Encourage-le à noter sa démarche (writeup) dans son dépôt root-me.
