"""
Parties de classe et groupes dans l'emploi du temps (module timetable_base) : leurs cours,
l'impression de leur emploi du temps, et la protection d'une partie de classe utilisée par un
cours (suppression refusée, pas de nettoyage automatique). Ajoutés à `ClassPart` et `Group` du
module base_school.
"""
from sqlalchemy.orm import relationship, Session

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.group import ClassPart, Group
from backend.app.core.i18n import _, N_, ngettext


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


class ClassPartTimetable(ModelExtension):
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


class GroupTimetable(ModelExtension):
    __extends__ = Group

    # Suppression : les cours placés qui utilisent ce groupe quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        from backend.app.modules.timetable_base.models.course import Course
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, Course.groups.any(id=self.id)))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        from backend.app.modules.timetable_base.models.course import Course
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
