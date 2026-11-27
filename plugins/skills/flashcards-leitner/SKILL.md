---
name: flashcards-leitner
description: Créer de bonnes cartes de révision à partir des cours de Julen et le faire réviser en répétition espacée (méthode Leitner).
---
# Cartes de révision (Leitner)

## Principe
5 boîtes. Une carte réussie monte d'une boîte et revient plus tard (1, 2, 4, 8 puis 16 jours) ;
une carte ratée retourne en boîte 1 (demain). Réviser un peu chaque jour vaut mieux que tout la veille.

## Créer les cartes
1. Pars de SES cours : cours_search sur le chapitre, puis cours_read.
2. Une carte = UNE information, question précise, réponse courte (une ligne ou une formule).
   - Bien : « Complexité de la recherche dans un ABR équilibré ? » → « O(log n) ».
   - Mal : « Explique les arbres binaires de recherche ».
3. Varier : définition, « pourquoi », comparaison (TCP vs UDP), piège classique, petit calcul, trou
   dans du code ou une requête SQL.
4. 10 à 25 cartes par chapitre, paquet = nom de la matière en minuscules. flashcards_add.
5. Annonce combien de cartes ont été créées, et propose une première séance tout de suite.

## Séance de révision
1. flashcards_due (paquet demandé, ou tous) : tu as les questions ET les réponses attendues.
2. Pose UNE question à la fois. N'affiche jamais la réponse avant qu'il ait répondu.
3. Juge sa réponse sur le fond (pas mot pour mot) : réussie si l'essentiel est juste.
   flashcards_answer(id, reussie). Donne la bonne réponse et une phrase d'explication s'il s'est trompé.
4. À la fin : score de la séance, nombre de cartes encore dues, et prochaine séance conseillée.
   À l'oral, reste bref : une question, une correction, la suivante.

## Avant un partiel
flashcards_stats pour voir la maîtrise par matière ; les matières faibles passent en priorité, et le
skill « partiel-blanc » prend le relais 3-4 jours avant l'examen.
