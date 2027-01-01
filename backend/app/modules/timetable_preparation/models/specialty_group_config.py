import math
from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, Session, mapped_column, object_session, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, exposed, requires_access

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.subject import Subject


# Fenêtre de la loupe « Groupes créés » : colonnes déclarées et « Ouvrir la fiche », comme les
# loupes du TRMD (trmd_synthesis.py).
_GROUP_COLUMNS = [
    {"key": "name", "label": N_("Groupe"), "width": 220},
    {"key": "student_count", "label": N_("Effectif prévu"), "width": 110},
    {"key": "class_part_ids", "label": N_("Parties de classe"), "width": 220},
]
_OPEN_ROW = [{"id": "open", "label": N_("Ouvrir la fiche"), "open": "current", "icon": "external-link"}]


def default_specialty_group_minutes(ref_grade) -> int:
    """
    Horaire hebdomadaire par défaut d'un groupe de spécialité, faute de ligne de MEF : 4h en
    Première (plafond de vœux = 3, trois spécialités), 6h en Terminale (plafond = 2) — la
    corrélation officielle de la réforme du lycée.
    """
    return 240 if ref_grade is not None and ref_grade.specialty_choice_limit == 3 else 360


def specialty_group_services_query(db: Session, subject_id: int, ref_grade_id: int):
    """Services de groupe d'une spécialité à un niveau : le lien seuil → groupes (spec.md,
    « Groupes de spécialité ») passe par eux, sans champ supplémentaire sur le groupe."""
    from backend.app.modules.base_school.models.mef import Mef, MefService
    from backend.app.modules.base_school.models.service import Service
    return (
        db.query(Service)
        .join(MefService, Service.mef_service_id == MefService.id)
        .join(Mef, MefService.mef_id == Mef.id)
        .filter(Service.group_id.isnot(None), MefService.subject_id == subject_id, Mef.ref_grade_id == ref_grade_id)
    )


