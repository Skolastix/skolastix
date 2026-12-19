---
name: expliquer_cours_non_place
description: Expliquer pourquoi un cours n'est pas placé, ou pourquoi il ne peut pas aller sur un créneau donné.
---
1. Identifier le cours (get_record sur "courses") : classes ou groupes, enseignants, durée, alternance (week_type), salles requises, matériels. Si la question vise « les cours non placés » d'une classe, les lister d'abord (search_records, domaine [["status", "=", "UNPLACED"]]) et traiter chacun.
2. Appeler explain_placement : c'est la seule source de la cause. Ne jamais déduire une cause sans ce résultat.
3. Regrouper les créneaux par contrainte bloquante (blocking_constraints) et citer les trois causes les plus fréquentes, avec le nombre de créneaux concernés : enseignant déjà occupé, classe ou groupe déjà occupé, salle requise indisponible, indisponibilité déclarée, récréation…
4. Si aucun créneau n'est possible (possible = 0), chercher ce qui ferme tout : indisponibilités des enseignants (search_records sur "resource_constraints"), salle requise unique et saturée, durée incompatible avec les ouvertures de la grille.
5. Distinguer ce qui empêche (contrainte dure) de ce qui pénalise seulement (préférence, niveau medium).
6. Terminer par un lien vers la grille, où l'aide au placement montre les mêmes créneaux ; si une indisponibilité est en cause, aussi vers les vœux de l'enseignant.

Pièges : un cours composé se place par ses parties ; un cours épinglé ne bouge pas ; une alternance A/B laisse libres des créneaux qui semblent occupés.
