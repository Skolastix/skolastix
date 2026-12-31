"""
Le groupe « Assistant » est attribué par défaut à tous les utilisateurs de la base (voir
specs/archive/reflexion_integration_llm.md §6.B) : un compte créé y entre d'office ; l'administrateur peut l'en
retirer ensuite. Les comptes déjà là à l'installation du module y sont ajoutés par hooks.py.
"""
from typing import TYPE_CHECKING

from backend.app.core.models.user import User
from backend.app.core.modules import ModelExtension

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _UserExtension = User
else:
    _UserExtension = ModelExtension

ASSISTANT_GROUP = "Assistant"


def add_to_assistant_group(db, users) -> None:
    from backend.app.core.models.access import ResGroup

    group = db.query(ResGroup).filter(ResGroup.name == ASSISTANT_GROUP).first()
    if group is None:
        return
    for user in users:
        if group not in user.groups:
            user.groups.append(group)
    db.flush()


class UserLlm(_UserExtension):
    __extends__ = User

    @classmethod
    def create(cls, db, vals: dict, **kwargs):
        user = super().create(db, vals, **kwargs)
        if user is not None:
            add_to_assistant_group(db, [user])
        return user
