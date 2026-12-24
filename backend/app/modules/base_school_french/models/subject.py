"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.modules import ModelExtension
from backend.app.core.models.base import constrains, mark_as_copy
from backend.app.modules.base_school.models.subject import Subject
from backend.app.core.i18n import _, N_


class SubjectFrench(ModelExtension):
    __extends__ = Subject

    code_nomenclature = mapped_column(String(20), unique=True, index=True, nullable=True, info={"copy": mark_as_copy, "required": True, "after": "code", "label": N_("Code nomenclature"), "placeholder": N_("ex: 006600")})

    # Obligatoire pour ce module, mais facultatif en base (specs/archive/plan_modularite.md § 6.2) : la colonne
    # doit pouvoir rester vide si le module est retiré. `info["required"]` garde le champ obligatoire
    # dans le schéma publié, donc à l'écran ; cette règle le garde obligatoire à l'enregistrement.
    @constrains()
    def _check_code_nomenclature_required(self, db):
        if not self.code_nomenclature:
            raise ValueError(_('Le code nomenclature de la matière est obligatoire.'))
