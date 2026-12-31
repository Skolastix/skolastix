"""
Assistant « Répartir les élèves dans les groupes » (spec.md § 4octies, second temps des groupes de
spécialité ; proposition_pre_rentree.md, décision 4, lot 4, étape 4). Trois étapes : niveau, aperçu,
résultat ; l'aperçu et la répartition partagent le même calcul (`_compute_specialty_plan`).

Jusqu'au 2026-12-30, cet assistant (« Générer les groupes de spécialité ») créait tout d'un coup —
groupes, parties de classe, élèves et services —, après l'affectation des élèves aux classes. Les
groupes et leurs services sont désormais créés au premier temps, avant les classes, par « Créer les
groupes » (wizards/specialty_group_creation.py) ; cet assistant ne crée plus ni groupe ni service :
il **répartit les élèves** de chaque spécialité dans les groupes existants, sans dépasser leur
effectif prévu, et crée à ce moment les parties de classe (une par classe et par groupe, dans la
partition de la spécialité de chaque classe) qui composent les groupes.

Mode « minimisant les liens » (architecture.md § 21.A) : aucun alignement n'est précalculé, la
non-collision entre spécialités d'un même élève repose sur les liens entre parties de classe
(ClassPartLink) et sur le moteur. Relancer remplace la répartition précédente de la spécialité.
"""
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.html_text import esc, warnings_html
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.base_school.models.group import (
    ClassPart,
    Group,
    Partition,
    ensure_specialty_class_parts,
    find_or_create_specialty_partition,
    partition_code,
)
from backend.app.modules.base_school.models.mef import Mef
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.timetable_preparation.models.specialty_group_config import SpecialtyGroupConfig


def _distribute(students: list[Student], capacities: list[int]) -> tuple[list[list[Student]], list[Student]]:
    """
    Répartit les élèves d'une spécialité dans les groupes, sans dépasser leur effectif prévu, en
    gardant autant que possible les élèves d'une même classe ensemble (moins de parties de classe,
    donc moins de liens entre parties) : classes par effectif décroissant, chacune versée dans le
    groupe qui la contient déjà puis dans celui qui a le plus de place. Rend les groupes remplis et
    les élèves restés sans place (capacité totale insuffisante).
    """
    bins: list[list[Student]] = [[] for _ in capacities]
    remaining = list(capacities)
    by_division: dict[int, list[Student]] = {}
    for student in sorted(students, key=lambda s: s.id):
        # Élèves sans classe écartés en amont (`_compute_specialty_plan`).
        assert student.division_id is not None
        by_division.setdefault(student.division_id, []).append(student)
    unplaced: list[Student] = []
    for division_id, division_students in sorted(by_division.items(), key=lambda item: (-len(item[1]), item[0])):
        queue = list(division_students)
        while queue:
            candidates = [i for i, room in enumerate(remaining) if room > 0]
            if not candidates:
                unplaced.extend(queue)
                break
            holding = [i for i in candidates if any(s.division_id == division_id for s in bins[i])]
            index = max(holding or candidates, key=lambda i: (remaining[i], -i))
            take = min(remaining[index], len(queue))
            bins[index].extend(queue[:take])
            remaining[index] -= take
            queue = queue[take:]
    return bins, unplaced


