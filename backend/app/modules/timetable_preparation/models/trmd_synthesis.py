from typing import Optional
from sqlalchemy.orm import Session
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.core.i18n import N_


def _dedup_shared_reduced_repartitions(rows: list) -> list:
    """
    Dédoublonne les ServiceRepartition de type REDUCED partagées entre plusieurs divisions
    (voir ServiceRepartition.shared_divisions, Service._sync_reduced_pool) avant de sommer leur
    besoin en heures — sans quoi un même besoin mutualisé serait compté une fois par division
    participante. Fait ici (agrégation par discipline), pas dans un champ MefService.repartition_ids
    : le partage n'est pas restreint à un même MefService (deux gabarits différents du même MEF
    peuvent mutualiser un groupe réduit), un dédoublonnage local à un MefService verrait donc
    au mieux la moitié du partage.

    Règle : pour toute ligne REDUCED dont shared_divisions est non vide, ne garder que celle dont
    la division est l'id minimal parmi {division propre} ∪ {shared_divisions} — déterministe,
    sans champ supplémentaire à synchroniser.
    """
    from backend.app.modules.timetable_preparation.models.service_planning import RepartitionGroupType

    kept = []
    for r in rows:
        if r.group_type == RepartitionGroupType.REDUCED and r.shared_divisions:
            pool_division_ids = {d.id for d in r.shared_divisions}
            if r.service and r.service.division_id is not None:
                pool_division_ids.add(r.service.division_id)
            if pool_division_ids and r.service and r.service.division_id != min(pool_division_ids):
                continue
        kept.append(r)
    return kept


# Colonnes des fenêtres « N éléments » du TRMD, et leur action par ligne (RowAction `open`).
_OPEN_ROW = [{"id": "open", "label": N_("Ouvrir la fiche"), "open": "current", "icon": "external-link"}]
_TEACHER_COLUMNS = [
    {"key": "last_name", "label": N_("Nom"), "width": 150},
    {"key": "first_name", "label": N_("Prénom"), "width": 130},
    {"key": "is_temporary_support", "label": N_("Provisoire"), "width": 90},
    {"key": "discipline_duration_minutes", "label": N_("Heures par discipline"), "width": 120},
    {"key": "taught_weighted_duration_minutes", "label": N_("Heures enseignées pondérées"), "width": 120},
    {"key": "hsa_duration_minutes", "label": N_("HSA"), "width": 90},
]
_NEED_COLUMNS = [
    {"key": "service_id", "label": N_("Service"), "resource": "services", "width": 240},
    {"key": "group_type", "label": N_("Découpage"), "width": 120},
    {"key": "occurrence_count", "label": N_("Occurrences"), "width": 100},
    {"key": "duration_minutes", "label": N_("Durée"), "width": 90},
    {"key": "raw_need_weekly_duration_minutes", "label": N_("Besoin brut"), "width": 100},
    {"key": "weighted_need_weekly_duration_minutes", "label": N_("Besoin pondéré"), "width": 110},
]


