"""
Règles de nommage de STS-web pour les classes et les groupes : le nom d'un groupe et le code d'une
classe sont leurs identifiants dans le flux (8 caractères au plus pour un groupe, caractères
restreints, espace de noms commun) — voir sts_naming.py.
"""
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from backend.app.core.models.base import constrains
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import Group

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _GroupExtension = Group
else:
    _GroupExtension = ModelExtension


class GroupStsNaming(_GroupExtension):
    __extends__ = Group

    @constrains("name")
    def _check_sts_name(self, db: Session):
        """
        Conformité du nom à ce que STS-web accepte pour un GROUPE : longueur, jeu de caractères,
        et unicité dans l'espace de noms partagé avec les codes de division. Contrainte dure et
        non simple avertissement d'audit : un nom non conforme rend toute la remontée impossible,
        mieux vaut le refuser à la saisie que le découvrir au moment de l'export.
        """
        from backend.app.modules.base_school_french.models.sts_naming import (
            check_structure_name_is_unique,
            validate_sts_group_name,
        )
        validate_sts_group_name(self.name)
        check_structure_name_is_unique(db, self.name, exclude_group_id=self.id)
    @classmethod
    def _sanitize_generated_name(cls, prefix: str, max_length: int, **kwargs) -> str:
        # Le nom généré EST l'identifiant STS du groupe : caractères interdits supprimés, puis
        # troncature (voir sts_naming.sanitize_sts_code).
        from backend.app.modules.base_school_french.models.sts_naming import sanitize_sts_code
        return sanitize_sts_code(prefix, max_length)


# Idem (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _DivisionExtension = Division
else:
    _DivisionExtension = ModelExtension


class DivisionStsNaming(_DivisionExtension):
    __extends__ = Division

    @constrains("code")
    def _check_sts_code_uniqueness(self, db: Session):
        """
        Le code de la classe part dans DIVISION/@CODE, et STS-web exige que classes, groupes et
        regroupements portent des identifiants tous distincts. Pendant exact de
        Group._check_sts_name : la règle est partagée, sa mise en œuvre est dans
        backend/app/core/sts_naming.py plutôt que dupliquée des deux côtés.
        Contrairement au groupe, ni la longueur ni le jeu de caractères ne sont contraints ici :
        aucune source ne les documente pour une division.
        """
        from backend.app.modules.base_school_french.models.sts_naming import check_structure_name_is_unique
        check_structure_name_is_unique(db, self.code, exclude_division_id=self.id)
