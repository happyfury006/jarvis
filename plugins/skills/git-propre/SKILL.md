---
name: git-propre
description: Utiliser Git proprement - commits clairs, branches, synchronisation, résolution de conflits et annulation d'erreurs sans rien casser.
---
# Git propre

Rappel de contexte : Julen synchronise ses dépôts entre Mac et PC avec un script (git-sync)
qui commite et pousse automatiquement ses propres dépôts. Prudence avec tout ce qui réécrit
l'historique.

## Commits
- Un commit = un changement cohérent. Message : verbe à l'infinitif ou au présent + quoi + pourquoi
  si utile (« Corrige le calcul de la moyenne quand la liste est vide »).
- `git status` et `git diff --staged` avant de commiter. Jamais de secrets (.env, clés) :
  vérifier le `.gitignore`.

## Branches
- Une branche par fonctionnalité ou TP (`feature/login`, `tp3-exceptions`), fusion quand ça marche.
- Sur un dépôt partagé (école, BDE) : `git pull --rebase` avant de pousser.

## Conflits
1. `git status` montre les fichiers en conflit.
2. Ouvrir chaque fichier, garder la bonne version entre `<<<<<<<`, `=======`, `>>>>>>>`.
3. `git add <fichier>` puis `git rebase --continue` (ou `git commit` pour un merge).
4. En cas de doute : `git rebase --abort` / `git merge --abort` remet tout comme avant.

## Annuler une erreur (du plus sûr au plus risqué)
- Fichier modifié non commité : `git restore <fichier>`.
- Dernier commit pas encore poussé : `git reset --soft HEAD~1` (garde les modifications).
- Commit déjà poussé : `git revert <commit>` (crée un commit inverse, ne réécrit rien) — c'est
  ce qu'on utilise sur un dépôt synchronisé ou partagé.
- Retrouver un état perdu : `git reflog`.
- `git push --force` : jamais sur un dépôt partagé ; sur le sien, seulement en comprenant ce
  qu'on écrase (préférer `--force-with-lease`).

Explique chaque commande avant de la proposer ; les commandes qui modifient l'historique ou
le distant passent par dev_run avec validation de Julen.
