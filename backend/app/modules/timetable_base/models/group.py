"""
Parties de classe et groupes dans l'emploi du temps (module timetable_base) : leurs cours,
l'impression de leur emploi du temps, la protection d'une partie de classe utilisée par un
cours (suppression refusée, pas de nettoyage automatique), et le refus d'un lien entre parties qui
contredit des cours déjà placés. Ajoutés à `ClassPart`, `Group` et `ClassPartLink` du module
base_school.
"""
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session, relationship

from backend.app.core.i18n import N_, ngettext
from backend.app.core.models.base import constrains
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.group import ClassPart, ClassPartLink, Group


def _courses_using(db: Session, class_part: ClassPart, first_only: bool):
    """
    Cours "réels" (Course.is_composed == False) qui utilisent la partie de classe, directement ou via
    un de ses groupes. Un cours composé PARENT peut référencer cette partie de classe en transit
    (cascade de ressources enfant -> parent, voir Course._cascade_resources_to_parent) sans que ce
    soit un usage réel à protéger — seul un cours "réel" (simple ou enfant, jamais un conteneur
    composé) compte.
    """
    from backend.app.modules.timetable_base.models.course import Course

    direct = db.query(Course).filter(Course.class_parts.any(ClassPart.id == class_part.id), Course.is_composed == False)
    group_ids = [g.id for g in class_part.groups]
    via_group = db.query(Course).filter(Course.groups.any(Group.id.in_(group_ids)), Course.is_composed == False) if group_ids else None
    if first_only:
        return [course for course in (direct.first(), via_group.first() if via_group is not None else None) if course]
    return direct.all() + (via_group.all() if via_group is not None else [])


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _ClassPartExtension = ClassPart
else:
    _ClassPartExtension = ModelExtension


class ClassPartTimetable(_ClassPartExtension):
    __extends__ = ClassPart

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — voir Teacher (teacher.py)
    # pour le commentaire complet, même patron mutualisé sur les 7 ressources liées à un cours.
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_class_part",
        },
    ]

    def delete(self, db: Session, **kwargs):
        linked_courses = {c.id: c for c in _courses_using(db, self, first_only=False)}
        if linked_courses:
            names = sorted(c.name or f"Cours #{c.id}" for c in linked_courses.values())
            raise ValueError(
                ngettext("Impossible de supprimer cette partie de classe : elle est rattachée à {count} cours ({value}).", "Impossible de supprimer cette partie de classe : elle est rattachée à {count} cours ({value}).", len(linked_courses), count=len(linked_courses), value=', '.join(names))
            )
        return super().delete(db, **kwargs)

    def _is_in_use(self, db: Session, **kwargs) -> bool:
        return bool(_courses_using(db, self, first_only=True)) or super()._is_in_use(db, **kwargs)


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _GroupExtension = Group
else:
    _GroupExtension = ModelExtension


class GroupTimetable(_GroupExtension):
    __extends__ = Group

    # Suppression : les cours placés qui utilisent ce groupe quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, Course.groups.any(id=self.id)))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        self._check_instance_access(db, "unlink")
        unplace_courses(db, Course.groups.any(id=self.id))
        return super().delete(db, **kwargs)

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — voir Teacher (teacher.py).
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_group",
        },
    ]

    courses = relationship("Course", secondary="course_groups", back_populates="groups", info={"copy": False, "after": "class_part_ids", "label": N_("Cours")})


def placed_overlaps_between(db: Session, part_a_id: int, part_b_id: int) -> list:
    """
    Paires de cours DÉJÀ PLACÉS qui ont lieu en même temps, l'un occupant la partie A sans la B,
    l'autre la B sans la A — ce qu'un lien entre A et B interdirait. Même définition du
    chevauchement que le placement (`Course._conflict_query_builder`) et mêmes parties occupées par
    un cours (`Course._student_class_part_ids`) ; une paire qui partage déjà une classe directe
    (cours de classe entière) relève du conflit de classe, comme au placement.
    """
    from sqlalchemy import or_

    from backend.app.modules.timetable_base.models.course import Course

    ids = (part_a_id, part_b_id)
    placed = db.query(Course).filter(Course.timeslot_id.isnot(None), or_(
        Course.class_parts.any(ClassPart.id.in_(ids)),
        Course.groups.any(Group.class_parts.any(ClassPart.id.in_(ids))),
    )).all()
    parts_of = {course.id: course._student_class_part_ids() for course in placed}
    side_a = [c for c in placed if part_a_id in parts_of[c.id] and part_b_id not in parts_of[c.id]]
    side_b_ids = [c.id for c in placed if part_b_id in parts_of[c.id] and part_a_id not in parts_of[c.id]]
    pairs: list[tuple[Course, Course]] = []
    if not side_b_ids:
        return pairs
    for course in side_a:
        # Cours placés seulement (filtre `timeslot_id` non nul ci-dessus).
        assert course.timeslot is not None
        start = course.timeslot.minutes_from_midnight
        query = course._conflict_query_builder(db, course.timeslot, start, start + course.duration_minutes)
        for other in query(Course.id.in_(side_b_ids)).all():
            if not {d.id for d in course.divisions} & {d.id for d in other.divisions}:
                pairs.append((course, other))
    return pairs


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _ClassPartLinkExtension = ClassPartLink
else:
    _ClassPartLinkExtension = ModelExtension


class ClassPartLinkTimetable(_ClassPartLinkExtension):
    __extends__ = ClassPartLink

    @constrains("class_part_a_id", "class_part_b_id")
    def _check_no_placed_overlap(self, db: Session):
        """
        Un lien saisi à la main est refusé si des cours des deux parties sont déjà placés en même
        temps, comme le placement refuse un chevauchement (principe d'intégrité). Un lien posé par
        l'application (une partie créée, un élève inscrit dans deux parties) n'est pas bloqué : une
        inscription ou un import ne doit pas échouer pour un emploi du temps déjà placé ; le conflit
        est alors signalé par le placement (proposition_pre_rentree.md, plan du lot 5).
        """
        if self.is_system_generated or not (self.class_part_a_id and self.class_part_b_id):
            return
        pairs = placed_overlaps_between(db, self.class_part_a_id, self.class_part_b_id)
        if pairs:
            names = ", ".join(f"{a.display_name} / {b.display_name}" for a, b in pairs[:5])
            raise ValueError(ngettext(
                "Impossible de lier ces parties : {count} paire de cours déjà placés en même temps ({names}).",
                "Impossible de lier ces parties : {count} paires de cours déjà placés en même temps ({names}).",
                len(pairs), count=len(pairs), names=names,
            ))
