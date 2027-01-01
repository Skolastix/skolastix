from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient


class CourseTeacherWeighting(Base):
    """
    Pondération d'un enseignant **sur un cours précis**, quand elle diffère de celle du cours.

    Pourquoi ce niveau existe, et pourquoi il est facultatif : quand un cours réunit plusieurs
    professeurs, chacun peut relever d'une pondération différente.

    La pondération est en effet une propriété du **statut de l'enseignant**, pas du cours : deux
    professeurs sur la même heure de co-enseignement peuvent légitimement être pondérés 1,1 et 1
    selon leur situation au regard de la première chaire (décret n°2014-940). `Course.
    weighting_coefficient_id` reste donc la valeur normale, et cette table ne porte que les
    **exceptions** — un cours simple à un seul professeur n'y a aucune ligne.

    Table d'exception plutôt que colonne sur `course_teachers` : la table d'association est un
    `Table()` nu, écrit par le mécanisme générique des collections `_ids` du CRUDMixin ; y ajouter
    une colonne métier obligerait à sortir `teacher_ids` de ce mécanisme pour toute écriture de
    cours. Une entité à part laisse `teacher_ids` intact et rend la pondération éditable comme
    n'importe quelle relation possédée.

    > STS-web, lui, **n'accepte qu'une seule pondération par service**. C'est l'audit d'export qui
    > signale l'hétérogénéité (voir sts_audit.py) plutôt que de choisir en silence laquelle
    > l'emporte.
    """
    __tablename__ = "course_teacher_weightings"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("teacher", "course", "weighting_coefficient_ref")
    # Jamais dupliqué seul (architecture.md § 15.AM) : l'unicité porte sur le couple cours/intervenant (recopiée avec son cours).
    __copyable__ = False
    _unique = [
        ("uq_course_teacher_weighting", ("course_id", "teacher_id"),
         N_("Cet intervenant a déjà une pondération pour ce cours.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Cours")})
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Enseignant"), "widget": "many2one_avatar"})
    # Même pointeur que Course.weighting_coefficient_id (voir sa docstring) : défaut id=1 = 1.0,
    # ondelete=RESTRICT.
    weighting_coefficient_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_weighting_coefficients.id", ondelete="RESTRICT"), nullable=False, default=1, server_default="1", info={"label": N_("Pondération"), "resource": "ref_weighting_coefficients"})

    # Relations de navigation
    course: Mapped[Optional["Course"]] = relationship("Course", back_populates="teacher_weightings")
    teacher: Mapped[Optional["Teacher"]] = relationship("Teacher")
    # Nommée _ref, pas weighting_coefficient : voir Course.weighting_coefficient_ref.
    weighting_coefficient_ref: Mapped[Optional["RefWeightingCoefficient"]] = relationship("RefWeightingCoefficient")

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : « Prof Dupont — Maths 6A (pondération 1,1) »."""
        parts = " — ".join(p for p in (self.teacher.display_name if self.teacher else "", self.course.display_name if self.course else "") if p)
        coefficient = self.weighting_coefficient_ref.display_name if self.weighting_coefficient_ref else ""
        if parts and coefficient:
            return _("{name} (pondération {coefficient})", name=parts, coefficient=coefficient)
        return parts or str(self.id or "")

    @constrains("teacher_id", "course_id")
    def _check_teacher_is_on_course(self, db: Session):
        """
        Pondérer un enseignant qui n'intervient pas sur ce cours n'aurait aucun sens, et la ligne
        deviendrait invisible : `Course.weighting_for` ne la lirait jamais.
        """
        if not self.course_id or not self.teacher_id:
            return
        from backend.app.modules.timetable_base.models.course import Course
        course = db.get(Course, self.course_id)
        if course and self.teacher_id not in {t.id for t in course.teachers}:
            raise ValueError(
                _("Impossible de pondérer un enseignant qui n'intervient pas sur ce cours : "
                "ajoutez-le d'abord aux enseignants du cours.")
            )
