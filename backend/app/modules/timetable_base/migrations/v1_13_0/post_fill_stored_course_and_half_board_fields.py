"""
Salles à attribuer d'un cours (`courses.unassigned_classroom_count`) et conformité d'un service de
demi-pension à la grille (`half_board_services.is_conform`) devenues des champs calculés STOCKÉS
(core/models/stored.py, architecture.md § 5.I ; décision du 2026-12-30) : filtrables au serveur,
pour les points à traiter du tableau de bord.

La mise à niveau crée d'elle-même les colonnes avant ce script (core/modules/schema.py), à zéro et
à faux ; ce script calcule leur valeur pour toutes les lignes, sans règle de lecture (mode
système). Un second passage ne réécrit rien.
"""
from backend.app.core.models.stored import recompute_stored_fields


def migrate(db, installed_version):
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.half_board import HalfBoardService

    recompute_stored_fields(db, [Course, HalfBoardService])
