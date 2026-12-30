"""
Synthèse de la dotation d'un établissement (spec.md, « TRMD et dotation » ; proposition_pre_rentree.md,
P5, décisions 9 à 11) : une ligne par établissement, la grille de « Gestion de la dotation » d'EDT —
trois lignes (Dotation, Besoins, Écart) et quatre colonnes (Global, Heures postes, HSA, IMP), soit
12 valeurs en minutes, dont 3 saisies : la DHG, rangée sur l'établissement (`SchoolPreparation`).

Modèle transitoire, sur le patron de la page Réglages (`SystemSettingsForm`) : sa lecture calcule,
son enregistrement écrit les trois valeurs saisies sur l'établissement. Le calcul n'a lieu que là où
on le demande (l'écran « TRMD et dotation », le tableau de bord), jamais à chaque lecture d'un
établissement, ce qu'un champ calculé de `School` aurait imposé (décision 9).

- Dotation : Global (saisi), Heures postes = Global − HSA, HSA (saisi), IMP (saisi) ;
- Besoins : Global = Σ besoins totaux du TRMD de l'établissement (B), HSA = Σ HSA nécessaires (H),
  Heures postes = B − H, IMP = Σ IMP des enseignants ;
- Écart = Dotation − Besoins, colonne par colonne.
"""
from typing import Optional
from sqlalchemy.orm import Session
from backend.app.core.models.base import TransientModel
from backend.app.core.i18n import _, N_

# Correspondance des champs saisis de la fiche et des colonnes de l'établissement.
_SCHOOL_FIELDS = {
    "dotation_total": "dhg_total_minutes",
    "dotation_hsa": "dhg_hsa_minutes",
    "dotation_imp": "dhg_imp_minutes",
}


def _duration(label: str, read_only: bool = True, hidden: bool = False) -> dict:
    info = {"label": label, "type": "duration", "readOnly": read_only}
    if hidden:
        info["hidden"] = True
    return info


class TrmdDotation(TransientModel):
    """Une ligne par établissement : sa DHG, les besoins de son TRMD et l'écart (voir le module)."""
    __tablename__ = "trmd_dotations"

    _fields = [
        "id", "school_id",
        "dotation_total", "dotation_hp", "dotation_hsa", "dotation_imp",
        "need_total", "need_hp", "need_hsa", "need_imp",
        "gap_total", "gap_hp", "gap_hsa", "gap_imp",
        "covered_duration_minutes", "unused_hp_duration_minutes", "hsa_over_dhg",
    ]
    _field_info = {
        "school_id": {"label": N_("Établissement"), "resource": "schools", "type": "select", "readOnly": True},
        "dotation_total": {**_duration(N_("Global"), read_only=False), "min": 0,
                           "help": N_("Dotation horaire globale notifiée à l'établissement (heures postes et HSA).")},
        "dotation_hp": _duration(N_("Heures postes")),
        "dotation_hsa": {**_duration(N_("HSA"), read_only=False), "min": 0},
        "dotation_imp": {**_duration(N_("IMP"), read_only=False), "min": 0},
        "need_total": _duration(N_("Global")),
        "need_hp": _duration(N_("Heures postes")),
        "need_hsa": _duration(N_("HSA")),
        "need_imp": _duration(N_("IMP")),
        "gap_total": _duration(N_("Global")),
        "gap_hp": _duration(N_("Heures postes")),
        "gap_hsa": _duration(N_("HSA")),
        "gap_imp": _duration(N_("IMP")),
        # Support du tableau de bord (anneau de dotation, point à traiter) : jamais à l'écran.
        "covered_duration_minutes": _duration(N_("Besoins couverts par les postes"), hidden=True),
        "unused_hp_duration_minutes": _duration(N_("Heures postes non employées"), hidden=True),
        "hsa_over_dhg": {"label": N_("HSA nécessaires au-delà de la DHG"), "type": "boolean", "readOnly": True, "hidden": True},
    }

    def __init__(self, school, lines: list):
        self.id = school.id
        self.school_id = school.id
        self._school = school
        self.dotation_total = school.dhg_total_minutes or 0
        self.dotation_hsa = school.dhg_hsa_minutes or 0
        self.dotation_imp = school.dhg_imp_minutes or 0
        self.dotation_hp = self.dotation_total - self.dotation_hsa
        self.need_total = sum(line.total_needs for line in lines)
        self.need_hsa = sum(line.total_hsa_duration_minutes for line in lines)
        self.need_hp = self.need_total - self.need_hsa
        self.need_imp = sum(line.imp_duration_minutes for line in lines)
        self.gap_total = self.dotation_total - self.need_total
        self.gap_hp = self.dotation_hp - self.need_hp
        self.gap_hsa = self.dotation_hsa - self.need_hsa
        self.gap_imp = self.dotation_imp - self.need_imp
        self.covered_duration_minutes = sum(line.covered_duration_minutes for line in lines)
        self.unused_hp_duration_minutes = sum(line.total_gap_duration_minutes for line in lines)
        self.hsa_over_dhg = self.need_hsa > self.dotation_hsa

    @property
    def display_name(self) -> str:
        return self._school.name

    @classmethod
    def read(cls, db: Session, domain: dict = None, limit: int = None, offset: int = None):
        """Filtres reconnus : `id` et `school_id` (le même nombre : l'identifiant de l'établissement)."""
        from backend.app.modules.base_school.models.school import School
        from backend.app.modules.timetable_preparation.models.trmd_synthesis import TrmdLine

        wanted: Optional[set] = None
        for key in ("id", "school_id"):
            values = TrmdLine._wanted(domain, key)
            if values is not None:
                wanted = values if wanted is None else wanted & values
        schools = db.query(School).order_by(School.name).all()
        if wanted is not None:
            schools = [school for school in schools if school.id in wanted]
        lines_by_school: dict = {}
        if schools:
            for line in TrmdLine.read(db, {"school_id": [school.id for school in schools]}):
                lines_by_school.setdefault(line.school_id, []).append(line)
        return [cls(school, lines_by_school.get(school.id, [])) for school in schools]

    def update(self, db: Session, vals: dict):
        """La fiche écrit la DHG sur l'établissement (droits et contrôles de `School.update`)."""
        changes = {}
        for field, column in _SCHOOL_FIELDS.items():
            if field in vals and vals[field] is not None:
                value = int(vals[field])
                if value < 0:
                    raise ValueError(_("Une dotation ne peut pas être négative."))
                if value != getattr(self._school, column):
                    changes[column] = value
        total = changes.get("dhg_total_minutes", self._school.dhg_total_minutes or 0)
        hsa = changes.get("dhg_hsa_minutes", self._school.dhg_hsa_minutes or 0)
        if hsa > total:
            raise ValueError(_("Les HSA font partie de la dotation globale : elles ne peuvent pas la dépasser."))
        if changes:
            self._school.update(db, changes)
        return type(self).read(db, {"id": self.id})[0]