def _compute_specialty_plan(db: Session, ref_grade_id: int) -> dict:
    """
    Plan de répartition d'un niveau, sans rien écrire en base — utilisé à la fois par rpc_preview
    (aperçu) et rpc_generate (exécution), pour que l'aperçu et la répartition ne divergent jamais.
    """
    ref_grade = db.get(RefGrade, ref_grade_id)
    if not ref_grade or not ref_grade.specialty_choice_limit:
        raise ValueError(
            _("Ce niveau n'est pas configuré pour les enseignements de spécialité "
            "(le champ 'Plafond de vœux de spécialité' du niveau n'est pas défini).")
        )

    students = db.query(Student).join(Mef, Student.mef_id == Mef.id).filter(Mef.ref_grade_id == ref_grade_id).all()
    # Un élève sans classe (spec.md §6ter) ne peut pas entrer dans une partie de classe : il est
    # laissé de côté, et signalé, jusqu'à ce que « Affecter les élèves aux classes » le place.
    without_division = [s for s in students if s.division_id is None]
    students = [s for s in students if s.division_id is not None]

    subject_students: dict[int, list[Student]] = {}
    for student in students:
        for choice in sorted(student.specialty_choices, key=lambda c: c.rank):
            # Depuis l'import SIECLE, un vœu peut porter une langue ou une option facultative :
            # seules les matières de spécialité ont des groupes de spécialité.
            if choice.subject is not None and choice.subject.is_specialty:
                subject_students.setdefault(choice.subject_id, []).append(student)

    warnings: list[str] = []
    if without_division:
        count = len(without_division)
        warnings.append(ngettext(
            "{count} élève(s) de ce niveau n'ont pas encore de classe : ils ne sont pas répartis dans "
            "les groupes. Lancez d'abord « Affecter les élèves aux classes ».",
            "{count} élève(s) de ce niveau n'ont pas encore de classe : ils ne sont pas répartis dans "
            "les groupes. Lancez d'abord « Affecter les élèves aux classes ».",
            count, count=count,
        ))

    specialties: list[dict] = []
    for subject_id, subj_students in sorted(subject_students.items()):
        subject = db.get(Subject, subject_id)
        subject_label = subject.name if subject else str(subject_id)
        config = db.query(SpecialtyGroupConfig).filter(
            SpecialtyGroupConfig.subject_id == subject_id,
            SpecialtyGroupConfig.ref_grade_id == ref_grade_id,
        ).first()
        groups = db.query(Group).filter(Group.id.in_(config.group_ids)).order_by(Group.id).all() if config else []
        if not groups:
            warnings.append(ngettext(
                "« {subject} » : aucun groupe — {count} vœu non servi. Créez d'abord les groupes "
                "(1. Besoins › Groupes de spécialité).",
                "« {subject} » : aucun groupe — {count} vœux non servis. Créez d'abord les groupes "
                "(1. Besoins › Groupes de spécialité).",
                len(subj_students), subject=subject_label, count=len(subj_students),
            ))
            continue
        bins, unplaced = _distribute(subj_students, [group.student_count for group in groups])
        if unplaced:
            warnings.append(ngettext(
                "« {subject} » : {count} élève sans place (effectifs prévus des groupes atteints).",
                "« {subject} » : {count} élèves sans place (effectifs prévus des groupes atteints).",
                len(unplaced), subject=subject_label, count=len(unplaced),
            ))
        specialties.append({"subject": subject, "groups": groups, "bins": bins, "unplaced": unplaced})

    return {"ref_grade": ref_grade, "specialties": specialties, "warnings": warnings}


def _existing_specialty_partition(db: Session, division_id: int, subject: Subject):
    """La partition de cette spécialité dans cette classe, sans la créer (même code déterministe que
    find_or_create_specialty_partition)."""
    code = partition_code(db, division_id, f"SPEC_{subject.code}")
    return db.query(Partition).filter(Partition.division_id == division_id, Partition.code == code).first()


def _clear_part(db: Session, part: ClassPart) -> None:
    """Retire les élèves d'une partie de classe. `ClassPart.students` est en lecture seule : les
    inscriptions sont des liens datés (StudentClassPartLink). En pré-rentrée, une répartition
    relancée remplace la précédente, elle n'en fait pas l'historique : les liens ouverts sont
    supprimés, pas clos (clore puis rouvrir le même jour heurterait l'unicité partie / élève /
    date de début)."""
    for link in list(part.student_links):
        if link.end_date is None:
            link.delete(db)


