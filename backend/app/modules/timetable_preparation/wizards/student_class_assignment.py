"""
Wizard « Affecter les élèves aux classes » (Pré-rentrée) — sur le modèle du moteur EDT/Index
Éducation (voir la comparaison UnDeuxTemps/EDT/Charlemagne menée en amont) : une liste de critères
pondérés, chacun réglable en mode « Répartir » (dispersion, hétérogénéité recherchée) ou
« Regrouper » (concentration), plus des contraintes nominatives dures (StudentGroupingConstraint,
regrouper/séparer certains élèves). Même patron TransientModel + __actions__ à 3 étapes que
wizard_specialty_group_generation.py.

Portée v1 :
- Périmètre = tous les élèves dont le MEF appartient au RefGrade sélectionné (comme le wizard de
  spécialités), réaffectés parmi les Divisions déjà liées à ces MEF via MefDivision — ce wizard ne
  crée AUCUNE division, il suppose la structure de classes déjà posée (Pré-rentrée > MEF).
- 9 critères fixes (Sexe, Redoublant, Résultats scolaires, Assiduité, Comportement, Établissement
  d'origine, Ville, Ancienne classe, Projet d'accompagnement) — Âge et Options/spécialités sont
  volontairement exclus de cette première itération (les spécialités ont déjà leur propre wizard,
  orthogonal, sur Group/ClassPart plutôt que sur Division).
- Algorithme glouton (même famille que le bin-packing round-robin de la génération des groupes de
  spécialité) : traite d'abord les contraintes GROUP (fusionnées par union-find en « unités »),
  puis chaque unité restante dans l'ordre le plus contraint d'abord, en choisissant à chaque fois
  la division qui maximise un score pondéré (proportion d'élèves de même « case » de critère déjà
  présents, en plus ou en moins selon le mode). Ni solveur combinatoire global, ni verrouillage
  élève par élève post-calcul (chantier ultérieur, comme chez les trois logiciels comparés).
"""
from typing import TYPE_CHECKING, Optional

from sqlalchemy.orm import Session

from backend.app.core.html_text import esc, warnings_html
from backend.app.core.i18n import N_, _, ngettext
from backend.app.core.models.base import TransientModel, requires_access
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.timetable_preparation.models.student_grouping_constraint import (
    StudentGroupingConstraint,
    StudentGroupingConstraintType,
)

if TYPE_CHECKING:
    # Vu avec ce que ce module ajoute au modèle (core/modules/extension.py, « Typage »).
    from backend.app.modules.timetable_preparation.models.student import StudentPlanning as Student
else:
    from backend.app.modules.base_school.models.student import Student

CRITERION_MODE_OPTIONS = [
    {"value": "ignore", "label": N_("Ignorer")},
    {"value": "spread_1", "label": N_("Répartir (poids faible)")},
    {"value": "spread_2", "label": N_("Répartir (poids moyen)")},
    {"value": "spread_3", "label": N_("Répartir (poids fort)")},
    {"value": "group_1", "label": N_("Regrouper (poids faible)")},
    {"value": "group_2", "label": N_("Regrouper (poids moyen)")},
    {"value": "group_3", "label": N_("Regrouper (poids fort)")},
]

# (clé du critère, libellé, valeur par défaut)
CRITERIA = [
    ("gender", "Sexe", "spread_2"),
    ("doublement", "Redoublant", "spread_2"),
    ("academic_score", "Résultats scolaires", "spread_2"),
    ("attendance_score", "Assiduité", "spread_2"),
    ("behavior_score", "Comportement", "spread_2"),
    ("last_year_school", "Établissement d'origine", "ignore"),
    ("criterion_city", "Ville", "ignore"),
    ("last_year_level", "Ancienne classe", "ignore"),
    ("accompaniment", "Projet d'accompagnement", "spread_1"),
]
CRITERIA_KEYS = [key for key, _, _ in CRITERIA]


