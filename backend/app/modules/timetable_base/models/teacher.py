"""
L'enseignant dans l'emploi du temps (module timetable_base) : ses cours, sa matière et sa salle
préférées, ses limites horaires (tirées de ResourceConstraint) et l'impression de son emploi du
temps. Ajoutés à `Teacher` du module base_school.
"""
from typing import Optional
from sqlalchemy import Integer, ForeignKey
from sqlalchemy.orm import mapped_column, relationship, Session

from backend.app.core.modules import ModelExtension
from backend.app.core.models.base import related_field, constrains
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.core.i18n import N_
from backend.app.modules.timetable_base.models.constraint import HALF_BOARD_EXEMPT_INFO, SITE_CHANGES_PER_DAY_INFO, SITE_CHANGES_PER_WEEK_INFO


class TeacherTimetable(ModelExtension):
    __extends__ = Teacher

    # Suppression : les cours placés qui utilisent ce professeur quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        from backend.app.modules.timetable_base.models.course import Course
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, Course.teachers.any(id=self.id)))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        from backend.app.modules.timetable_base.models.course import Course
        self._check_instance_access(db, "unlink")
        unplace_courses(db, Course.teachers.any(id=self.id))
        return super().delete(db, **kwargs)

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — un seul gabarit mutualisé
    # sur les 7 ressources pouvant être liées à un cours, voir aussi NonTeachingStaff, Classroom,
    # Material, Division, Group, ClassPart.
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_teacher",
        },
    ]

    # Nullable : un prof peut ne déclarer aucune matière préférée, même s'il a des matières
    # enseignées (subject_ids) — cf. _sync_preferred_subject ci-dessous pour le seul cas où ce
    # champ est calculé automatiquement plutôt que saisi librement.
    preferred_subject_id = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=True, info={"after": "school_id", "label": N_("Matière préférée")})
    preferred_classroom_id = mapped_column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True, info={"after": "preferred_subject_id", "label": N_("Salle préférée")})

    courses = relationship("Course", secondary="course_teachers", back_populates="teachers", passive_deletes="all", info={"copy": False, "before": "subject_ids", "label": N_("Cours")})
    preferred_subject = relationship("Subject", foreign_keys=[preferred_subject_id], info={"after": None})
    preferred_classroom = relationship("Classroom", foreign_keys=[preferred_classroom_id], info={"after": None})

    @constrains("subject_ids", "preferred_subject_id")
    def _sync_preferred_subject(self, db: Session):
        """
        S'il n'y a qu'une seule matière enseignée, la matière préférée est nécessairement
        celle-là — champ calculé et stocké dans ce cas précis (pattern déjà utilisé ailleurs,
        ex: ServiceRepartition.name), pas une simple validation qui rejetterait la sauvegarde :
        avec un seul choix possible, il n'y a rien à demander explicitement à l'utilisateur.
        Dans tous les autres cas (0 ou plusieurs matières enseignées), preferred_subject_id reste
        un champ librement éditable.
        """
        if len(self.subjects) == 1:
            self.preferred_subject_id = self.subjects[0].id

    # Limites horaires, tirées de la ligne ResourceConstraint de l'enseignant (style Odoo).
    max_hours_per_day = related_field("constraint_record", "max_hours_per_day", info={"before": "display_name", "label": N_("Max Heures par Jour"), "min": 0, "max": 12, "step": "0.5"})
    max_hours_per_am = related_field("constraint_record", "max_hours_per_am", info={"after": "max_hours_per_day", "label": N_("Max Heures par Matinée"), "min": 0, "max": 8, "step": "0.5"})
    max_hours_per_pm = related_field("constraint_record", "max_hours_per_pm", info={"after": "max_hours_per_am", "label": N_("Max Heures par Après-midi"), "min": 0, "max": 8, "step": "0.5"})
    max_presence_days_per_week = related_field("constraint_record", "max_presence_days_per_week", info={"after": "max_hours_per_pm", "label": N_("Max Jours Présence par Semaine"), "min": 0, "max": 6})
    max_presence_hours_per_day = related_field("constraint_record", "max_presence_hours_per_day", info={"after": "max_presence_days_per_week", "label": N_("Max Heures Présence par Jour"), "min": 0, "max": 12, "step": "0.5"})
    late_start_days_per_week = related_field("constraint_record", "late_start_days_per_week", info={"after": "max_presence_hours_per_day", "label": N_("Jours de démarrage tardif par Semaine"), "min": 0, "max": 6})
    late_start_time = related_field("constraint_record", "late_start_time", info={"after": "late_start_days_per_week", "label": N_("Heure de démarrage au plus tôt"), "type": "time", "placeholder": N_("ex: 08h30")})
    early_end_days_per_week = related_field("constraint_record", "early_end_days_per_week", info={"after": "late_start_time", "label": N_("Jours de fin précoce par Semaine"), "min": 0, "max": 6})
    early_end_time = related_field("constraint_record", "early_end_time", info={"after": "early_end_days_per_week", "label": N_("Heure de fin au plus tard"), "type": "time", "placeholder": N_("ex: 16h30")})
    min_free_days_per_week = related_field("constraint_record", "min_free_days_per_week", info={"after": "early_end_time", "label": N_("Jours libres minimum par Semaine"), "min": 0, "max": 6})
    min_free_half_days_per_week = related_field("constraint_record", "min_free_half_days_per_week", info={"after": "min_free_days_per_week", "label": N_("Demi-jours libres minimum par Semaine"), "min": 0, "max": 12})
    max_worked_am_per_week = related_field("constraint_record", "max_worked_am_per_week", info={"after": "min_free_half_days_per_week", "label": N_("Max Matinées travaillées par Semaine"), "min": 0, "max": 6})
    max_worked_pm_per_week = related_field("constraint_record", "max_worked_pm_per_week", info={"after": "max_worked_am_per_week", "label": N_("Max Après-midis travaillées par Semaine"), "min": 0, "max": 6})
    only_one_half_day_per_day = related_field("constraint_record", "only_one_half_day_per_day", default=False, info={"after": "max_worked_pm_per_week", "label": N_("Ne travailler qu'une demi-journée par jour")})
    max_gap_hours_per_week = related_field("constraint_record", "max_gap_hours_per_week", default=2, info={"after": "only_one_half_day_per_day", "label": N_("Max heures creuses (trous) par Semaine"), "min": 0, "max": 20})
    half_board_exempt = related_field("constraint_record", "half_board_exempt", default=False, info={"after": "max_gap_hours_per_week", **HALF_BOARD_EXEMPT_INFO})
    max_site_changes_per_day = related_field("constraint_record", "max_site_changes_per_day", info={"after": "half_board_exempt", **SITE_CHANGES_PER_DAY_INFO})
    max_site_changes_per_week = related_field("constraint_record", "max_site_changes_per_week", info={"after": "max_site_changes_per_day", **SITE_CHANGES_PER_WEEK_INFO})

    @property
    def constraint_record(self) -> Optional["ResourceConstraint"]:
        from sqlalchemy.orm import object_session
        session = object_session(self)
        if not session or not self.id:
            return None
        
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        return session.query(ResourceConstraint).filter(
            ResourceConstraint.resource_type == 'Teacher',
            ResourceConstraint.resource_id == self.id
        ).first()

    def _ensure_constraint_record(self):
        """
        Méthode appelée automatiquement par le CRUDMixin parent pour
        garantir l'existence de la contrainte liée.
        """
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        from sqlalchemy.orm import object_session
        session = object_session(self)
        if not session:
            return None
            
        constraint = session.query(ResourceConstraint).filter(
            ResourceConstraint.resource_type == 'Teacher',
            ResourceConstraint.resource_id == self.id
        ).first()
        if not constraint:
            constraint = ResourceConstraint(
                resource_type='Teacher',
                resource_id=self.id
            )
            constraint._via_crud_mixin_create = True
            session.add(constraint)
        return constraint

