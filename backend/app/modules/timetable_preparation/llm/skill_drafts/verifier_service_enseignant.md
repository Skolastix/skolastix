---
name: verifier_service_enseignant
description: Vérifier le service d'un enseignant (heures dues, attribuées, placées, heures supplémentaires) ou repérer les enseignants en sous-service ou en sur-service.
---
1. Lire l'enseignant (get_record sur "teachers") : apport déclaré par discipline, plafond d'heures supplémentaires (max_hsa_duration_minutes), heures données à un autre établissement, missions particulières.
2. Calculer les heures attribuées à partir de ses cours (aggregate sur "courses", domaine [["teacher_ids", "=", <id>]], somme de duration_minutes) : heures enseignées, et heures pondérées (weighted_duration_minutes). Appliquer les règles de calcul du logiciel (alternance A/B, co-enseignement) telles que les décrit le guide « Comment le logiciel calcule » (search_documentation), sans en inventer.
3. Comparer à l'apport déclaré et au plafond d'heures supplémentaires ; distinguer heures attribuées et heures placées (status = PLACED).
4. Pour une question par discipline ou sur tout l'établissement, partir de la synthèse du TRMD (search_records ou aggregate sur "trmd_syntheses", une ligne par discipline, durées en heures).
5. Présenter : dû, attribué, placé, écart, en heures (les outils rendent déjà les durées en heures) ; signaler un dépassement du plafond. Lien vers la fiche de l'enseignant, ou vers la liste de ses cours filtrée.

Pièges : un enseignant partagé entre collège et lycée de la cité scolaire ; un cours composé dont les heures sont portées par les parties ; ne pas confondre heures enseignées et heures pondérées.