class TrmdLine(TransientModel):
    """
    Modèle virtuel (transitoire) calculé pour la synthèse TRMD (Tableau de Répartition des Moyens
    par Discipline) : une ligne par établissement et par discipline (2026-12-30, lot 6 de
    proposition_pre_rentree.md : le TRMD se lit établissement par établissement, C11), comparant le besoin théorique en heures
    d'enseignement (issu de MefService/Service/ServiceRepartition, voir architecture.md/plan Volet
    B) aux moyens humains réellement affectés (Teacher, définitifs et temporaires).
    """
    __tablename__ = "trmd_syntheses"

    _fields = [
        "id", "school_id", "discipline_id", "need_ids", "def_teacher_ids", "temp_teacher_ids",
        "need_raw_duration_minutes", "need_weighted_duration_minutes", "are_duration_minutes",
        "total_needs", "def_teacher_count", "def_teached_duration_minutes",
        "def_given_duration_minutes", "def_gap_duration_minutes", "temp_teacher_count",
        "temp_teached_duration_minutes", "temp_given_duration_minutes",
        "total_ressource_duration_minutes", "total_gap_duration_minutes",
        "total_hsa_duration_minutes", "imp_duration_minutes",
        "covered_duration_minutes", "allocated_hsa_duration_minutes", "hsa_over_budget",
    ]
    # "type" explicite sur CHAQUE champ, sans exception : contrairement à un modèle SQLAlchemy réel
    # (dont le type Python de chaque colonne est auto-inféré par make_pydantic_model, voir
    # generic.py), un TransientModel n'a que des noms de champs dans _fields — aucune introspection
    # de type possible, tout champ non explicitement typé ici reste Optional[Any] côté schéma.
    _field_info = {
        "school_id": {"label": N_("Établissement"), "resource": "schools", "type": "select", "readOnly": True},
        "discipline_id": {"label": N_("Discipline"), "resource": "disciplines", "type": "select", "readOnly": True},
        # Loupes du TRMD (proposition_pre_rentree.md, P5, lot 6) : colonnes déclarées — sans elles,
        # la fenêtre affichait tous les champs de la ressource (87 pour un enseignant) — et « Ouvrir
        # la fiche » sur chaque ligne, sur l'écran de la ressource (le retour recharge le TRMD).
        "need_ids": {"label": N_("Besoins"), "resource": "service_repartitions", "type": "multiselect", "readOnly": True, "widget": "relation_browser",
                     "widgetParams": {"columns": _NEED_COLUMNS, "rowActions": _OPEN_ROW}},
        "def_teacher_ids": {"label": N_("Moyens définitifs"), "resource": "teachers", "type": "multiselect", "readOnly": True, "widget": "relation_browser",
                            "widgetParams": {"columns": _TEACHER_COLUMNS, "rowActions": _OPEN_ROW}},
        "temp_teacher_ids": {"label": N_("Moyens provisoires"), "resource": "teachers", "type": "multiselect", "readOnly": True, "widget": "relation_browser",
                             "widgetParams": {"columns": _TEACHER_COLUMNS, "rowActions": _OPEN_ROW}},
        "need_raw_duration_minutes": {"label": N_("Heures enseignées (besoin brut)"), "type": "duration", "readOnly": True},
        "need_weighted_duration_minutes": {"label": N_("Heures pondérées (besoin)"), "type": "duration", "readOnly": True},
        "are_duration_minutes": {"label": N_("ARE"), "type": "duration", "readOnly": True},
        # En minutes, comme les autres durées (besoin pondéré + ARE) : type "duration", affiché en
        # heures comme ses voisines — en "number", l'écran montrait 360 à côté de « 6h ».
        "total_needs": {"label": N_("Besoins totaux"), "type": "duration", "readOnly": True},
        "def_teacher_count": {"label": N_("Nb postes déf."), "type": "number", "readOnly": True},
        "def_teached_duration_minutes": {"label": N_("H. enseignées déf."), "type": "duration", "readOnly": True},
        "def_given_duration_minutes": {"label": N_("Heures données à un autre établissement déf."), "type": "duration", "readOnly": True},
        "def_gap_duration_minutes": {"label": N_("Écart ressources déf. - besoins déf."), "type": "duration", "readOnly": True},
        "temp_teacher_count": {"label": N_("Nb postes temp."), "type": "number", "readOnly": True},
        "temp_teached_duration_minutes": {"label": N_("H. enseignées temp."), "type": "duration", "readOnly": True},
        "temp_given_duration_minutes": {"label": N_("Heures données à un autre établissement temp."), "type": "duration", "readOnly": True},
        "total_ressource_duration_minutes": {"label": N_("Moyens totaux"), "type": "duration", "readOnly": True},
        "total_gap_duration_minutes": {"label": N_("Ressource > besoin"), "type": "duration", "readOnly": True},
        "total_hsa_duration_minutes": {"label": N_("HSA (Ressource < besoin)"), "type": "duration", "readOnly": True},
        "imp_duration_minutes": {"label": N_("IMP"), "type": "duration", "readOnly": True},
        # Champs de support du tableau de bord (architecture.md § 28.Q, anneau de dotation et point
        # à traiter « HSA au-delà de la dotation ») : jamais des colonnes de l'écran TRMD (hidden).
        "covered_duration_minutes": {"label": N_("Besoins couverts par les postes"), "type": "duration", "readOnly": True, "hidden": True},
        "allocated_hsa_duration_minutes": {"label": N_("HSA allouées"), "type": "duration", "readOnly": True, "hidden": True},
        "hsa_over_budget": {"label": N_("HSA au-delà de la dotation"), "type": "boolean", "readOnly": True, "hidden": True},
    }

    def __init__(self, id, discipline_id, need_ids, def_teacher_ids, temp_teacher_ids,
                 need_raw_duration_minutes, need_weighted_duration_minutes, are_duration_minutes,
                 total_needs, def_teacher_count, def_teached_duration_minutes,
                 def_given_duration_minutes, def_gap_duration_minutes, temp_teacher_count,
                 temp_teached_duration_minutes, temp_given_duration_minutes,
                 total_ressource_duration_minutes, total_gap_duration_minutes,
                 total_hsa_duration_minutes, imp_duration_minutes,
                 allocated_hsa_duration_minutes=0, school_id=None):
        self.id = id
        self.school_id = school_id
        self.discipline_id = discipline_id
        self.need_ids = need_ids
        self.def_teacher_ids = def_teacher_ids
        self.temp_teacher_ids = temp_teacher_ids
        self.need_raw_duration_minutes = need_raw_duration_minutes
        self.need_weighted_duration_minutes = need_weighted_duration_minutes
        self.are_duration_minutes = are_duration_minutes
        self.total_needs = total_needs
        self.def_teacher_count = def_teacher_count
        self.def_teached_duration_minutes = def_teached_duration_minutes
        self.def_given_duration_minutes = def_given_duration_minutes
        self.def_gap_duration_minutes = def_gap_duration_minutes
        self.temp_teacher_count = temp_teacher_count
        self.temp_teached_duration_minutes = temp_teached_duration_minutes
        self.temp_given_duration_minutes = temp_given_duration_minutes
        self.total_ressource_duration_minutes = total_ressource_duration_minutes
        self.total_gap_duration_minutes = total_gap_duration_minutes
        self.total_hsa_duration_minutes = total_hsa_duration_minutes
        self.imp_duration_minutes = imp_duration_minutes
        # Besoins couverts par les moyens en postes : le reste du besoin relève des HSA.
        self.covered_duration_minutes = min(total_needs, total_ressource_duration_minutes)
        # Ventilation saisie (TrmdBudget.allocated_hsa, en heures) du même établissement.
        self.allocated_hsa_duration_minutes = allocated_hsa_duration_minutes
        self.hsa_over_budget = total_hsa_duration_minutes > allocated_hsa_duration_minutes

    # Actions par ligne de l'écran « TRMD et dotation » (décision 5 de proposition_pre_rentree.md) : le
    # TRMD est en consultation ; on modifie là où l'on saisit. Chaque méthode renvoie une ouverture
    # (architecture.md § 33.E) que l'interface exécute : l'écran de la ressource, filtré.
    @requires_access("read")
    def open_teachers(self, db: Session) -> dict:
        """Les enseignants de la ligne (définitifs et provisoires), dans l'écran Enseignants."""
        return {"open": {"resource": "teachers", "ids": list(self.def_teacher_ids) + list(self.temp_teacher_ids)}}

    @requires_access("read")
    def open_services(self, db: Session) -> dict:
        """Les services d'où viennent les besoins de la ligne, dans « Tous les services »."""
        from backend.app.modules.timetable_preparation.models.service_planning import ServiceRepartition
        service_ids = sorted({sid for (sid,) in db.query(ServiceRepartition.service_id).filter(ServiceRepartition.id.in_(self.need_ids or [0]))})
        return {"open": {"resource": "services", "ids": service_ids}}

    @staticmethod
    def _wanted(domain: dict, key: str) -> Optional[set]:
        """Valeurs demandées pour `key` dans le domaine de lecture (filtre d'un panneau de détail,
        `ids` de l'API) — une valeur ou une liste, en texte ou en entier ; None : pas de filtre."""
        value = (domain or {}).get(key)
        if value is None:
            return None
        values = value if isinstance(value, (list, tuple, set)) else [value]
        return {int(v) for v in values if str(v).strip() not in ("", "None")}

    @classmethod
    def read(cls, db: Session, domain: dict = None, limit: int = None, offset: int = None):
        """
        Une ligne par établissement et par discipline, pour les seules disciplines qui ont, dans cet
        établissement, un besoin, un enseignant ou une ventilation (`TrmdBudget`) — sans quoi chaque
        établissement listerait toutes les disciplines de la base, la plupart vides. Le besoin d'un
        établissement vient des services de ses MEF (`Mef.school_id`) : les ServiceRepartition de
        tous les Service dont le MefService porte la discipline (dédupliquées, voir
        _dedup_shared_reduced_repartitions) ; ses moyens, des Teacher qui y sont rattachés
        (« Établissement principal ») et à la discipline via TeacherDiscipline, répartis en
        définitifs/provisoires selon is_temporary_support (voir teacher.py, Volet D). La part de
        CETTE discipline dans les volumes de chaque professeur (heures dans la discipline, ARE, ARA,
        missions, heures données ailleurs) vient de `Teacher.durations_for_discipline` (les champs
        stockés du même nom totalisent toutes ses disciplines). Filtres reconnus : `school_id`, `id`.
        L'identifiant d'une ligne est stable (établissement × 100 000 + discipline).
        """
        from backend.app.modules.base_school.models.discipline import Discipline
        from backend.app.modules.base_school.models.school import School
        from backend.app.modules.base_school.models.teacher import Teacher, TeacherDiscipline
        from backend.app.modules.base_school.models.mef import Mef, MefService
        from backend.app.modules.base_school.models.service import Service
        from backend.app.modules.timetable_preparation.models.service_planning import ServiceRepartition
        from backend.app.modules.timetable_preparation.models.trmd_budget import TrmdBudget

        wanted_schools = cls._wanted(domain, "school_id")
        wanted_ids = cls._wanted(domain, "id")
        schools = db.query(School).order_by(School.id).all()
        if wanted_schools is not None:
            schools = [school for school in schools if school.id in wanted_schools]

        results = []
        disciplines = db.query(Discipline).order_by(Discipline.id).all()
        for school in schools:
            budgets = {b.discipline_id: b for b in db.query(TrmdBudget).filter(TrmdBudget.school_id == school.id).all()}
            for discipline in disciplines:
                row_id = school.id * 100000 + discipline.id
                if wanted_ids is not None and row_id not in wanted_ids:
                    continue
                teachers = (
                    db.query(Teacher).join(TeacherDiscipline, TeacherDiscipline.teacher_id == Teacher.id)
                    .filter(TeacherDiscipline.discipline_id == discipline.id, Teacher.school_id == school.id)
                    .distinct().all()
                )
                need_rows = _dedup_shared_reduced_repartitions(
                    db.query(ServiceRepartition)
                    .join(Service, ServiceRepartition.service_id == Service.id)
                    .join(MefService, Service.mef_service_id == MefService.id)
                    .join(Mef, MefService.mef_id == Mef.id)
                    .filter(MefService.discipline_id == discipline.id, Mef.school_id == school.id)
                    .all()
                )
                budget = budgets.get(discipline.id)
                if not (teachers or need_rows or budget):
                    continue
                results.append(cls._line(row_id, school.id, discipline.id, need_rows, teachers,
                                         round((budget.allocated_hsa or 0.0) * 60) if budget else 0))
        return results

    @classmethod
    def _line(cls, row_id: int, school_id: int, discipline_id: int, need_rows: list, teachers: list, allocated_hsa_minutes: int) -> "TrmdLine":
        def_teachers = [t for t in teachers if not t.is_temporary_support]
        temp_teachers = [t for t in teachers if t.is_temporary_support]
        need_raw_duration_minutes = sum(r.raw_need_weekly_duration_minutes for r in need_rows)
        need_weighted_duration_minutes = sum(r.weighted_need_weekly_duration_minutes for r in need_rows)

        share = {t.id: t.durations_for_discipline(discipline_id) for t in teachers}
        are_duration_minutes = sum(share[t.id]["are_duration_minutes"] for t in teachers)
        imp_duration_minutes = sum(share[t.id]["particular_mission_duration_minutes"] for t in teachers)

        def_teached_duration_minutes = sum(share[t.id]["discipline_duration_minutes"] - share[t.id]["ara_duration_minutes"] for t in def_teachers)
        def_given_duration_minutes = sum(share[t.id]["other_school_duration_minutes"] for t in def_teachers)

        temp_teached_duration_minutes = sum(share[t.id]["discipline_duration_minutes"] - share[t.id]["ara_duration_minutes"] for t in temp_teachers)
        temp_given_duration_minutes = sum(share[t.id]["other_school_duration_minutes"] for t in temp_teachers)

        total_needs = need_weighted_duration_minutes + are_duration_minutes
        def_gap_duration_minutes = def_teached_duration_minutes - def_given_duration_minutes - total_needs
        total_ressource_duration_minutes = (
            (def_teached_duration_minutes - def_given_duration_minutes)
            + (temp_teached_duration_minutes - temp_given_duration_minutes)
        )
        total_gap_duration_minutes = max(0, total_ressource_duration_minutes - total_needs)
        total_hsa_duration_minutes = max(0, total_needs - total_ressource_duration_minutes)

        return cls(
            id=row_id,
            school_id=school_id,
            discipline_id=discipline_id,
            need_ids=[r.id for r in need_rows],
            def_teacher_ids=[t.id for t in def_teachers],
            temp_teacher_ids=[t.id for t in temp_teachers],
            need_raw_duration_minutes=need_raw_duration_minutes,
            need_weighted_duration_minutes=need_weighted_duration_minutes,
            are_duration_minutes=are_duration_minutes,
            total_needs=total_needs,
            def_teacher_count=len(def_teachers),
            def_teached_duration_minutes=def_teached_duration_minutes,
            def_given_duration_minutes=def_given_duration_minutes,
            def_gap_duration_minutes=def_gap_duration_minutes,
            temp_teacher_count=len(temp_teachers),
            temp_teached_duration_minutes=temp_teached_duration_minutes,
            temp_given_duration_minutes=temp_given_duration_minutes,
            total_ressource_duration_minutes=total_ressource_duration_minutes,
            total_gap_duration_minutes=total_gap_duration_minutes,
            total_hsa_duration_minutes=total_hsa_duration_minutes,
            imp_duration_minutes=imp_duration_minutes,
            allocated_hsa_duration_minutes=allocated_hsa_minutes,
        )