class SpecialtyGroupConfig(Base):
    """
    Seuils de constitution des groupes de spécialité (réforme du lycée) pour un couple
    (Subject, RefGrade) — jamais par MEF : un établissement propose en général une seule offre de
    spécialités pour tous ses MEF d'un même niveau (voir architecture.md § 21 : « Créer les groupes »
    puis « Répartir les élèves dans les groupes »).
    Même frontière que RefGrade.specialty_choice_limit/Service._reduced_pool_services.
    """
    __tablename__ = "specialty_group_configs"
    # Jamais dupliqué seul (architecture.md § 15.AM) : un seul seuil par couple spécialité/niveau.
    __copyable__ = False
    _unique = [
        ("uq_specialty_group_configs_subject_grade", ("subject_id", "ref_grade_id"),
         N_("Un seuil existe déjà pour ce couple Spécialité/Niveau.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Spécialité")})
    ref_grade_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_grades.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Niveau")})
    max_students_per_group: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Seuil groupe (effectif max)"), "min": 1, "max": 50})
    max_groups_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None, info={"label": N_("Nombre de groupes max."), "min": 1})

    subject: Mapped["Subject"] = relationship("Subject")
    ref_grade: Mapped["RefGrade"] = relationship("RefGrade")

    # Écran « 1. Besoins › Groupes de spécialité » (spec.md, « Groupes de spécialité ») : une action
    # sans sélection (la liste peut être vide), puis la création des groupes sur la sélection.
    __actions__ = [
        {
            "id": "add_requested_specialties",
            "label": N_("Ajouter les spécialités demandées"),
            "type": "bulk_api",
            "selection": "optional",
        },
        {
            # Premier temps des groupes de spécialité (spec.md § 4octies) : assistant ouvert sur la
            # sélection (wizards/specialty_group_creation.py).
            "id": "create_specialty_groups",
            "label": N_("Créer les groupes"),
            "type": "bulk_wizard",
            "resourceKey": "wizard_specialty_group_creations",
            "actionId": "create_specialty_groups",
        },
    ]

    @exposed(info={"label": N_("Vœux"), "readOnly": True, "after": "ref_grade_id"})
    @property
    def wish_count(self) -> int:
        """Élèves du niveau (par leur MEF) qui ont demandé cette spécialité, classe ou non."""
        from backend.app.modules.base_school.models.mef import Mef
        from backend.app.modules.base_school.models.student import Student, StudentSpecialtyChoice
        db = object_session(self)
        if db is None or not self.subject_id or not self.ref_grade_id:
            return 0
        return (
            db.query(func.count(StudentSpecialtyChoice.id))
            .join(Student, StudentSpecialtyChoice.student_id == Student.id)
            .join(Mef, Student.mef_id == Mef.id)
            .filter(StudentSpecialtyChoice.subject_id == self.subject_id, Mef.ref_grade_id == self.ref_grade_id)
            .scalar() or 0
        )

    @exposed(info={"label": N_("Groupes nécessaires"), "readOnly": True, "after": "max_groups_count"})
    @property
    def groups_needed(self) -> int:
        """Groupes pour servir tous les vœux au seuil, plafonnés au nombre de groupes max."""
        if not self.max_students_per_group:
            return 0
        needed = math.ceil(self.wish_count / self.max_students_per_group)
        return min(needed, self.max_groups_count) if self.max_groups_count else needed

    @exposed(info={"label": N_("Vœux non servis"), "readOnly": True, "after": "groups_needed"})
    @property
    def unserved_wish_count(self) -> int:
        """Vœux au-delà de la capacité (groupes × seuil) : positif quand le plafond de groupes bloque."""
        return max(0, self.wish_count - self.groups_needed * (self.max_students_per_group or 0))

    @exposed(info={"label": N_("Horaire d'un groupe"), "type": "duration", "readOnly": True, "after": "unserved_wish_count"})
    @property
    def group_weekly_duration_minutes(self) -> int:
        """Horaire de la ligne de MEF de la spécialité au niveau (la plus longue s'il y en a plusieurs),
        sinon l'horaire officiel par défaut."""
        from backend.app.modules.base_school.models.mef import Mef
        if TYPE_CHECKING:
            # Vu avec ce que ce module ajoute au modèle (core/modules/extension.py, « Typage »).
            from backend.app.modules.timetable_preparation.models.mef import MefServicePlanning as MefService
        else:
            from backend.app.modules.base_school.models.mef import MefService
        db = object_session(self)
        if db is None:
            return 0
        lines = db.query(MefService).join(Mef, MefService.mef_id == Mef.id).filter(
            MefService.subject_id == self.subject_id, Mef.ref_grade_id == self.ref_grade_id,
        ).all()
        durations = [line.total_weekly_duration_minutes for line in lines if getattr(line, "total_weekly_duration_minutes", 0)]
        return max(durations) if durations else default_specialty_group_minutes(self.ref_grade)

    @exposed(info={"label": N_("Besoin"), "type": "duration", "readOnly": True, "aggregator": "sum", "after": "group_weekly_duration_minutes"})
    @property
    def need_minutes(self) -> int:
        """Besoin en heures : groupes nécessaires × horaire d'un groupe."""
        return self.groups_needed * self.group_weekly_duration_minutes

    # Loupe « Groupes créés » (2026-12-31) : le nombre de groupes, et au clic leur liste — elle
    # remplace le panneau de droite de l'écran, vide tant que « Créer les groupes » n'a pas tourné.
    @exposed(info={"label": N_("Groupes créés"), "resource": "groups", "type": "multiselect", "readOnly": True,
                   "widget": "relation_browser", "after": "need_minutes",
                   "widgetParams": {"columns": _GROUP_COLUMNS, "rowActions": _OPEN_ROW, "countLabel": ["%{n}", "%{n}"]}})
    @property
    def group_ids(self) -> list:
        """Groupes déjà créés pour cette spécialité à ce niveau (par leurs services de groupe)."""
        db = object_session(self)
        if db is None or not self.subject_id or not self.ref_grade_id:
            return []
        return sorted({service.group_id for service in specialty_group_services_query(db, self.subject_id, self.ref_grade_id)})

    @exposed(info={"label": N_("Effectifs prévus"), "readOnly": True, "after": "group_ids"})
    @property
    def planned_group_sizes(self) -> str:
        """Effectif prévu de chaque groupe créé (« 30 · 30 · 30 ») : se compare d'un coup d'œil aux
        vœux, l'effectif d'un groupe restant modifiable sur sa fiche."""
        from backend.app.modules.base_school.models.group import Group
        db = object_session(self)
        ids = self.group_ids
        if db is None or not ids:
            return ""
        return " · ".join(str(count) for (count,) in db.query(Group.student_count).filter(Group.id.in_(ids)).order_by(Group.id))

    @classmethod
    @requires_access("create")
    def add_requested_specialties(cls, db: Session, ids: Optional[list[int]] = None) -> dict:
        """
        Action « Ajouter les spécialités demandées » : une ligne de seuils pour chaque couple
        (spécialité, niveau) demandé par au moins un élève et qui n'en a pas encore, avec l'effectif
        max proposé par le réglage SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS. La sélection est ignorée.
        """
        from backend.app.core.models.system_setting import SystemSetting
        from backend.app.modules.base_school.models.mef import Mef
        from backend.app.modules.base_school.models.student import Student, StudentSpecialtyChoice
        from backend.app.modules.base_school.models.subject import Subject
        raw = SystemSetting.get_system_setting_value(db, "SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS")
        default_max = int(raw) if raw and str(raw).isdigit() and int(raw) > 0 else 35
        requested = (
            db.query(StudentSpecialtyChoice.subject_id, Mef.ref_grade_id)
            .join(Student, StudentSpecialtyChoice.student_id == Student.id)
            .join(Mef, Student.mef_id == Mef.id)
            .join(Subject, StudentSpecialtyChoice.subject_id == Subject.id)
            .filter(Subject.is_specialty.is_(True))
            .distinct().all()
        )
        existing = {(c.subject_id, c.ref_grade_id) for c in db.query(cls).all()}
        created = 0
        for subject_id, ref_grade_id in sorted(set(requested) - existing):
            cls.create(db, {"subject_id": subject_id, "ref_grade_id": ref_grade_id, "max_students_per_group": default_max})
            created += 1
        return {"created_count": created}

    @constrains()
    def _check_subject_is_specialty(self, db: Session):
        from backend.app.modules.base_school.models.subject import Subject
        subject = db.get(Subject, self.subject_id)
        if not subject or not subject.is_specialty:
            raise ValueError(_("Ce seuil doit porter sur une matière marquée « Matière de Spécialité »."))
