"""
Poids pédagogique, cours et contraintes 2 à 2 d'une matière (module timetable_base), ajoutés à
`Subject` du module base_school.
"""
from typing import TYPE_CHECKING

from sqlalchemy import Float, or_, select
from sqlalchemy.orm import mapped_column, object_session, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import exposed
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.subject import Subject

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SubjectExtension = Subject
else:
    _SubjectExtension = ModelExtension


class SubjectTimetable(_SubjectExtension):
    __extends__ = Subject

    # server_default : une colonne ajoutée par un module doit pouvoir être remplie sans lui (règle 1 de
    # core/modules/extension.py) — même valeur que le défaut applicatif.
    pedagogic_weight = mapped_column(Float, nullable=False, default=1.0, server_default="1.0", info={"after": "is_specialty", "label": N_("Poids Pédagogique"), "min": 0.1, "max": 10.0, "step": "0.1"})

    courses = relationship("Course", back_populates="subject_relation", passive_deletes="all", info={"after": "mef_service_ids", "label": N_("Cours")})

    @exposed(info={
        "after": "display_name", "label": N_("Contraintes 2 à 2"), "readOnly": True,
        "resource": "subject_to_subject_constraints", "type": "multiselect",
    })
    @property
    def subject_constraint_ids(self) -> list:
        """
        Contraintes 2 à 2 où la matière figure, en A ou en B — calculé, jamais stocké : une
        contrainte porte sur un COUPLE de matières, elle n'appartient à aucune des deux et se gère
        dans son propre écran (« Contraintes 2 à 2 »). Ce champ ne sert qu'à l'afficher depuis la
        fiche de la matière, en lecture seule. Requête ORM ordinaire : les règles de lecture de
        l'utilisateur s'y appliquent (il ne voit que les contraintes qu'il peut lire).
        """
        session = object_session(self)
        if session is None or self.id is None:
            return []
        from backend.app.modules.timetable_base.models.constraint import SubjectToSubjectConstraint as Constraint

        return list(session.scalars(
            select(Constraint.id)
            .where(or_(Constraint.target_subject_a_id == self.id, Constraint.target_subject_b_id == self.id))
            .order_by(Constraint.id)
        ))
