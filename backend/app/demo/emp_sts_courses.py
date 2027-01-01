"""
Jeu de démonstration : groupes, parties de classe et cours PLACÉS lus dans un fichier montant
`emp_sts_<RNE>_<ANNEE>.xml` (racine `EDT_STS`, du logiciel d'emploi du temps vers STS-web).

L'application sait EXPORTER ce fichier (timetable_french/models/sts_export.py), pas l'importer :
ce module n'est donc qu'un outil du jeu de démonstration (init_demo.py), qui reconstruit en base
l'emploi du temps décrit par le fichier d'exemple, après que les imports de l'application (STS-web,
SIECLE) ont créé la structure, les enseignants et les élèves.

Traduction retenue (architecture.md § 34) :
- **une séance `COURS` = un `Course`** placé (sauf `JOUR` absent, voir `_sessions`) sur le créneau (`JOUR`, `HEURE_DEBUT`) de la grille,
  de durée `DUREE`, en semaine `W`, `A` ou `B` selon son alternance (`H` = toutes les semaines) ;
- **un service de division** donne des cours de la classe entière (`division_ids`) ;
- **un groupe** garde son code sans le point (`6LV1ALL1`, 8 caractères au plus : règle STS de
  l'application, `sts_naming.py`) et donne des cours de groupe (`group_ids`, sans classe directe : deux groupes d'une même
  barrette se tiennent au même moment, ce qu'interdirait un rattachement direct à la classe) ;
- **les parties de classe** : un groupe de regroupement (plusieurs classes, code `6LV1.ALL1`) prend,
  dans chaque classe, une partie de la partition de sa famille (`LV1`) — les parties d'une même
  partition sont disjointes, les langues d'une barrette peuvent donc se tenir en même temps ; un
  groupe d'une seule classe (`6E2.HANDB`) a sa propre partition, comme le fait l'import STS-web ;
- **les élèves** rejoignent la partie de leur langue (options SIECLE, `StudentSpecialtyChoice`) ou,
  pour un groupe de section, celle de leur MEF de section ;
- **les enseignants** sont aussi rattachés aux services de la pré-rentrée (`Service.teachers`) de
  la classe et de la matière concernées ;
- **les barrettes** (les groupes d'une même famille et d'un même niveau : `6LV1.*`, `1S2.*`…) ont lieu
  en même temps : leurs cours deviennent les enfants d'un **cours composé** nommé (« Barrette LV1
  6e », « Barrette spécialités S2 1re »), voir `_group_barrettes`.
  La moitié de ces cours composés est ensuite laissée **non décomposée** (`leave_half_undecomposed`,
  appelée par init_demo.py une fois les besoins de salle posés).
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

WEEK_TYPE_BY_ALTERNATION = {"H": "W", "A": "A", "B": "B"}

# Niveau d'un code de groupe (premier caractère) tel qu'on le dit : `6LV1.ALL1` → « 6e ».
LEVEL_LABELS = {"6": "6e", "5": "5e", "4": "4e", "3": "3e", "2": "2nde", "1": "1re", "T": "Tle"}


def _minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[2:])


def _sessions(service: ET.Element):
    """(epp de l'enseignant, alternance, jour, minutes de début, durée en minutes) de chaque séance.
    Jour et début valent None pour une séance sans créneau (`JOUR` absent) : le cours est créé non
    placé — extension propre au jeu de démonstration (le lycée), le vrai format place toujours."""
    for teacher in service.iter("ENSEIGNANT"):
        for cours in teacher.iter("COURS"):
            day = cours.findtext("JOUR")
            yield (
                teacher.get("ID"),
                cours.findtext("CODE_ALTERNANCE") or "H",
                int(day) if day else None,
                _minutes(cours.findtext("HEURE_DEBUT")) if day else None,
                _minutes(cours.findtext("DUREE")),
            )


def _family_and_part(group_code: str, division_codes: set) -> tuple[str, str]:
    """Partition et partie d'un groupe. Préfixe = code de classe (`6E2.HANDB`, groupe d'une
    classe) → partition propre (`HANDB`, `HANDB`) ; sinon le préfixe désigne la barrette, dont
    les groupes partagent la partition de chaque classe : `6LV1.ALL1` → (`LV1`, `ALL1`),
    `1S2.SES1` → (`S2`, `SES1`), `TOP.MTEX1` → (`OP`, `MTEX1`)."""
    head, _, tail = group_code.partition(".")
    if head in division_codes:
        return tail, tail
    # Premier caractère : le niveau (6, 5, 2, 1, T…) ; la suite nomme la barrette.
    return head[1:] or head, tail


def _barrette_name(level: str, family: str) -> str:
    """Nom du cours composé d'une barrette : `("6", "LV1")` → « Barrette LV1 6e », `("2", "LVB")` →
    « Barrette LV2 2nde », `("1", "S2")` → « Barrette spécialités S2 1re », `("T", "OP")` →
    « Barrette options Tle »."""
    if family in ("LV2", "LVB"):
        label = "LV2"
    elif family == "OP":
        label = "options"
    elif len(family) == 2 and family[0] in "ST" and family[1].isdigit():
        label = f"spécialités {family}"
    else:
        label = family
    return f"Barrette {label} {LEVEL_LABELS.get(level, level)}"


def _barrette_occurrences(courses_by_group: dict) -> list[list]:
    """
    Séances simultanées d'une barrette, chacune une liste de cours (au plus un par groupe) :
    - cours placés (collège) : ceux d'un même créneau, d'une même semaine et d'une même durée ;
    - cours non placés (lycée) : la k-ième séance de chaque groupe, dans l'ordre du fichier — un
      groupe qui a une séance de plus que les autres la garde en cours simple.
    Un cours n'y figure que si son enseignant n'y est pas déjà : deux enfants d'un même cours
    composé ont lieu en même temps.
    """
    placed = defaultdict(list)
    unplaced = []
    for courses in courses_by_group.values():
        by_slot = {}
        for course in courses:
            if course.timeslot_id is not None:
                by_slot.setdefault((course.timeslot_id, course.week_type, course.duration_minutes), course)
        for key, course in by_slot.items():
            placed[key].append(course)
        unplaced.append([c for c in courses if c.timeslot_id is None])
    occurrences = list(placed.values())
    for index in range(max((len(c) for c in unplaced), default=0)):
        occurrences.append([courses[index] for courses in unplaced if len(courses) > index])
    result = []
    for occurrence in occurrences:
        kept, teacher_ids = [], set()
        for course in occurrence:
            ids = {t.id for t in course.teachers}
            if ids & teacher_ids:
                continue
            kept.append(course)
            teacher_ids |= ids
        if len(kept) >= 2:
            result.append(kept)
    return result


def _group_barrettes(db: Session, barrettes: dict, counters: dict) -> None:
    """
    Cours composés des barrettes : chaque séance simultanée (_barrette_occurrences) devient un cours
    composé nommé (nom saisi, voir Course._resolve_name_vals) dont les cours de la séance sont les
    enfants. Un cours placé est d'abord retiré de la grille (le regroupement n'accepte que des cours
    non placés, spec « cinématique bottom-up »), puis le cours composé est placé sur son créneau : ses
    enfants l'y suivent (décalage nul).
    """
    from backend.app.modules.timetable_base.models.course import Course

    for (level, family), courses_by_group in barrettes.items():
        if len(courses_by_group) < 2:
            continue
        for children in _barrette_occurrences(courses_by_group):
            timeslot_id = children[0].timeslot_id
            if timeslot_id is not None:
                for child in children:
                    child.update(db, {"timeslot_id": None})
            parent = Course.group_into_complex_course(db, [c.id for c in children])
            parent.update(db, {"name": _barrette_name(level, family)})
            if timeslot_id is not None:
                parent.update(db, {"timeslot_id": timeslot_id})
            counters["composed_courses"] += 1


def _undecompose(db: Session, parent) -> None:
    """Ramène un cours composé à un cours « non décomposé » : un seul cours qui garde toutes les
    ressources de ses séances (enseignants, groupes, parties de classe, créneau), sans séance — le
    « cours complexe non précisé » d'EDT, tel qu'un import le donne (D7,
    proposition_decomposition_cours.md). Ses besoins de salle sont la somme de ceux de ses séances
    (deux séances en labo de physique : deux labos)."""
    from backend.app.modules.timetable_base.models.course import Course

    children = db.query(Course).filter(Course.parent_id == parent.id).order_by(Course.id).all()
    quantities: dict[int, int] = {}
    for child in children:
        for requirement in child.classroom_requirements:
            quantities[requirement.classroom_id] = quantities.get(requirement.classroom_id, 0) + requirement.quantity
    for child in children:
        child.delete(db)
    # `children_ids` déclenche le recalcul de `is_composed` (plus d'enfant : cours simple), puis
    # le statut « Non décomposé » : plusieurs professeurs, pas de co-enseignement.
    parent.update(db, {"children_ids": []})
    if quantities:
        parent.update(db, {"classroom_requirement_ids": [{"classroom_id": cid, "quantity": qty} for cid, qty in quantities.items()]})


def leave_half_undecomposed(db: Session, school_id: int) -> int:
    """
    Laisse « non décomposée » la moitié des barrettes de l'établissement, pour que la démonstration
    montre les deux états (un import d'EDT en donne beaucoup) : dans chaque barrette (même nom), une
    séance sur deux à partir de la deuxième ; quand une barrette a un nombre impair de séances, sa
    dernière l'est aussi une fois sur deux, d'une barrette à la suivante. Chaque sorte de barrette
    (langues, options, spécialités, de 1 h à 2 h) garde ainsi au moins une séance décomposée et une
    non décomposée. Rend le nombre de cours laissés non décomposés.
    """
    from backend.app.modules.timetable_base.models.course import Course

    parents = (
        db.query(Course)
        .filter(Course.school_id == school_id, Course.is_composed.is_(True), Course.parent_id.is_(None))
        .order_by(Course.name, Course.id).all()
    )
    by_name: dict[str, list] = defaultdict(list)
    for parent in parents:
        by_name[parent.name].append(parent)
    extra = False
    count = 0
    for same in by_name.values():
        chosen = same[1::2]
        if len(same) % 2:
            if extra and len(same) > 1:
                chosen.append(same[-1])
            extra = not extra
        for parent in chosen:
            _undecompose(db, parent)
            count += 1
    return count


def import_emp_sts(db: Session, path: Path, school_id: int, school_year_start: date) -> dict:
    """Crée groupes, parties de classe, rattachements d'élèves et cours placés du fichier `path`
    pour l'établissement `school_id`. Rend des compteurs."""
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.group import ClassPart, Group, Partition
    from backend.app.modules.base_school.models.mef import MefDivision
    from backend.app.modules.base_school.models.service import Service
    from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    root = ET.parse(path).getroot()
    divisions = {d.code: d for d in db.query(Division).filter(Division.school_id == school_id)}
    subjects = {s.code_nomenclature: s for s in db.query(Subject)}
    teachers = {t.epp_id: t for t in db.query(Teacher).filter(Teacher.school_id == school_id) if t.epp_id}
    timeslots = {(t.day_of_week, t.minutes_from_midnight): t.id for t in db.query(Timeslot)}
    counters = defaultdict(int)

    def services_of(division: Division, subject: Subject) -> list:
        return (
            db.query(Service).join(MefDivision, Service.mef_division_id == MefDivision.id)
            .filter(MefDivision.division_id == division.id, Service.subject_id == subject.id).all()
        )

    def attach_teacher(division: Division, subject: Subject, teacher: Teacher):
        for service in services_of(division, subject):
            if teacher.id not in {t.id for t in service.teachers}:
                service.update(db, {"teacher_ids": [t.id for t in service.teachers] + [teacher.id]})
                counters["service_teachers"] += 1

    def create_courses(service: ET.Element, *, division: Optional[Division] = None, group=None, division_list=()) -> list:
        subject = subjects[service.get("CODE_MATIERE")]
        created = []
        for epp, alternation, day, start, duration in _sessions(service):
            teacher = teachers[epp]
            vals = {
                "school_id": school_id,
                "subject_id": subject.id,
                "teacher_ids": [teacher.id],
                "duration_minutes": duration,
                "week_type": WEEK_TYPE_BY_ALTERNATION[alternation],
                "timeslot_id": timeslots[(day, start)] if day else None,
            }
            vals.update({"division_ids": [division.id]} if division else {"group_ids": [group.id]})
            created.append(Course.create(db, vals))
            counters["courses"] += 1
            for target in ([division] if division else division_list):
                attach_teacher(target, subject, teacher)
        return created

    structure = root.find("DONNEES/STRUCTURE")
    for division_el in structure.iter("DIVISION"):
        division = divisions[division_el.get("CODE")]
        for service in division_el.iter("SERVICE"):
            create_courses(service, division=division)

    # Cours de chaque groupe de barrette, par (niveau, famille) : voir _group_barrettes.
    barrettes: dict = defaultdict(dict)
    for group_el in structure.iter("GROUPE"):
        code = group_el.get("CODE")
        division_list = [divisions[d.get("CODE")] for d in group_el.iter("DIVISION_APPARTENANCE")]
        family, part_name = _family_and_part(code, set(divisions))
        # Le point est retiré du code (`6LV1.ALL1` → `6LV1ALL1`) : l'application limite un nom de
        # groupe STS à 8 caractères (sts_naming.py), que les codes d'exemple2 dépassent d'un.
        group = Group.create(db, {"name": code.replace(".", ""), "long_name": (group_el.findtext("LIBELLE_LONG") or code)[:100]})
        counters["groups"] += 1
        group_subjects = {subjects[s.get("CODE_MATIERE")].id for s in group_el.iter("SERVICE")}
        part_ids = []
        for division in division_list:
            partition_code = f"{division.code}-{family}"
            partition = db.query(Partition).filter(Partition.code == partition_code).first()
            if not partition:
                partition = Partition.create(db, {"code": partition_code, "name": family, "division_id": division.id})
                counters["partitions"] += 1
            part = ClassPart.create(db, {"partition_id": partition.id, "name": part_name})
            part_ids.append(part.id)
            # Élèves de la partie : ceux qui suivent la matière du groupe (langue, option) — à
            # défaut d'option, ceux du MEF de section que porte la classe (handball, musique).
            members = [
                s for s in db.query(Student).filter(Student.division_id == division.id)
                if group_subjects & {c.subject_id for c in s.specialty_choices}
            ]
            if not members and len(division_list) == 1:
                # Classe à deux MEF (ordinaire + section) : le MEF de section est celui que
                # portent le moins d'élèves de la classe (40 % d'entre eux dans exemple2).
                students = db.query(Student).filter(Student.division_id == division.id).all()
                per_mef = defaultdict(list)
                for student in students:
                    per_mef[student.mef_id].append(student)
                if len(per_mef) > 1:
                    members = min(per_mef.values(), key=len)
            for student in members:
                StudentClassPartLink.create(db, {"class_part_id": part.id, "student_id": student.id, "begin_date": school_year_start})
                counters["student_links"] += 1
        group.update(db, {"class_part_ids": part_ids})
        group_courses = []
        for service in group_el.iter("SERVICE"):
            group_courses += create_courses(service, group=group, division_list=division_list)
        head = code.partition(".")[0]
        if head not in divisions:  # groupe de barrette, pas groupe d'une seule classe
            barrettes[(head[:1], family)][group.id] = group_courses

    _group_barrettes(db, barrettes, counters)
    return dict(counters)
