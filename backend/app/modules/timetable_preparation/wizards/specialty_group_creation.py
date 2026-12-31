"""
Assistant « Créer les groupes » (spec.md § 4octies, premier temps des groupes de spécialité ;
proposition_pre_rentree.md, décision 4, lot 4, étape 3).

Ouvert depuis le menu Actions de l'écran « 1. Besoins › Groupes de spécialité », sur les lignes de
seuils sélectionnées (action `bulk_wizard` de SpecialtyGroupConfig, `active_ids`). Pour chaque ligne,
il crée les groupes nécessaires, **vides** (aucune partie de classe : les élèves y entrent au second
temps, « Répartir les élèves dans les groupes »), chacun avec son effectif prévu et **un service de
groupe**, rattaché à la ligne de MEF de la spécialité passée à « pas de service par classe » — le
besoin est ainsi chiffré dans le TRMD dès la phase 1, sans aucun service en classe entière (cause 1
du double comptage, constat C7).

Relancer sur une spécialité qui a déjà des groupes les **remplace**, comme EDT (« les groupes et
parties créés lors d'une génération précédente seront supprimés ») : l'aperçu annonce ce qui
disparaît — groupes, élèves déjà rangés, cours déjà générés, dont placés — et rien n'est ajouté en
double (cause 2).
"""

from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.html_text import esc, warnings_html
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.timetable_preparation.models.specialty_group_config import (
    SpecialtyGroupConfig,
    default_specialty_group_minutes,
)

INTRO = N_(
    "<p>Crée, pour chaque spécialité sélectionnée, les groupes nécessaires, <b>vides</b>, avec leur "
    "effectif prévu et un service chacun : le besoin compte dans le TRMD dès maintenant. Les élèves "
    "y entreront plus tard, avec « Répartir les élèves dans les groupes » (2. Élèves).</p>"
    "<p>Une spécialité qui a déjà des groupes les voit <b>remplacés</b> : l'aperçu dit ce qui "
    "disparaît.</p>"
)


def _group_sizes(config: SpecialtyGroupConfig) -> list[int]:
    """Effectif prévu de chaque groupe : les vœux répartis au plus juste, jamais au-delà du seuil."""
    count = config.groups_needed
    if not count:
        return []
    served = min(config.wish_count, count * config.max_students_per_group)
    base, extra = divmod(served, count)
    return [base + (1 if i < extra else 0) for i in range(count)]


def _existing_footprint(db: Session, group_ids: list[int]) -> dict:
    """Ce que remplacer ces groupes fait disparaître : élèves répartis, cours générés, dont placés."""
    from backend.app.modules.base_school.models.group import Group
    from backend.app.modules.timetable_base.models.course import Course
    if not group_ids:
        return {"groups": 0, "students": 0, "courses": [], "placed": []}
    groups = db.query(Group).filter(Group.id.in_(group_ids)).all()
    students = {student.id for group in groups for part in group.class_parts for student in part.students}
    courses = db.query(Course).filter(Course.groups.any(Group.id.in_(group_ids))).all()
    return {
        "groups": len(groups),
        "students": len(students),
        "courses": courses,
        "placed": [course for course in courses if course.timeslot_id is not None],
    }


def _preview_rows(db: Session, configs: list[SpecialtyGroupConfig]) -> list[dict]:
    rows = []
    for config in configs:
        footprint = _existing_footprint(db, config.group_ids)
        sizes = _group_sizes(config)
        rows.append({
            "id": config.id,
            "subject_label": config.subject.name if config.subject else "",
            "grade_label": config.ref_grade.name if config.ref_grade else "",
            "groups_to_create": len(sizes),
            "planned_sizes": " · ".join(str(size) for size in sizes),
            "replaced_groups": footprint["groups"],
            "students_removed": footprint["students"],
            "courses_removed": len(footprint["courses"]),
            "placed_courses_removed": len(footprint["placed"]),
        })
    return rows


def _preview_warnings(db: Session, configs: list[SpecialtyGroupConfig]) -> list[str]:
    warnings = []
    for config in configs:
        label = config.subject.name if config.subject else str(config.subject_id)
        if not config.groups_needed:
            warnings.append(_("« {subject} » ({grade}) : aucun vœu, aucun groupe ne sera créé.",
                              subject=label, grade=config.ref_grade.name if config.ref_grade else ""))
        if config.unserved_wish_count:
            warnings.append(ngettext(
                "« {subject} » : {count} vœu dépasse la capacité des groupes (nombre de groupes plafonné).",
                "« {subject} » : {count} vœux dépassent la capacité des groupes (nombre de groupes plafonné).",
                config.unserved_wish_count, subject=label, count=config.unserved_wish_count,
            ))
        placed = _existing_footprint(db, config.group_ids)["placed"]
        if placed:
            names = ", ".join(course.display_name for course in placed[:5])
            more = len(placed) - 5
            warnings.append(ngettext(
                "« {subject} » : {count} cours déjà placé disparaîtra ({names}{more}).",
                "« {subject} » : {count} cours déjà placés disparaîtront ({names}{more}).",
                len(placed), subject=label, count=len(placed), names=names,
                more=_(" et {count} autres", count=more) if more > 0 else "",
            ))
    return warnings