def _decode_mode(raw: Optional[str]):
    """« ignore »/None -> None (critère inactif) ; « spread_2 »/« group_3 » -> (mode, poids)."""
    if not raw or raw == "ignore":
        return None
    mode, _, weight_str = raw.partition("_")
    try:
        weight = int(weight_str)
    except ValueError:
        weight = 1
    return (mode, weight)


def _score_band(value: Optional[int]) -> str:
    if value is None:
        return "non_evalue"
    if value <= 4:
        return "faible"
    if value <= 7:
        return "moyen"
    return "eleve"


def _student_buckets(student: Student) -> dict:
    """« Case » de chaque critère pour cet élève — valeur catégorielle comparable entre élèves,
    y compris pour les critères numériques (bandes faible/moyen/élevé)."""
    return {
        "gender": student.gender.value if student.gender else "NA",
        "doublement": "oui" if student.doublement else "non",
        "academic_score": _score_band(student.academic_score),
        "attendance_score": _score_band(student.attendance_score),
        "behavior_score": _score_band(student.behavior_score),
        "last_year_school": student.last_year_school_id or "NA",
        "criterion_city": student.criterion_city_id or "NA",
        "last_year_level": student.last_year_level or "NA",
        "accompaniment": "oui" if student.accompaniment_projects else "non",
    }


