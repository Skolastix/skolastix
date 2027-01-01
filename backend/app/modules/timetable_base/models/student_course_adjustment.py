"""
Lignes d'emploi du temps aménagé d'un élève (spec.md, « Élèves détachés et aménagements d'emploi
du temps ») : un élève **détaché** dans un cours qui ne vise ni sa classe, ni ses parties de classe,
ni ses groupes, ou un cours de sa classe **non suivi**.

Les lignes appartiennent à l'élève : une seule liste par élève, quel que soit le nombre de ses
dispositifs. Le projet d'accompagnement (`StudentAccompanimentProject`) n'en est que le motif,
facultatif ; quand il est renseigné et que la ligne n'a pas de dates, elle prend celles du projet
(`effective_begin_date`/`effective_end_date`).

Le calcul de ce que l'élève suit réellement (règle de priorité, plage commune) est dans
`student_timetable.py`.
"""
import enum
from datetime import date
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Date, Enum, ForeignKey, Integer
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, exposed
from backend.app.core.richtext import RichText

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.student import Student, StudentAccompanimentProject
    from backend.app.modules.timetable_base.models.course import Course


class StudentCourseAdjustmentMode(str, enum.Enum):
    DETACHED = "DETACHED"
    NOT_FOLLOWED = "NOT_FOLLOWED"


def periods_overlap(begin_a: Optional[date], end_a: Optional[date], begin_b: Optional[date], end_b: Optional[date]) -> bool:
    """Deux périodes aux bornes facultatives (None = ouverte) ont-elles au moins un jour commun ?"""
    if begin_a and end_b and end_b < begin_a:
        return False
    if begin_b and end_a and end_a < begin_b:
        return False
    return True


def is_active_on(begin: Optional[date], end: Optional[date], on_date: date) -> bool:
    return (begin is None or begin <= on_date) and (end is None or on_date <= end)


