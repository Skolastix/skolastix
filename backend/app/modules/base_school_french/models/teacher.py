"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String
from sqlalchemy import true as sa_true
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.teacher import Teacher

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _TeacherExtension = Teacher
else:
    _TeacherExtension = ModelExtension


class TeacherFrench(_TeacherExtension):
    __extends__ = Teacher

    # --- Données administratives ---
    # Identifiant STS de l'individu — INDIVIDU/@ID du flux sts_emp, dit « identifiant EPP ».
    # C'est la clé d'appariement de l'enseignant avec la base académique, et donc la clé de la
    # remontée : un enseignant sans identifiant STS est une anomalie bloquante à l'export.
    # Anciennement nommé `numen` : le NUMEN est un autre identifiant, qui ne circule
    # pas dans ce flux.
    epp_id = mapped_column(String(20), unique=True, index=True, nullable=True, info={"copy": False, "after": "address_country_id", "label": N_("Identifiant EPP (STS)")})
    # INDIVIDU/@TYPE : `epp` pour un personnel géré dans la base académique, `local` pour un
    # personnel saisi directement dans STS par l'établissement. Non reconstructible depuis nos
    # données — il faut donc le conserver tel qu'il a été reçu pour le rendre à l'identique lors de
    # la remontée. Volontairement PAS dérivé de `epp_id is None` : rien n'établit qu'un individu
    # `local` soit dépourvu d'identifiant, STS lui en attribuant probablement un localement.
    is_epp = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={"after": "epp_id", "label": N_("Géré dans la base académique (EPP)")})
    # --- Données propres à l'enseignement ---
    function_id = mapped_column(Integer, ForeignKey("ref_functions.id", ondelete="SET NULL"), nullable=True, info={"after": "is_board_member", "label": N_("Fonction")})
    support_id = mapped_column(Integer, ForeignKey("ref_supports.id", ondelete="SET NULL"), nullable=True, info={"after": "function_id", "label": N_("Support")})
    support_type_id = mapped_column(Integer, ForeignKey("ref_support_types.id", ondelete="SET NULL"), nullable=True, info={"after": "support_id", "label": N_("Type de support")})
    support_comment = mapped_column(String(500), nullable=True, info={"after": ["is_temporary_support", "support_type_id"], "label": N_("Commentaire sur le support")})
    # --- Dossier administratif : données propres au poste ---
    degree_id = mapped_column(Integer, ForeignKey("ref_degrees.id", ondelete="SET NULL"), nullable=True, info={"after": "support_comment", "label": N_("Diplôme le plus élevé")})
    administrative_group_id = mapped_column(Integer, ForeignKey("ref_administrative_groups.id", ondelete="SET NULL"), nullable=True, info={"after": "degree_id", "label": N_("Corps")})
    administrative_group_entry_date = mapped_column(Date, nullable=True, info={"after": "administrative_group_id", "label": N_("Date d'entrée dans le corps")})
    rank_id = mapped_column(Integer, ForeignKey("ref_teacher_ranks.id", ondelete="SET NULL"), nullable=True, info={"after": "administrative_group_entry_date", "label": N_("Grade")})
    rank_entry_date = mapped_column(Date, nullable=True, info={"after": "rank_id", "label": N_("Date d'entrée dans le grade")})
    step = mapped_column(Integer, nullable=True, info={"after": "rank_entry_date", "label": N_("Échelon")})
    step_entry_date = mapped_column(Date, nullable=True, info={"after": "step", "label": N_("Date d'entrée dans l'échelon")})
    recruit_discipline_id = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="SET NULL"), nullable=True, info={"after": "step_entry_date", "label": N_("Discipline de recrutement")})
    affectation_mode_id = mapped_column(Integer, ForeignKey("ref_affectation_modes.id", ondelete="SET NULL"), nullable=True, info={"after": "recruit_discipline_id", "label": N_("Modalité d'affectation")})
    affectation_date = mapped_column(Date, nullable=True, info={"after": "affectation_mode_id", "label": N_("Date d'affectation")})
    # --- Dossier administratif : dernière inspection ---
    last_inspection_date = mapped_column(Date, nullable=True, info={"after": "affectation_date", "label": N_("Date de la dernière inspection")})
    last_inspection_note = mapped_column(String(100), nullable=True, info={"after": "last_inspection_date", "label": N_("Note de la dernière inspection")})
    last_inspection_inspector_id = mapped_column(Integer, ForeignKey("ref_inspectors.id", ondelete="SET NULL"), nullable=True, info={"after": "last_inspection_note", "label": N_("Inspecteur")})
    service_mode_id = mapped_column(Integer, ForeignKey("ref_service_modes.id", ondelete="SET NULL"), nullable=True, info={"after": "last_inspection_inspector_id", "label": N_("Modalité de service")})
    function = relationship("RefFunction", foreign_keys="Teacher.function_id", info={"after": None})
    support = relationship("RefSupport", foreign_keys="Teacher.support_id", info={"after": None})
    support_type = relationship("RefSupportType", foreign_keys="Teacher.support_type_id", info={"after": None})
    degree = relationship("RefDegree", foreign_keys="Teacher.degree_id", info={"after": None})
    administrative_group = relationship("RefAdministrativeGroup", foreign_keys="Teacher.administrative_group_id", info={"after": None})
    rank = relationship("RefTeacherRank", foreign_keys="Teacher.rank_id", info={"after": None})
    recruit_discipline = relationship("Discipline", foreign_keys="Teacher.recruit_discipline_id", info={"after": None})
    affectation_mode = relationship("RefAffectationMode", foreign_keys="Teacher.affectation_mode_id", info={"after": None})
    last_inspection_inspector = relationship("RefInspector", foreign_keys="Teacher.last_inspection_inspector_id", info={"after": None})
    service_mode = relationship("RefServiceMode", foreign_keys="Teacher.service_mode_id", info={"after": None})
