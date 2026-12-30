"""
Suppression d'une ressource utilisée par des cours placés (audit d'architecture du 2026-12-29,
SEP-4 ; architecture.md § 15.AJ, « Suppression avec impact »).

Supprimer un professeur, un personnel non enseignant, une salle, une classe ou un groupe retire de
la grille les cours placés qui l'utilisent : ils redeviennent « non planifiés » et perdent leurs
salles (la place avait été trouvée avec cette ressource). La règle vit dans le `delete()` de chacun
de ces modèles (extensions de ce module), dans la même transaction que la suppression : elle
s'applique à toute suppression, par l'interface, l'API ou le code, et une suppression refusée ne
laisse aucun cours retiré. Avant, l'interface appelait `simulate-change` puis `apply-change`, puis
le `DELETE` générique : deux transactions, et un `DELETE` direct n'appliquait pas la règle.

L'impact est annoncé par `delete_confirmations()` (mécanisme générique de confirmation, réponse 409
`confirmation_required`, voir `generic.py::require_delete_confirmation`).
"""
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.i18n import _, ngettext


def _placed(course_filter: Any):
    from backend.app.modules.timetable_base.models.course import Course

    return select(Course).where(course_filter, Course.timeslot_id.is_not(None))


def unplace_confirmation(db: Session, record: Any, course_filter: Any) -> Optional[dict]:
    """
    Cours placés que la suppression retirera de la grille, à confirmer. Seuls les cours que
    l'utilisateur peut lire sont nommés ; les autres sont seulement comptés (sans quoi la boîte
    révélerait leur matière, leurs professeurs et leurs classes).
    """
    from backend.app.core.system_mode import sudo
    from backend.app.modules.timetable_base.models.course import Course

    visible = db.scalars(
        Course._apply_access_read_filter(db, _placed(course_filter)).order_by(Course.timeslot_id, Course.id)
    ).unique().all()
    with sudo(db) as sdb:  # mode système délibéré : compter, sans les nommer, les cours que l'utilisateur ne voit pas
        total = sdb.scalar(select(func.count()).select_from(_placed(course_filter).subquery())) or 0
    if not total:
        return None
    items = [
        {
            "key": f"course:{course.id}",
            "label": course.display_name,
            "detail": course.timeslot.display_name if course.timeslot else "",
            "choices": [],
        }
        for course in visible
    ]
    hidden = total - len(visible)
    if hidden > 0:
        items.append({
            "key": f"hidden_courses:{record.__tablename__}:{record.id}",
            "label": ngettext("{count} autre cours placé, que vous n'avez pas le droit de voir", "{count} autres cours placés, que vous n'avez pas le droit de voir", hidden, count=hidden),
            "choices": [],
        })
    return {
        "title": _("Cours retirés de la grille"),
        "message": _("Ces cours placés utilisent ce que vous supprimez : ils seront retirés de la grille (non planifiés) et perdront leurs salles. Cette opération est irréversible."),
        "items": items,
        "confirmLabel": _("Supprimer et retirer de la grille"),
        "danger": True,
    }


def unplace_courses(db: Session, course_filter: Any) -> int:
    """
    Retire de la grille les cours placés qui utilisent la ressource supprimée — avant sa
    suppression, sans quoi le lien qui permet de les trouver aurait disparu. En mode système, comme
    une cascade (`CRUDMixin.delete`) : la règle s'applique aussi aux cours que l'utilisateur ne voit
    pas ou ne peut pas modifier, puisqu'il a le droit de supprimer la ressource.
    """
    from backend.app.core.system_mode import sudo

    count = 0
    with sudo(db) as sdb:  # mode système délibéré : conséquence de la suppression, comme une cascade
        for course in sdb.scalars(_placed(course_filter)).unique().all():
            course.update(sdb, {"timeslot_id": None, "classroom_requirement_ids": []})
            count += 1
    return count
