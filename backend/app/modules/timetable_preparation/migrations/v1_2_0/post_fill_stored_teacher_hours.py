"""
Heures des enseignants devenues des champs calculés STOCKÉS (core/models/stored.py,
architecture.md § 5.I ; décision du 2026-12-30) : les neuf durées de `teachers` (heures dans sa
discipline, ARE, ARA, missions, heures données à un autre établissement, heures enseignées brutes et
pondérées, HSA / sous-service), triables et filtrables au serveur (points à traiter « enseignants en
sous-service / sur-service » du tableau de bord).

La mise à niveau crée d'elle-même les colonnes avant ce script (core/modules/schema.py), à zéro ; ce
script calcule leur valeur pour tous les enseignants, sans règle de lecture (mode système). Un
second passage ne réécrit rien.
"""
from backend.app.core.models.stored import recompute_stored_fields


def migrate(db, installed_version):
    from backend.app.modules.base_school.models.teacher import Teacher

    recompute_stored_fields(db, [Teacher])
