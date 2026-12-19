---
name: trouver_salle
description: Trouver une salle pour un cours, ou une salle libre sur un créneau donné.
---
1. Préciser le besoin : cours concerné (effectif de la classe ou du groupe, salle requise, type de salle, matériels) ou critères donnés par l'utilisateur ; jour, heure, durée et semaine (A, B, toutes).
2. find_free_rooms sur ce créneau et cette semaine.
3. Filtrer : capacité au moins égale à l'effectif, type de salle, site (et temps de trajet entre sites si le cours précédent ou suivant est ailleurs, "site_travel_times"), matériels disponibles.
4. Classer : la salle habituelle de la classe ou de l'enseignant d'abord (preferred_classroom_id), puis la plus proche par la capacité.
5. Présenter trois propositions au plus, avec la raison de chacune. Lien vers la liste des salles.

Pièges : une salle libre en semaine A peut être prise en semaine B ; un groupe de salles n'est pas une salle.
