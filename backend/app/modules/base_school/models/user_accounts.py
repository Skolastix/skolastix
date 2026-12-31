"""
Comptes et personnes (bloc provisoire ; base_school au lot 8) : l'objet-personne rattaché à un compte
`User` (enseignant, personnel, élève, responsable) et les valeurs magiques correspondantes des
domaines de droits (`user.teacher.id`…). Le socle ne connaît ni ces personnes ni ces valeurs.
"""
from typing import TYPE_CHECKING

from sqlalchemy.orm import relationship

from backend.app.core.access_control import register_magic_value
from backend.app.core.models.user import User
from backend.app.core.modules import ModelExtension

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _UserExtension = User
else:
    _UserExtension = ModelExtension


class UserPersons(_UserExtension):
    __extends__ = User

    # Réciproques de HasUserAccount.user (voir plus bas) — accès direct "quel Teacher/Student/...
    # correspond à ce User", utilisé notamment par les valeurs magiques de domaine (voir
    # core/access_control.py, ex: "user.teacher.id"). uselist=False : au plus un objet-personne par
    # User (garanti par HasUserAccount._check_user_not_already_linked).
    # foreign_keys explicite sur les quatre : voir identity_providers ci-dessus (champs d'audit).
    teacher = relationship("Teacher", back_populates="user", uselist=False, viewonly=True, foreign_keys="Teacher.user_id", info={"after": None})
    non_teaching_staff = relationship("NonTeachingStaff", back_populates="user", uselist=False, viewonly=True, foreign_keys="NonTeachingStaff.user_id", info={"after": None})
    student = relationship("Student", back_populates="user", uselist=False, viewonly=True, foreign_keys="Student.user_id", info={"after": None})
    parent = relationship("Parent", back_populates="user", uselist=False, viewonly=True, foreign_keys="Parent.user_id", info={"after": None})


for _person in ("teacher", "student", "non_teaching_staff", "parent"):
    register_magic_value(
        f"user.{_person}.id",
        lambda user, _person=_person: getattr(user, _person).id if getattr(user, _person, None) else None,
    )
