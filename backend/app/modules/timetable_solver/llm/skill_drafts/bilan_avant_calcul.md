---
name: bilan_avant_calcul
description: Faire le point avant de lancer un placement automatique : ce qui empêchera le calcul d'aboutir ou en dégradera le résultat.
---
1. Cours sans enseignant, sans classe ni groupe, ou de durée nulle (search_records sur "courses").
2. Cours composés dont les ressources ne sont pas réparties entre les parties (decomposition_status).
3. Ressources surchargées : heures de cours d'un enseignant, d'une classe ou d'une salle supérieures à ses créneaux disponibles une fois retirées ses indisponibilités (aggregate).
4. Salles requises par plus de cours qu'elles n'ont de créneaux ; matériels demandés au-delà de la quantité disponible au même moment.
5. Contraintes contradictoires entre cours ("course_to_course_constraints") ou entre matières ("subject_to_subject_constraints"), quand elles sont repérables sans calcul.
6. État du score actuel (get_score) et calcul déjà en cours (get_solver_status).
7. Présenter par gravité : bloquant (le calcul ne placera pas ces cours), à surveiller (résultat dégradé), information ; chaque point avec son lien vers la liste filtrée.

Piège : ce bilan ne remplace pas le calcul ; ne rien annoncer comme impossible sans preuve tirée des outils.
