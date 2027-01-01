"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.student import Student, StudentSpecialtyChoice

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _StudentExtension = Student
else:
    _StudentExtension = ModelExtension


class StudentFrench(_StudentExtension):
    __extends__ = Student

    # Identifiants SIECLE (ElevesAvecAdresses/ELEVE) : posés par l'import, jamais saisis à la main
    # — d'où readOnly. `national_id` (ID_NATIONAL) sert de clé d'appariement à l'import ; `ine_bea`
    # et `elenoet` n'ont pas cette garantie d'unicité (voir FORMATS_JUSTIFICATION.md) et ne sont
    # conservés qu'à titre informatif.
    national_id = mapped_column(String(20), unique=True, index=True, nullable=True, info={"copy": False, "after": "user_id", "label": N_("Identifiant national (INE)"), "readOnly": True})
    ine_bea = mapped_column(String(20), nullable=True, info={"copy": False, "after": "national_id", "label": N_("INE BEA"), "readOnly": True})
    elenoet = mapped_column(String(20), nullable=True, info={"copy": False, "after": "ine_bea", "label": N_("Numéro interne (ELENOET)"), "readOnly": True})
    # `@ELEVE_ID` du fichier — un QUATRIÈME identifiant, distinct des trois ci-dessus : c'est la clé
    # interne à CET EXPORT SIECLE (pas une clé nationale stable comme national_id), utilisée dans le
    # fichier pour croiser STRUCTURES/OPTIONS/RESPONSABLE entre eux. Rien ne garantit qu'elle reste
    # la même d'un export à l'autre ; on ne l'utilise donc jamais comme clé d'appariement, mais elle
    # doit être conservée pour retrouver, plus tard, à quel élève un futur export SIECLE (ex. le
    # rattachement groupe/élève) doit se référer.
    siecle_id = mapped_column(String(20), nullable=True, info={"copy": False, "after": "elenoet", "label": N_("Identifiant SIECLE (export)"), "readOnly": True})


# Idem (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _StudentSpecialtyChoiceExtension = StudentSpecialtyChoice
else:
    _StudentSpecialtyChoiceExtension = ModelExtension


class StudentSpecialtyChoiceFrench(_StudentSpecialtyChoiceExtension):
    __extends__ = StudentSpecialtyChoice

    election_method_id = mapped_column(Integer, ForeignKey("ref_election_methods.id", ondelete="SET NULL"), nullable=True, info={"after": "rank", "label": N_("Modalité d'élection")})
    election_method = relationship("RefElectionMethod", info={"after": None})