def _remove_groups(db: Session, group_ids: list[int]) -> None:
    """Retire des groupes de spécialité : leurs cours, leurs services, leurs parties de classe."""
    from backend.app.modules.base_school.models.group import ClassPart, Group
    from backend.app.modules.base_school.models.service import Service
    from backend.app.modules.timetable_base.models.course import Course
    if not group_ids:
        return
    for service in db.query(Service).filter(Service.group_id.in_(group_ids)).all():
        service.delete(db)
    for course in db.query(Course).filter(Course.groups.any(Group.id.in_(group_ids)), Course.parent_id.is_(None)).all():
        course.delete(db)
    for group in db.query(Group).filter(Group.id.in_(group_ids)).all():
        parts = list(group.class_parts)
        group.delete(db)
        for part in parts:
            if db.get(ClassPart, part.id) is not None and not part.groups:
                part.delete(db)


def _mef_line_for(db: Session, config: SpecialtyGroupConfig):
    """
    Ligne de MEF qui porte les services de groupe de la spécialité : celle du MEF le plus demandé
    du niveau (un groupe de spécialité réunit en pratique les élèves d'un seul MEF par niveau),
    créée au besoin, et passée à « pas de service par classe » (ses services de classe existants
    passent à 0 h, spec.md § 4bis).
    """
    from sqlalchemy import func

    from backend.app.modules.base_school.models.mef import Mef, MefService
    from backend.app.modules.base_school.models.student import Student, StudentSpecialtyChoice
    ranked = (
        db.query(Student.mef_id, func.count(StudentSpecialtyChoice.id))
        .join(StudentSpecialtyChoice, StudentSpecialtyChoice.student_id == Student.id)
        .join(Mef, Student.mef_id == Mef.id)
        .filter(StudentSpecialtyChoice.subject_id == config.subject_id, Mef.ref_grade_id == config.ref_grade_id)
        .group_by(Student.mef_id).order_by(func.count(StudentSpecialtyChoice.id).desc(), Student.mef_id)
        .first()
    )
    mef_id = ranked[0] if ranked else db.query(Mef.id).filter(Mef.ref_grade_id == config.ref_grade_id).order_by(Mef.id).scalar()
    if mef_id is None:
        raise ValueError(_("Aucun MEF au niveau {grade} : impossible de rattacher les groupes de « {subject} ».",
                           grade=config.ref_grade.name, subject=config.subject.name))
    line = db.query(MefService).filter(MefService.mef_id == mef_id, MefService.subject_id == config.subject_id).first()
    if line is None:
        return MefService.create(db, {
            "mef_id": mef_id, "subject_id": config.subject_id, "discipline_id": config.subject.discipline_id,
            "generates_class_services": False,
            "weekly_duration_full_class_minutes": default_specialty_group_minutes(config.ref_grade),
        })
    if line.generates_class_services:
        line.update(db, {"generates_class_services": False})
    return line


def create_specialty_groups(db: Session, configs: list[SpecialtyGroupConfig]) -> dict:
    """Crée (ou remplace) les groupes des lignes de seuils : voir la docstring du module."""
    from backend.app.modules.base_school.models.group import Group, compute_group_name
    from backend.app.modules.base_school.models.service import Service
    created_groups = created_services = replaced_groups = 0
    for config in configs:
        old_ids = config.group_ids
        replaced_groups += len(old_ids)
        _remove_groups(db, old_ids)
        sizes = _group_sizes(config)
        if not sizes:
            continue
        line = _mef_line_for(db, config)
        for index, size in enumerate(sizes, start=1):
            group = Group.create(db, {
                "name": compute_group_name(db, None, config.subject_id, []),
                "long_name": _("{subject} — groupe {number} ({grade})", subject=config.subject.name,
                               number=index, grade=config.ref_grade.name)[:100],
                "student_count": size,
                # Pas « généré par le système » : vide jusqu'au second temps, il serait sinon effacé
                # par le nettoyage des groupes sans partie de classe (cleanup_orphaned_group) dès
                # qu'un cours qui le vise disparaît. Il est géré par l'écran des spécialités.
                "is_system_generated": False,
            })
            created_groups += 1
            vals = {"mef_service_id": line.id, "group_id": group.id, "student_count": size}
            for field in Service._MEF_SERVICE_MIRROR_FIELDS:
                vals[field] = getattr(line, field)
            Service.create(db, vals)
            created_services += 1
    return {"created_groups": created_groups, "created_services": created_services, "replaced_groups": replaced_groups}


