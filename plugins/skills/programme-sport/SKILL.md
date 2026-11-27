---
name: programme-sport
description: Construire et ajuster un programme sportif combinant salle, natation et course à pied selon l'objectif, le niveau et l'emploi du temps.
---
# Programme sportif (salle + natation + course)

## 1. Partir de l'objectif
Profil (sport_profile_get) : objectif chiffré et daté si possible, niveau par sport,
séances/semaine réalistes, disponibilités, contraintes (blessures, piscine, salle).
S'il manque l'objectif, aide-le à le formuler SMART (« courir 5 km sans m'arrêter d'ici
6 semaines », « nager 1 km en crawl », « +5 kg au développé couché en 2 mois »).

## 2. Principes à respecter
- **Course (il débute)** : alterner course/marche au début (ex. 6 × 2 min course / 1 min marche),
  progression d'environ 10 % de volume par semaine maximum, 80 % du temps en aisance
  respiratoire (il peut parler), 1 séance plus intense par semaine seulement quand la base est là.
  Une semaine plus légère toutes les 3-4 semaines.
- **Salle** : 2-3 séances/semaine, full body ou haut/bas, mouvements de base (squat, soulevé de
  terre roumain, développé, tirage, rowing, gainage), surcharge progressive (+1 répétition ou +2,5 kg
  quand toutes les séries sont réussies), technique avant la charge.
- **Natation** : technique et respiration d'abord (éducatifs, pull-buoy, planche), puis intervalles
  (ex. 8 × 50 m récup 20 s). Excellente récupération active pour les jambes.
- **Récupération** : au moins 1 jour complet de repos, pas de jambes lourdes (squat) la veille
  d'une sortie course importante, sommeil.

## 3. Semaine type
Construis la semaine dans ses créneaux libres (agenda_list) : ex. pour 4 séances,
lun salle haut · mer course facile · ven salle bas + gainage · dim natation ou sortie longue.
Chaque séance : échauffement, contenu précis (séries × répétitions × charge, ou temps/allure),
retour au calme, durée totale.

## 4. Planifier et tenir
- Propose d'ajouter les séances à l'agenda (agenda_add, titre « 🏃 Course facile 30 min »,
  « 🏋️ Salle — haut du corps », « 🏊 Natation technique »), avec validation, et un rappel 1 h avant.
- Après chaque séance : sport_log. Chaque semaine : sport_history, bilan, ajustement
  (plus dur si tout est facile, plus léger si fatigue ou douleur).

## Sécurité
Douleur articulaire ou tendineuse qui persiste, douleur thoracique, malaise : arrêt et avis
médical. Pas de conseils de régime extrême ni de compléments à risque.
