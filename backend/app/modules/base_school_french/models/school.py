"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import constrains, related_field
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.school import School

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SchoolExtension = School
else:
    _SchoolExtension = ModelExtension


class SchoolFrench(_SchoolExtension):
    __extends__ = School

    uai = mapped_column(String(8), unique=True, index=True, nullable=True, info={"copy": False, "required": True, "after": "id", "label": N_("Code UAI (RNE)"), "placeholder": N_("ex: 0750001A")})
    # Académie de la ville de l'établissement (département de la ville, puis son académie) : un
    # champ lié, en lecture seule, que l'import STS-web n'écrit plus.
    academie_id = related_field("city", "academie_id", info={"after": None, "label": N_("Académie"), "resource": "ref_academies", "readOnly": True, "help": N_("Déduite de la commune de l'établissement : son département, puis l'académie dont il relève.")})
    # Identification administrative recopiée de l'en-tête UAJ du flux STS-web : lecture seule (seul
    # l'import l'écrit), sans effet sur l'emploi du temps. Texte libre, faute de connaître les valeurs
    # qu'un vrai fichier STS-web y porte (voir specs/spec.md, import STS-web).
    code_nature = mapped_column(String(10), nullable=True, info={"after": "sigle", "label": N_("Code nature"), "readOnly": True, "help": N_("Nature de l'établissement dans la nomenclature nationale, en 3 chiffres : 340 collège, 300 lycée général et technologique, 306 lycée polyvalent, 320 lycée professionnel. Repris de l'import STS-web.")})
    code_categorie = mapped_column(String(10), nullable=True, info={"after": "code_nature", "label": N_("Code catégorie"), "readOnly": True, "help": N_("Catégorie de l'établissement, telle que STS-web l'exporte. Repris de l'import STS-web, sans effet dans Skolastix.")})
    statut = mapped_column(String(50), nullable=True, info={"after": "code_categorie", "label": N_("Statut"), "readOnly": True, "help": N_("Statut de l'établissement (public ou privé), tel que STS-web l'exporte. Repris de l'import STS-web, sans effet dans Skolastix.")})
    etablissement_sensible = mapped_column(String(10), nullable=True, info={"after": "statut", "label": N_("Établissement sensible"), "readOnly": True, "help": N_("Classement de l'établissement en « établissement sensible » (éducation prioritaire), tel que STS-web l'exporte. Repris de l'import STS-web, sans effet dans Skolastix.")})
    cedex = mapped_column(String(50), nullable=True, info={"after": "po_box", "label": N_("Cedex")})
    # Obligatoire pour ce module, mais facultatif en base (specs/archive/plan_modularite.md § 6.2) : la colonne
    # doit pouvoir rester vide si le module est retiré. `info["required"]` garde le champ obligatoire
    # dans le schéma publié, donc à l'écran ; cette règle le garde obligatoire à l'enregistrement.
    @constrains()
    def _check_uai_required(self, db):
        if not self.uai:
            raise ValueError(_("Le code UAI (RNE) de l'établissement est obligatoire."))