class WizardSpecialtyGroupCreation(TransientModel):
    """Enregistrement singleton (id=1), ouvert sur une sélection de lignes de seuils."""
    __tablename__ = "wizard_specialty_group_creations"
    _fields = ["id", "info_html", "warnings_html", "preview_rows", "result_html"]
    _field_info = {
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "warnings_html": {"type": "html", "label": " ", "readOnly": True},
        "preview_rows": {"label": N_("Groupes à créer"), "type": "text", "widget": "list_preview", "readOnly": True},
        "result_html": {"type": "html", "label": " ", "readOnly": True},
    }
    __actions__ = [{
        "id": "create_specialty_groups",
        "label": N_("Créer les groupes"),
        "type": "wizard",
        "steps": [
            {
                "id": "intro",
                "title": N_("Présentation"),
                "fields": [{"key": "info_html", "type": "html", "label": None}],
                "submitLabel": N_("Prévisualiser"),
                "rpc": "rpc_preview",
                "rpcParams": {"config_ids": "active_ids"},
            },
            {
                "id": "review",
                "title": N_("Aperçu"),
                "fields": [
                    {"key": "warnings_html", "type": "html", "label": None},
                    {
                        "key": "preview_rows", "label": N_("Groupes à créer"), "type": "text",
                        "widget": "list_preview", "fullWidth": True,
                        "widgetParams": {
                            "columns": [
                                {"key": "subject_label", "label": N_("Spécialité"), "width": 200},
                                {"key": "grade_label", "label": N_("Niveau"), "width": 100},
                                {"key": "groups_to_create", "label": N_("Groupes à créer"), "width": 120},
                                {"key": "planned_sizes", "label": N_("Effectifs prévus"), "width": 140},
                                {"key": "replaced_groups", "label": N_("Groupes remplacés"), "width": 130},
                                {"key": "students_removed", "label": N_("Élèves retirés"), "width": 110},
                                {"key": "courses_removed", "label": N_("Cours retirés"), "width": 110},
                                {"key": "placed_courses_removed", "label": N_("dont placés"), "width": 100},
                            ],
                            "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
                        },
                    },
                ],
                "submitLabel": N_("Créer les groupes"),
                "rpc": "rpc_create",
                "rpcParams": {"config_ids": "active_ids"},
            },
            {
                "id": "result",
                "title": N_("Résultat"),
                "isLast": True,
                "fields": [{"key": "result_html", "type": "html", "label": None}],
                "submitLabel": N_("Fermer"),
            },
        ],
    }]

    def __init__(self, id=1, info_html="", warnings_html="", preview_rows=None, result_html=""):
        self.id = id
        self.info_html = info_html
        self.warnings_html = warnings_html
        self.preview_rows = preview_rows or []
        self.result_html = result_html

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        return [cls(id=1, info_html=_(INTRO))]

    @staticmethod
    def _configs(db: Session, config_ids) -> list[SpecialtyGroupConfig]:
        if not config_ids:
            raise ValueError(_("Sélectionnez au moins une spécialité dans la liste."))
        return db.query(SpecialtyGroupConfig).filter(SpecialtyGroupConfig.id.in_(config_ids)).order_by(SpecialtyGroupConfig.id).all()

    @requires_access("read")
    def rpc_preview(self, db: Session, config_ids=None, **kwargs) -> dict:
        configs = self._configs(db, config_ids)
        return {
            "warnings_html": warnings_html(_preview_warnings(db, configs)),
            "preview_rows": _preview_rows(db, configs),
        }

    @requires_access("write")
    def rpc_create(self, db: Session, config_ids=None, **kwargs) -> dict:
        configs = self._configs(db, config_ids)
        result = create_specialty_groups(db, configs)
        lines = [
            ngettext("{count} groupe créé, avec son service.", "{count} groupes créés, chacun avec son service.",
                     result["created_groups"], count=result["created_groups"]),
        ]
        if result["replaced_groups"]:
            lines.append(ngettext("{count} groupe précédent remplacé.", "{count} groupes précédents remplacés.",
                                  result["replaced_groups"], count=result["replaced_groups"]))
        lines.append(_("Les élèves y entreront avec « Répartir les élèves dans les groupes » (2. Élèves)."))
        return {
            "result_html": "".join(f"<p>{esc(line)}</p>" for line in lines),
            "mutated_resources": ["specialty_group_configs", "groups", "services", "mef_services", "courses"],
        }
