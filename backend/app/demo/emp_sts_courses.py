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
  la classe et de la matière concernées.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

WEEK_TYPE_BY_ALTERNATION = {"H": "W", "A": "A", "B": "B"}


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

    def create_courses(service: ET.Element, *, division: Optional[Division] = None, group=None, division_list=()):
        subject = subjects[service.get("CODE_MATIERE")]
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
            Course.create(db, vals)
            counters["courses"] += 1
            for target in ([division] if division else division_list):
                attach_teacher(target, subject, teacher)

    structure = root.find("DONNEES/STRUCTURE")
    for division_el in structure.iter("DIVISION"):
        division = divisions[division_el.get("CODE")]
        for service in division_el.iter("SERVICE"):
            create_courses(service, division=division)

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
        for service in group_el.iter("SERVICE"):
            create_courses(service, group=group, division_list=division_list)

    return dict(counters)