def _apply_specialty_plan(db: Session, plan: dict, remove_empty_parts: bool = True) -> dict:
    placed = parts_removed = 0
    grade_division_ids = {
        division_id for (division_id,) in
        db.query(Student.division_id).join(Mef, Student.mef_id == Mef.id)
        .filter(Mef.ref_grade_id == plan["ref_grade"].id, Student.division_id.isnot(None)).distinct()
    }
    for specialty in plan["specialties"]:
        subject, groups, bins = specialty["subject"], specialty["groups"], specialty["bins"]
        with_students = {s.division_id for bucket in bins for s in bucket}

        # Relancer remplace : on vide d'abord les parties de la partition de cette spécialité dans
        # chaque classe du niveau qui en a une — un élève ne peut pas être dans deux parties d'une
        # même partition (Student._check_coherence_when_active).
        partitions: dict[int, list[ClassPart]] = {}
        for division_id in sorted(grade_division_ids | with_students):
            partition = (find_or_create_specialty_partition(db, division_id, subject) if division_id in with_students
                         else _existing_specialty_partition(db, division_id, subject))
            if partition is None:
                continue
            parts = ensure_specialty_class_parts(db, partition, subject, len(groups)) if division_id in with_students \
                else db.query(ClassPart).filter(ClassPart.partition_id == partition.id).order_by(ClassPart.id).all()
            for part in parts:
                _clear_part(db, part)
            partitions[division_id] = parts

        # Chaque groupe est composé des parties de classe (une par classe) de ses élèves.
        for index, (group, bucket) in enumerate(zip(groups, bins)):
            by_division: dict[int, list[int]] = {}
            for student in bucket:
                by_division.setdefault(student.division_id, []).append(student.id)
            part_ids = []
            for division_id, student_ids in sorted(by_division.items()):
                part = partitions[division_id][index]
                for student_id in student_ids:
                    StudentClassPartLink.create(db, {"student_id": student_id, "class_part_id": part.id, "begin_date": date.today()})
                part_ids.append(part.id)
                placed += len(student_ids)
            group.update(db, {"class_part_ids": part_ids})

        if remove_empty_parts:
            for parts in partitions.values():
                for part in parts:
                    current = db.get(ClassPart, part.id)
                    if current is not None:
                        db.refresh(current)
                    if current is not None and not current.students and not current.groups and not current._is_in_use(db):
                        current.delete(db)
                        parts_removed += 1
    return {"placed": placed, "parts_removed": parts_removed, "warnings": plan["warnings"]}


def _render_groups_rows(plan: dict, db: Session) -> list[dict]:
    rows = []
    for i, specialty in enumerate(plan["specialties"]):
        subject = specialty["subject"]
        rows.append({
            "id": i,
            "subject_label": subject.name if subject else "",
            "group_count": len(specialty["groups"]),
            "capacity": sum(group.student_count for group in specialty["groups"]),
            "placed": sum(len(bucket) for bucket in specialty["bins"]),
            "unplaced": len(specialty["unplaced"]),
            "division_count": len({s.division_id for bucket in specialty["bins"] for s in bucket}),
        })
    return rows