def _load_units_and_separations(db: Session, candidate_ids: set) -> tuple:
    """
    Fusionne les contraintes GROUP par union-find en « unités » d'élèves devant obligatoirement
    partager la même division, et construit l'adjacence des paires devant obligatoirement être
    séparées (contraintes SEPARATE). Une contrainte dont moins de 2 membres appartiennent au
    périmètre sélectionné est ignorée (avec avertissement si elle en perd au moins un).
    """
    parent = {sid: sid for sid in candidate_ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    warnings = []
    separate_pairs = set()
    for constraint in db.query(StudentGroupingConstraint).all():
        member_ids = [s.id for s in constraint.students]
        in_pool = [mid for mid in member_ids if mid in candidate_ids]
        if len(in_pool) < 2:
            continue
        if len(in_pool) != len(member_ids):
            warnings.append(_(
                "Contrainte « {name} » : seuls {in_level}/{total} élève(s) appartiennent au niveau "
                "sélectionné, les autres sont ignorés.",
                name=constraint.name, in_level=len(in_pool), total=len(member_ids),
            ))
        if constraint.constraint_type == StudentGroupingConstraintType.GROUP:
            for other in in_pool[1:]:
                union(in_pool[0], other)
        else:
            for i in range(len(in_pool)):
                for j in range(i + 1, len(in_pool)):
                    separate_pairs.add(frozenset((in_pool[i], in_pool[j])))

    groups: dict[int, set] = {}
    for sid in candidate_ids:
        groups.setdefault(find(sid), set()).add(sid)

    separate_adjacency: dict[int, set] = {sid: set() for sid in candidate_ids}
    for pair in separate_pairs:
        a, b = tuple(pair)
        if find(a) == find(b):
            warnings.append(_(
                "Deux élèves sont à la fois dans une contrainte « à regrouper » et « à séparer » : "
                "la séparation est ignorée pour ce couple."
            ))
            continue
        separate_adjacency[a].add(b)
        separate_adjacency[b].add(a)

    return list(groups.values()), separate_adjacency, warnings


def _compute_class_assignment_plan(db: Session, ref_grade_id: int, criteria_raw: dict) -> dict:
    """
    Calcule le plan d'affectation pour un RefGrade, sans rien écrire en base — utilisé à la fois
    par rpc_preview et rpc_generate, pour que l'aperçu et la génération restent rigoureusement
    cohérents (même calcul, jamais deux logiques qui pourraient diverger — voir
    wizard_specialty_group_generation.py, même principe).
    """
    if not ref_grade_id:
        raise ValueError(_("Veuillez sélectionner un niveau avant de prévisualiser."))
    ref_grade = db.get(RefGrade, ref_grade_id)
    if not ref_grade:
        raise ValueError(_("Niveau introuvable."))

    mef_divisions = db.query(MefDivision).join(Mef, MefDivision.mef_id == Mef.id).filter(Mef.ref_grade_id == ref_grade_id).all()
    division_ids = sorted({md.division_id for md in mef_divisions})
    if not division_ids:
        raise ValueError(
            _("Aucune division n'est rattachée aux MEF de ce niveau. Configurez d'abord les classes "
            "et leurs effectifs prévisionnels (Pré-rentrée > MEF).")
        )
    target_divisions: list[Division] = []
    for did in division_ids:
        division = db.get(Division, did)
        # Clé étrangère des liens MEF ↔ classe (`MefDivision.division_id`) : la classe existe.
        assert division is not None
        target_divisions.append(division)

    # Plafond de chaque classe : son effectif prévisionnel (somme de ses liens MEF), sinon la
    # « Capacité maximale par classe » de ses MEF (la plus grande, une classe pouvant mêler un MEF à
    # petit effectif et un MEF ordinaire) — 2026-12-31 : sans effectif prévisionnel, la classe
    # n'avait aucun plafond (« Illimité »).
    capacity: dict[int, Optional[int]] = {}
    capacity_from_mef: set = set()
    valid_divisions_for_mef: dict[int, set] = {}
    for did in division_ids:
        links = [md for md in mef_divisions if md.division_id == did]
        total = sum(md.forecast_student_count or 0 for md in links)
        if total:
            capacity[did] = total
            continue
        mef_maxima = [md.mef.max_students_per_class for md in links if md.mef and md.mef.max_students_per_class]
        capacity[did] = max(mef_maxima) if mef_maxima else None
        if capacity[did] is not None:
            capacity_from_mef.add(did)
    for md in mef_divisions:
        valid_divisions_for_mef.setdefault(md.mef_id, set()).add(md.division_id)

    students = db.query(Student).join(Mef, Student.mef_id == Mef.id).filter(Mef.ref_grade_id == ref_grade_id).all()
    if not students:
        raise ValueError(_("Aucun élève n'appartient à un MEF de ce niveau."))
    candidate_ids = {s.id for s in students}
    students_by_id = {s.id: s for s in students}
    # Seuls les élèves SANS classe sont placés (décision du 2026-12-31) : un élève qui a déjà une
    # classe y reste. Pour tout redistribuer, on retire d'abord la classe des élèves à replacer
    # (Ressources › Élèves, modification groupée), puis on relance. Les élèves déjà placés comptent
    # dans l'effectif et les critères de leur classe, et dans les contraintes nominatives.
    to_place = {s.id for s in students if s.division_id is None}
    if not to_place:
        raise ValueError(_(
            "Tous les élèves de ce niveau ont déjà une classe : rien à placer. Pour les redistribuer, "
            "retirez d'abord leur classe (Ressources › Élèves, modification groupée), puis relancez."
        ))
    fixed_division = {s.id: s.division_id for s in students if s.division_id in division_ids}
    student_buckets = {s.id: _student_buckets(s) for s in students}

    active_criteria = {}
    for key, _label, _default in CRITERIA:
        decoded = _decode_mode(criteria_raw.get(f"{key}_mode"))
        if decoded is not None:
            active_criteria[key] = decoded

    raw_units, separate_adjacency, warnings = _load_units_and_separations(db, candidate_ids)
    # Élèves non placés, ou placés malgré une règle, avec la raison (2026-12-31) : les avertissements
    # ci-dessus ne donnent que des nombres ; l'aperçu nomme chaque élève concerné.
    issues: list[dict] = []

    def note(sid: int, division_id: Optional[int], reason: str) -> None:
        issues.append({"student_id": sid, "division_id": division_id, "reason": reason})

    # Une unité GROUP ne peut être affectée que si TOUS ses membres partagent au moins une
    # division valide pour leur propre MEF — sinon la contrainte est impossible à honorer sans
    # violer l'invariant MEF/Division (Student._check_student_mef_matches_division) : on la
    # rétrograde en unités individuelles plutôt que d'échouer tout le calcul.
    units = []
    downgraded: set = set()
    for unit in raw_units:
        if len(unit) <= 1:
            units.append(unit)
            continue
        common = None
        for sid in unit:
            mef_valid = valid_divisions_for_mef.get(students_by_id[sid].mef_id, set())
            common = mef_valid if common is None else (common & mef_valid)
        if common:
            units.append(unit)
        else:
            warnings.append(ngettext(
                "Contrainte de regroupement impossible à satisfaire pour {count} élève(s) (aucune "
                "division commune valide pour leurs MEF) — affectés individuellement.",
                "Contrainte de regroupement impossible à satisfaire pour {count} élève(s) (aucune "
                "division commune valide pour leurs MEF) — affectés individuellement.",
                len(unit), count=len(unit),
            ))
            units.extend({sid} for sid in unit)
            downgraded.update(unit)

    division_count = {did: 0 for did in division_ids}
    division_bucket_counts: dict[int, dict] = {did: {} for did in division_ids}
    assignments: dict[int, int] = {}

    def count_in(sid: int, division_id: int) -> None:
        division_count[division_id] += 1
        bucket_counts = division_bucket_counts[division_id]
        for key in active_criteria:
            bucket_value = student_buckets[sid][key]
            bucket_counts.setdefault(key, {})
            bucket_counts[key][bucket_value] = bucket_counts[key].get(bucket_value, 0) + 1

    def division_of(sid: int) -> Optional[int]:
        """Classe d'un élève : déjà la sienne, ou celle que le calcul vient de lui donner."""
        return fixed_division.get(sid) or assignments.get(sid)

    # Part attendue de chaque « case » de critère par classe : son effectif sur le niveau divisé par
    # le nombre de classes. Le score compare le NOMBRE d'élèves de la même case déjà dans la classe à
    # cette part (2026-12-31). Il comparait une PROPORTION, indifférente à la taille de la classe :
    # quand une case est très majoritaire (presque aucun redoublant, peu de projets
    # d'accompagnement), un élève de la case majoritaire choisissait la classe où un élève rare
    # avait fait baisser la proportion, et cette classe grossissait sans fin (54 élèves contre 18 en
    # 6e sur la démonstration). Rapporté à la part attendue, « Répartir » disperse les cases rares
    # et garde les classes de taille égale ; « Regrouper » concentre une case dans peu de classes.
    bucket_totals: dict = {}
    for sid in candidate_ids:
        for key in active_criteria:
            value = student_buckets[sid][key]
            bucket_totals.setdefault(key, {})
            bucket_totals[key][value] = bucket_totals[key].get(value, 0) + 1

    def score_for(division_id: int, unit: set) -> float:
        total = 0.0
        bucket_counts = division_bucket_counts[division_id]
        for sid in unit:
            buckets = student_buckets[sid]
            for key, (mode, weight) in active_criteria.items():
                bucket_value = buckets[key]
                matching = bucket_counts.get(key, {}).get(bucket_value, 0)
                expected = bucket_totals[key][bucket_value] / len(division_ids)
                ratio = matching / expected if expected else 0.0
                total += weight * ratio if mode == "group" else -weight * ratio
        return total

    for sid, division_id in fixed_division.items():
        count_in(sid, division_id)
    regroup_split: set = set()

    for unit in sorted(units, key=lambda u: (-len(u), min(u))):
        # Une unité « à regrouper » qui contient des élèves déjà placés : les autres les rejoignent,
        # s'ils sont tous dans la même classe et qu'elle convient à leur MEF.
        placed = {sid for sid in unit if sid not in to_place}
        unit = {sid for sid in unit if sid in to_place}
        if not unit:
            continue
        if placed:
            classes = {fixed_division.get(sid) for sid in placed}
            target = next(iter(classes)) if len(classes) == 1 else None
            if target is not None and all(target in valid_divisions_for_mef.get(students_by_id[sid].mef_id, set()) for sid in unit):
                for sid in unit:
                    assignments[sid] = target
                    count_in(sid, target)
                continue
            regroup_split.update(unit)
        common_valid = None
        for sid in unit:
            mef_valid = valid_divisions_for_mef.get(students_by_id[sid].mef_id, set())
            common_valid = mef_valid if common_valid is None else (common_valid & mef_valid)
        eligible = [d for d in target_divisions if d.id in (common_valid or set())]
        if not eligible:
            # Ne devrait plus se produire pour une unité multi-élèves (voir rétrogradation
            # ci-dessus) ; filet de sécurité pour un singleton dont le MEF n'est lié à aucune
            # division de ce niveau (configuration Pré-rentrée incomplète).
            warnings.append(_("Élève {name} : aucune division valide pour son MEF, ignoré.",
                              name=students_by_id[next(iter(unit))].display_name))
            for sid in unit:
                note(sid, None, _("Non placé : aucune classe du niveau n'est rattachée à son MEF."))
            continue

        forbidden = set()
        for sid in unit:
            for neighbor in separate_adjacency.get(sid, ()):
                if division_of(neighbor) is not None:
                    forbidden.add(division_of(neighbor))
        candidates = [d for d in eligible if d.id not in forbidden]
        separation_failed = not candidates
        if not candidates:
            warnings.append(ngettext(
                "Contrainte de séparation impossible à respecter pour {count} élève(s) — affectés malgré tout.",
                "Contrainte de séparation impossible à respecter pour {count} élève(s) — affectés malgré tout.",
                len(unit), count=len(unit),
            ))
            candidates = eligible

        under_capacity = [d for d in candidates if (limit := capacity[d.id]) is None or division_count[d.id] + len(unit) <= limit]
        pool = under_capacity or candidates
        capacity_failed = not under_capacity
        if not under_capacity:
            warnings.append(ngettext(
                "Effectif prévisionnel dépassé pour l'affectation de {count} élève(s) (aucune division "
                "sous capacité disponible).",
                "Effectif prévisionnel dépassé pour l'affectation de {count} élève(s) (aucune division "
                "sous capacité disponible).",
                len(unit), count=len(unit),
            ))

        best = max(pool, key=lambda d: (score_for(d.id, unit), -division_count[d.id], -d.id))
        for sid in unit:
            if sid in regroup_split:
                note(sid, best.id, _("Placé sans les élèves à regrouper avec lui : ils sont déjà dans d'autres classes, ou leur classe ne convient pas à son MEF."))
            if sid in downgraded:
                note(sid, best.id, _("Placé seul : les élèves à regrouper avec lui n'ont aucune classe commune à leurs MEF."))
            if separation_failed:
                same_class = sorted(students_by_id[n].display_name for n in separate_adjacency.get(sid, ())
                                    if division_of(n) == best.id)
                note(sid, best.id, _("Placé avec un élève à séparer ({names}) : chaque classe possible en avait déjà un.",
                                     names=", ".join(same_class)))
            if capacity_failed:
                note(sid, best.id, _("Placé au-delà de l'effectif prévu : toutes les classes possibles étaient pleines."))
        for sid in unit:
            assignments[sid] = best.id
            count_in(sid, best.id)

    return {
        "ref_grade": ref_grade,
        "target_divisions": target_divisions,
        "capacity": capacity,
        "capacity_from_mef": capacity_from_mef,
        "assignments": assignments,
        "division_count": division_count,
        "students_by_id": students_by_id,
        "warnings": warnings,
        "issues": issues,
        "to_place": to_place,
    }


def _apply_class_assignment_plan(db: Session, plan: dict) -> dict:
    # Les élèves sans classe du niveau (importés de SIECLE avant leur affectation, spec.md §6ter)
    # font partie du périmètre comme les autres : c'est ici qu'ils reçoivent leur classe.
    for student_id, division_id in plan["assignments"].items():
        plan["students_by_id"][student_id].update(db, {"division_id": division_id})
    return {"placed_count": len(plan["assignments"]), "to_place_count": len(plan["to_place"]), "warnings": plan["warnings"]}


def _render_division_rows(plan: dict) -> list[dict]:
    rows = []
    for i, division in enumerate(sorted(plan["target_divisions"], key=lambda d: d.id)):
        capacity = plan["capacity"].get(division.id)
        rows.append({
            "id": i,
            "division_label": division.name,
            "capacity_label": (
                _("{n} (capacité du MEF)", n=capacity) if division.id in plan["capacity_from_mef"]
                else str(capacity) if capacity is not None else _("Illimité")
            ),
            "assigned_count": plan["division_count"].get(division.id, 0),
            "new_count": sum(1 for did in plan["assignments"].values() if did == division.id),
        })
    return rows


def _render_issue_rows(plan: dict) -> list[dict]:
    """Élèves non placés, puis placés malgré une règle, par nom — une ligne par raison."""
    divisions = {d.id: d for d in plan["target_divisions"]}
    rows = []
    for issue in plan["issues"]:
        student = plan["students_by_id"][issue["student_id"]]
        division = divisions.get(issue["division_id"])
        rows.append({
            "student_label": student.display_name,
            "mef_label": student.mef.name if student.mef else "",
            "division_label": division.name if division else "—",
            "reason": issue["reason"],
            "_unplaced": division is None,
        })
    rows.sort(key=lambda row: (not row["_unplaced"], row["student_label"]))
    for i, row in enumerate(rows):
        row.pop("_unplaced")
        row["id"] = i
    return rows


def _criteria_step_fields() -> list[dict]:
    return [{"key": f"{key}_mode", "label": label, "type": "select", "options": CRITERION_MODE_OPTIONS} for key, label, _ in CRITERIA]


def _criteria_rpc_params() -> dict:
    params = {f"{key}_mode": f"{key}_mode" for key, _, _ in CRITERIA}
    params["ref_grade_id"] = "ref_grade_id"
    return params


class WizardStudentClassAssignment(TransientModel):
    """Enregistrement singleton (id=1 fixe, pas de liste), voir ui.json."""
    __tablename__ = "wizard_student_class_assignments"
    _fields = ["id", "ref_grade_id", "info_html", *[f"{key}_mode" for key, _, _ in CRITERIA], "warnings_html", "division_rows", "issue_rows", "result_html"]
    _field_info = {
        "ref_grade_id": {"label": N_("Niveau"), "type": "select", "resource": "ref_grades"},
        "info_html": {"type": "html", "label": " ", "readOnly": True},
        "warnings_html": {"type": "html", "label": " ", "readOnly": True},
        "division_rows": {
            "label": N_("Répartition par classe"), "type": "text", "widget": "list_preview", "readOnly": True,
        },
        "issue_rows": {
            "label": N_("Élèves non placés ou placés malgré une règle"), "type": "text", "widget": "list_preview", "readOnly": True,
        },
        "result_html": {"type": "html", "label": " ", "readOnly": True},
    }
    _field_info.update({f"{key}_mode": {"label": label, "type": "select", "options": CRITERION_MODE_OPTIONS} for key, label, _ in CRITERIA})
    __actions__ = [{
        "id": "assign_students_to_classes",
        "label": N_("Affecter les élèves aux classes"),
        "type": "wizard",
        "steps": [
            {
                "id": "select",
                "title": N_("1. Niveau et critères de répartition"),
                "fields": [
                    {"key": "info_html", "type": "html", "label": " "},
                    {"key": "ref_grade_id", "label": N_("Niveau"), "type": "select", "resource": "ref_grades"},
                    *_criteria_step_fields(),
                ],
                "submitLabel": N_("Prévisualiser"),
                "rpc": "rpc_preview",
                "rpcParams": _criteria_rpc_params(),
            },
            {
                "id": "review",
                "title": N_("2. Aperçu"),
                "fields": [
                    {"key": "warnings_html", "type": "html", "label": " "},
                    {
                        "key": "division_rows", "label": N_("Répartition par classe"), "type": "text",
                        "widget": "list_preview", "fullWidth": True,
                        "widgetParams": {
                            "columns": [
                                {"key": "division_label", "label": N_("Classe"), "width": 160},
                                {"key": "assigned_count", "label": N_("Élèves"), "width": 90},
                                {"key": "new_count", "label": N_("dont placés maintenant"), "width": 170},
                                {"key": "capacity_label", "label": N_("Effectif prévu"), "width": 120},
                            ],
                            "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
                        },
                    },
                    {
                        # Chaque élève que le calcul n'a pas pu placer comme demandé, avec la raison.
                        "key": "issue_rows", "label": N_("Élèves non placés ou placés malgré une règle"), "type": "text",
                        "widget": "list_preview", "fullWidth": True,
                        "invisible": [["issue_rows.count", "=", 0]],
                        "widgetParams": {
                            "columns": [
                                {"key": "student_label", "label": N_("Élève"), "width": 150},
                                {"key": "mef_label", "label": N_("MEF"), "width": 90},
                                {"key": "division_label", "label": N_("Classe proposée"), "width": 110},
                                {"key": "reason", "label": N_("Raison"), "width": 620},
                            ],
                            "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
                        },
                    },
                ],
                "submitLabel": N_("Générer"),
                "rpc": "rpc_generate",
                "rpcParams": _criteria_rpc_params(),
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

    def __init__(self, id, ref_grade_id=None, info_html=None, warnings_html=None, division_rows=None, issue_rows=None, result_html=None, **criteria_modes):
        self.id = id
        self.ref_grade_id = ref_grade_id
        self.info_html = info_html
        self.warnings_html = warnings_html
        self.division_rows = division_rows or []
        self.issue_rows = issue_rows or []
        self.result_html = result_html
        for key, _label, default in CRITERIA:
            setattr(self, f"{key}_mode", criteria_modes.get(f"{key}_mode", default))

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        html = "<p>" + _(
            "Place les élèves du niveau qui n'ont pas encore de classe ; ceux qui en ont une y restent "
            "(pour les redistribuer, retirez d'abord leur classe). Sélectionnez le niveau et réglez, pour chaque critère, le mode "
            "« Répartir » (hétérogénéité recherchée entre les classes) ou « Regrouper » "
            "(élèves de même profil concentrés), avec son importance relative. Les contraintes "
            "nominatives « à regrouper »/« à séparer » (menu Pré-rentrée) sont toujours "
            "respectées en priorité."
        ) + "</p>"
        return [cls(id=1, info_html=html)]

    def _criteria_from_kwargs(self, kwargs: dict) -> dict:
        return {f"{key}_mode": kwargs.get(f"{key}_mode") for key, _, _ in CRITERIA}

    @requires_access("write")
    def rpc_preview(self, db: Session, ref_grade_id: int, **kwargs) -> dict:
        """Dry-run : ne modifie rien en base (voir _compute_class_assignment_plan)."""
        plan = _compute_class_assignment_plan(db, ref_grade_id, self._criteria_from_kwargs(kwargs))
        return {
            "warnings_html": warnings_html(plan["warnings"]),
            "division_rows": _render_division_rows(plan),
            "issue_rows": _render_issue_rows(plan),
        }

    @requires_access("write")
    def rpc_generate(self, db: Session, ref_grade_id: int, **kwargs) -> dict:
        plan = _compute_class_assignment_plan(db, ref_grade_id, self._criteria_from_kwargs(kwargs))
        result = _apply_class_assignment_plan(db, plan)
        html = "<p>" + esc(ngettext(
            "{count} élève sans classe placé sur {total}.", "{count} élèves sans classe placés sur {total}.",
            result["placed_count"], count=result["placed_count"], total=result["to_place_count"],
        )) + "</p>"
        if result["warnings"]:
            html += warnings_html(result["warnings"])
        return {"result_html": html, "mutated_resources": ["students", "divisions", "mef_divisions"]}