class StudentCourseAdjustment(Base):
    __tablename__ = "student_course_adjustments"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("student", "course")
    # Jamais dupliqué seul (architecture.md § 15.AM) : deux lignes d'un élève sur un même cours ne se recouvrent pas.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True, info={"label": N_("Élève"), "widget": "many2one_avatar"})
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True, info={"label": N_("Cours")})
    mode: Mapped[StudentCourseAdjustmentMode] = mapped_column(
        Enum(StudentCourseAdjustmentMode, name="student_course_adjustment_mode_enum"), nullable=False,
        default=StudentCourseAdjustmentMode.DETACHED,
        info={
            "label": N_("Mode"), "type": "select",
            "help": N_("Détaché : l'élève suit ce cours, qui remplace ceux de sa classe sur la plage commune. Non suivi : il ne suit pas ce cours de sa classe, et rien ne le remplace."),
            "options": [
                {"value": "DETACHED", "label": N_("Détaché")},
                {"value": "NOT_FOLLOWED", "label": N_("Non suivi")},
            ],
        },
    )
    # RESTRICT : supprimer un projet ne doit pas faire disparaître en silence l'emploi du temps
    # aménagé qu'il justifie ; on détache ou on supprime d'abord ses lignes.
    accompaniment_project_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("student_accompaniment_projects.id", ondelete="RESTRICT"), nullable=True, index=True,
        info={"label": N_("Dispositif"), "help": N_("Facultatif. Sans dates propres, la ligne suit celles du projet.")},
    )
    begin_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de début"), "help": N_("Vide : celle du projet. Obligatoire sans projet.")})
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de fin"), "help": N_("Vide : celle du projet, ou sans fin.")})
    # Texte mis en forme (RichText, migration 1.11.0 ; texte long depuis 1.10.0).
    comment: Mapped[Optional[str]] = mapped_column(RichText, nullable=True, info={"label": N_("Commentaire")})

    student: Mapped["Student"] = relationship("Student", foreign_keys=[student_id])
    course: Mapped["Course"] = relationship("Course", foreign_keys=[course_id], back_populates="student_adjustments")
    accompaniment_project: Mapped[Optional["StudentAccompanimentProject"]] = relationship("StudentAccompanimentProject", foreign_keys=[accompaniment_project_id], back_populates="course_adjustments")

    # --- Dates effectives -------------------------------------------------------------------

    @exposed(info={"label": N_("Début effectif"), "type": "date", "readOnly": True})
    @property
    def effective_begin_date(self) -> Optional[date]:
        if self.begin_date is not None:
            return self.begin_date
        return self.accompaniment_project.start_date if self.accompaniment_project else None

    @exposed(info={"label": N_("Fin effective"), "type": "date", "readOnly": True})
    @property
    def effective_end_date(self) -> Optional[date]:
        if self.end_date is not None:
            return self.end_date
        return self.accompaniment_project.end_date if self.accompaniment_project else None

    def is_active_on(self, on_date: date) -> bool:
        return is_active_on(self.effective_begin_date, self.effective_end_date, on_date)

    @exposed(info={
        "label": N_("État"), "type": "select", "readOnly": True,
        "options": [
            {"value": "current", "label": N_("En cours")},
            {"value": "upcoming", "label": N_("À venir")},
            {"value": "past", "label": N_("Passé")},
        ],
    })
    @property
    def state(self) -> str:
        today = date.today()
        begin, end = self.effective_begin_date, self.effective_end_date
        if begin is not None and today < begin:
            return "upcoming"
        if end is not None and end < today:
            return "past"
        return "current"

    @property
    def display_name(self) -> str:
        student = self.student.display_name if self.student else "?"
        course = self.course.display_name if self.course else "?"
        return f"{student} — {course}"

    # --- Création depuis la fiche du projet ---------------------------------------------------

    @classmethod
    def create(cls, db: Session, vals: dict):
        # Une ligne ajoutée depuis la fiche d'un projet n'a que le projet : l'élève est le sien.
        if not vals.get("student_id") and vals.get("accompaniment_project_id"):
            from backend.app.modules.base_school.models.student import StudentAccompanimentProject
            project = db.get(StudentAccompanimentProject, vals["accompaniment_project_id"])
            if project is not None:
                vals = {**vals, "student_id": project.student_id}
        return super().create(db, vals)

    # --- Rattachement après coup à un projet (spec.md, § « Dates qui suivent le projet ») ----

    def _project_with_same_dates(self, vals: dict):
        """Projet nouvellement rattaché dont les dates sont exactement celles de la ligne : on
        propose de vider les dates de la ligne pour qu'elle suive le projet."""
        from backend.app.modules.base_school.models.dated_periods import coerce_date
        from backend.app.modules.base_school.models.student import StudentAccompanimentProject
        project_id = vals.get("accompaniment_project_id")
        if not project_id or project_id == self.accompaniment_project_id:
            return None
        begin = coerce_date(vals["begin_date"]) if "begin_date" in vals else self.begin_date
        end = coerce_date(vals["end_date"]) if "end_date" in vals else self.end_date
        from sqlalchemy.orm import object_session
        session = object_session(self)
        # Appelée pour une ligne enregistrée, à sa mise à jour (`save_confirmations`, `update`).
        assert session is not None
        project = session.get(StudentAccompanimentProject, int(project_id))
        if project is None or begin is None or (begin, end) != (project.start_date, project.end_date):
            return None
        return project

    def save_confirmations(self, db: Session, vals: dict):
        if self._project_with_same_dates(vals) is None:
            return None
        return {
            "title": _("Rattachement au projet"),
            "message": _("Les dates de cette ligne sont celles du projet."),
            "items": [{
                "key": "follow",
                "label": self.display_name,
                "detail": _("Vider ses dates pour qu'elle suive le projet ?"),
                "choices": [
                    {"value": "follow", "label": _("Suivre les dates du projet")},
                    {"value": "keep", "label": _("Garder ses dates")},
                ],
                "default": "follow",
            }],
        }

    def update(self, db: Session, vals: dict):
        answers = getattr(self, "_save_confirmation_answers", None) or {}
        if answers.get("follow") == "follow" and self._project_with_same_dates(vals) is not None:
            vals = {**vals, "begin_date": None, "end_date": None}
        return super().update(db, vals)

    # --- Règles de cohérence --------------------------------------------------------------------

    @constrains()
    def _check_dates(self, db: Session):
        if self.begin_date is None and self.accompaniment_project_id is None:
            raise ValueError(_("La date de début est obligatoire pour une ligne sans dispositif."))
        begin, end = self.effective_begin_date, self.effective_end_date
        if begin and end and end < begin:
            raise ValueError(_("La date de fin doit être postérieure ou égale à la date de début."))

    @constrains("accompaniment_project_id", "student_id", "begin_date", "end_date")
    def _check_project(self, db: Session):
        project = self.accompaniment_project
        if project is None:
            return
        if project.student_id != self.student_id:
            raise ValueError(_("Le dispositif choisi est un projet d'un autre élève."))
        if not (project.project_type and project.project_type.has_timetable_adjustment):
            raise ValueError(_("Ce dispositif ne porte pas d'emploi du temps aménagé (case « Porte un emploi du temps aménagé » de sa nomenclature)."))
        if self.begin_date and project.start_date and self.begin_date < project.start_date:
            raise ValueError(_("La ligne commence avant le projet d'accompagnement ({value}).", value=project.start_date.strftime("%d/%m/%Y")))
        if self.end_date and project.end_date and self.end_date > project.end_date:
            raise ValueError(_("La ligne finit après le projet d'accompagnement ({value}).", value=project.end_date.strftime("%d/%m/%Y")))

    @constrains("course_id", "student_id", "mode")
    def _check_mode(self, db: Session):
        from backend.app.modules.timetable_base.models.student_timetable import follows_structurally
        course, student = self.course, self.student
        if course is None or student is None:
            return
        if course.is_composed:
            raise ValueError(_("Choisissez un cours réel (simple ou enfant), pas un cours composé."))
        structural = follows_structurally(student, course)
        if self.mode == StudentCourseAdjustmentMode.DETACHED and structural:
            raise ValueError(_("{name} suit déjà ce cours avec sa classe : il n'y a pas à l'y détacher.", name=student.display_name))
        if self.mode == StudentCourseAdjustmentMode.NOT_FOLLOWED and not structural:
            raise ValueError(_("{name} ne suit pas ce cours avec sa classe : il ne peut pas être « non suivi ».", name=student.display_name))

    @constrains("course_id", "student_id", "begin_date", "end_date", "accompaniment_project_id")
    def _check_no_overlapping_line(self, db: Session):
        others = db.query(StudentCourseAdjustment).filter(
            StudentCourseAdjustment.student_id == self.student_id,
            StudentCourseAdjustment.course_id == self.course_id,
            StudentCourseAdjustment.id != (self.id or 0),
        ).all()
        for other in others:
            if periods_overlap(self.effective_begin_date, self.effective_end_date, other.effective_begin_date, other.effective_end_date):
                raise ValueError(_("{name} a déjà une ligne sur ce cours pour une période qui recouvre celle-ci.", name=self.student.display_name if self.student else "?"))

    @constrains("course_id", "student_id", "mode", "begin_date", "end_date", "accompaniment_project_id")
    def _check_detached_conflicts(self, db: Session):
        """Un élève détaché ne peut pas être dans deux cours qui se chevauchent (ressource comme une
        autre) : même contrôle qu'au placement d'un cours (Course._collect_detached_student_conflicts),
        vu depuis la ligne qu'on ajoute ou modifie."""
        if self.mode != StudentCourseAdjustmentMode.DETACHED or self.course is None:
            return
        get_conflict_query = self.course.placed_conflict_query(db)
        if get_conflict_query is None:
            return
        from backend.app.modules.timetable_base.models.course import Course

        others = db.query(StudentCourseAdjustment).filter(
            StudentCourseAdjustment.student_id == self.student_id,
            StudentCourseAdjustment.mode == StudentCourseAdjustmentMode.DETACHED,
            StudentCourseAdjustment.course_id != self.course_id,
            StudentCourseAdjustment.id != (self.id or 0),
        ).all()
        candidate_ids = [
            other.course_id for other in others
            if periods_overlap(self.effective_begin_date, self.effective_end_date, other.effective_begin_date, other.effective_end_date)
        ]
        if candidate_ids and get_conflict_query(Course.id.in_(candidate_ids)).first() is not None:
            raise ValueError(_("Conflit : l'élève détaché {name} est déjà dans un autre cours sur ce créneau (chevauchement)", name=self.student.display_name if self.student else "?"))