class WizardSpecialtyGroupGeneration(TransientModel):
    """Enregistrement singleton (id=1 fixe, pas de liste), voir ui.json."""
    __tablename__ = "wizard_specialty_group_generations"
    _fields = ["id", "ref_grade_id", "remove_empty_parts", "remove_optional_links", "info_html", "warnings_html", "groups_rows", "result_html"]
    _field_info = {
        "ref_grade_id": {"label": N_("Niveau"), "type": "select", "resource": "ref_grades"},
        "remove_empty_parts": {"label": N_("Supprimer les parties de classe restées vides"), "type": "boolean"},
        "remove_optional_links": {"label": N_("Supprimer ensuite les liens facultatifs des classes du niveau"), "type": "boolean"},
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "warnings_html": {"type": "html", "label": " ", "readOnly": True},
        "groups_rows": {"label": N_("Répartition par spécialité"), "type": "text", "widget": "list_preview", "readOnly": True},
        "result_html": {"type": "html", "label": " ", "readOnly": True},
    }
    __actions__ = [{
        "id": "generate_specialty_groups",
        "label": N_("Répartir les élèves dans les groupes"),
        "type": "wizard",
        "steps": [
            {
                "id": "select",
                "title": N_("1. Niveau"),
                "fields": [
                    {"key": "info_html", "type": "html", "label": " "},
                    {"key": "ref_grade_id", "label": N_("Niveau"), "type": "select", "resource": "ref_grades"},
                ],
                "submitLabel": N_("Prévisualiser"),
                "rpc": "rpc_preview",
                "rpcParams": {"ref_grade_id": "ref_grade_id"},
            },
            {
                "id": "review",
                "title": N_("2. Aperçu"),
                "fields": [
                    {"key": "warnings_html", "type": "html", "label": " "},
                    {
                        "key": "groups_rows", "label": N_("Répartition par spécialité"), "type": "text",
                        "widget": "list_preview", "fullWidth": True,
                        "widgetParams": {
                            "columns": [
                                {"key": "subject_label", "label": N_("Spécialité"), "width": 200},
                                {"key": "group_count", "label": N_("Groupes"), "width": 80},
                                {"key": "capacity", "label": N_("Effectif prévu"), "width": 110},
                                {"key": "placed", "label": N_("Élèves répartis"), "width": 110},
                                {"key": "unplaced", "label": N_("Sans place"), "width": 90},
                                {"key": "division_count", "label": N_("Classes concernées"), "width": 130},
                            ],
                            "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
                        },
                    },
                    {"key": "remove_empty_parts", "label": N_("Supprimer les parties de classe restées vides"), "type": "boolean"},
                    # Comme EDT après « Affecter les élèves aux groupes » : une fois les élèves en
                    # place, les liens sans élève commun peuvent tomber (base_school,
                    # wizards/optional_link_removal.py). Décochée : c'est un choix de l'utilisateur.
                    {"key": "remove_optional_links", "label": N_("Supprimer ensuite les liens facultatifs des classes du niveau"), "type": "boolean"},
                ],
                "submitLabel": N_("Répartir les élèves"),
                "rpc": "rpc_generate",
                "rpcParams": {"ref_grade_id": "ref_grade_id", "remove_empty_parts": "remove_empty_parts",
                              "remove_optional_links": "remove_optional_links"},
            },
            {
                "id": "result",
                "title": N_("3. Résultat"),
                "isLast": True,
                "fields": [{"key": "result_html", "type": "html", "label": " "}],
                "submitLabel": N_("Fermer"),
            },
        ],
    }]

    def __init__(self, id, ref_grade_id=None, remove_empty_parts=True, remove_optional_links=False, info_html=None, warnings_html=None, groups_rows=None, result_html=None):
        self.id = id
        self.ref_grade_id = ref_grade_id
        self.remove_empty_parts = remove_empty_parts
        self.remove_optional_links = remove_optional_links
        self.info_html = info_html
        self.warnings_html = warnings_html
        self.groups_rows = groups_rows or []
        self.result_html = result_html

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        html = "<p>" + _(
            "Répartit les élèves du niveau dans les groupes de spécialité déjà créés (1. Besoins › "
            "Groupes de spécialité), selon leurs vœux et sans dépasser l'effectif prévu de chaque "
            "groupe. À lancer une fois les élèves affectés à leurs classes. Relancer remplace la "
            "répartition précédente."
        ) + "</p>"
        return [cls(id=1, info_html=html)]

    @requires_access("write")
    def rpc_preview(self, db: Session, ref_grade_id: int) -> dict:
        """Dry-run : ne modifie rien en base (voir _compute_specialty_plan)."""
        plan = _compute_specialty_plan(db, ref_grade_id)
        return {"warnings_html": warnings_html(plan["warnings"]), "groups_rows": _render_groups_rows(plan, db)}

    @requires_access("write")
    def rpc_generate(self, db: Session, ref_grade_id: int, remove_empty_parts: bool = True, remove_optional_links: bool = False) -> dict:
        plan = _compute_specialty_plan(db, ref_grade_id)
        result = _apply_specialty_plan(db, plan, remove_empty_parts=bool(remove_empty_parts))
        html = "<p>" + esc(ngettext(
            "{count} vœu servi : élève placé dans un groupe.", "{count} vœux servis : élèves placés dans leurs groupes.",
            result["placed"], count=result["placed"],
        )) + "</p>"
        if result["parts_removed"]:
            html += "<p>" + esc(ngettext(
                "{count} partie de classe restée vide supprimée.", "{count} parties de classe restées vides supprimées.",
                result["parts_removed"], count=result["parts_removed"],
            )) + "</p>"
        if remove_optional_links:
            from backend.app.modules.base_school.wizards.optional_link_removal import (
                remove_optional_links as remove_links,
            )
            division_ids = {division_id for (division_id,) in db.query(Student.division_id).join(Mef, Student.mef_id == Mef.id)
                            .filter(Mef.ref_grade_id == ref_grade_id, Student.division_id.isnot(None)).distinct()}
            removed = remove_links(db, division_ids)
            html += "<p>" + esc(ngettext("{count} lien facultatif ôté.", "{count} liens facultatifs ôtés.", removed, count=removed)) + "</p>"
        if result["warnings"]:
            html += warnings_html(result["warnings"])
        return {"result_html": html, "mutated_resources": ["groups", "partitions", "class_parts", "class_part_links", "students", "specialty_group_configs"]}
