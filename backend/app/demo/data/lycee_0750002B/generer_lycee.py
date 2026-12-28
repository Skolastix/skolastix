#!/usr/bin/env python3
"""Génère les fichiers du lycée de démonstration (Lycée Claude Bernard, RNE `0750002B`, 2026-2027)
au format des fichiers du collège (`../college_0750001A/`, jeu « exemple2 ») — `sts_emp`,
`ElevesAvecAdresses`, `ResponsablesAvecAdresses` et `emp_sts`, ce dernier **sans créneau** :
l'emploi du temps du lycée est laissé à construire (placement automatique). Voir le README.md de
ce dossier et architecture.md § 34.

Les éléments XML sont clonés des fichiers du collège puis modifiés : les fichiers produits ont
exactement la forme que les assistants d'import savent lire. Tirage à graine fixe : le script
réécrit à l'identique les fichiers de ce dossier, que la création de la base de démonstration lit
tels quels.

Organisation, d'après la réforme du lycée (horaires officiels, et non ceux, incomplets, du
référentiel DONNEES_REF.xml) :
- 5 secondes, 4 premières générales, 4 terminales générales, 35 élèves par classe ;
- tronc commun en classe entière, langue A (anglais) comprise ;
- langue B (espagnol, allemand, italien) en barrette par niveau ;
- spécialités en barrettes : 3 en première (4 h), 2 en terminale (6 h), une spécialité par barrette
  et par élève, chacune n'étant offerte que dans une barrette ; en terminale, maths expertes ou
  complémentaires dans une barrette d'options ;
- un groupe de barrette réunit les élèves de classes voisines, 36 élèves au plus.

    python3 generer_lycee.py   # réécrit les quatre fichiers de ce dossier

Aucune dépendance : bibliothèque standard seulement.
"""
from __future__ import annotations

import copy
import random
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLLEGE_DIR = HERE.parent / "college_0750001A"
UAI = "0750002B"
NAME = "LYCEE CLAUDE BERNARD"
YEAR = "2026"
SEED = 20262027
STUDENTS_PER_CLASS = 35
MAX_GROUP_SIZE = 36

# code, gestion, libellé long, libellé d'édition
SUBJECTS = {
    "020700": ("FRANC", "FRANCAIS", "Français"),
    "010300": ("PHILO", "PHILOSOPHIE", "Philosophie"),
    "043700": ("HI-GE", "HISTOIRE-GEOGRAPHIE", "Histoire-géographie"),
    "043800": ("EMC", "ENSEIGNEMENT MORAL ET CIVIQUE", "Enseignement moral et civique"),
    "050700": ("SES", "SCIENCES ECONOMIQUES ET SOCIALES", "Sciences économiques et sociales"),
    "061300": ("MATHS", "MATHEMATIQUES", "Mathématiques"),
    "062300": ("PH-CH", "PHYSIQUE-CHIMIE", "Physique-chimie"),
    "062900": ("SVT", "SCIENCES DE LA VIE ET DE LA TERRE", "Sciences de la vie et de la Terre"),
    "074600": ("SNTEC", "SCIENCES NUMERIQUES ET TECHNOLOGIE", "Sciences numériques et technologie"),
    "100100": ("EPS", "EDUCATION PHYSIQUE ET SPORTIVE", "Éducation physique et sportive"),
    "065300": ("G-SCI", "ENSEIGNEMENT SCIENTIFIQUE", "Enseignement scientifique"),
    "030201": ("AGL1", "ANGLAIS LV1", "Anglais LV1"),
    "030602": ("ESP2", "ESPAGNOL LV2", "Espagnol LV2"),
    "030102": ("ALL2", "ALLEMAND LV2", "Allemand LV2"),
    "030902": ("ITA2", "ITALIEN LV2", "Italien LV2"),
    "043900": ("HGGSP", "HIST.-GEO. GEOPOLITIQUE & SC.POLITIQUES", "Histoire-géographie, géopolitique et sciences politiques"),
    "010500": ("HLPHI", "HUMANITES, LITTÉRATURE ET PHILOSOPHIE", "Humanités, littérature et philosophie"),
    "030208": ("AGL8", "LITTERATURE EN ANGLAIS", "Langues, littératures et cultures étrangères : anglais"),
    "074700": ("NSINF", "NUMERIQUE ET SCIENCES INFORMATIQUES", "Numérique et sciences informatiques"),
    "480300": ("MATCO", "MATHEMATIQUES COMPLEMENTAIRES", "Mathématiques complémentaires"),
    "480400": ("MATEX", "MATHEMATIQUES EXPERTES", "Mathématiques expertes"),
}
# Nom court d'un groupe de barrette : le code, sans son point, tient en 8 caractères (sts_naming.py).
GROUP_TAG = {
    "061300": "MATH", "043900": "HGGS", "030208": "LLCE", "062300": "PHCH", "050700": "SES",
    "010500": "HLP", "062900": "SVT", "074700": "NSI", "030602": "ESP", "030102": "ALL",
    "030902": "ITA", "480400": "MTEX", "480300": "MTCO",
}


@dataclass
class Level:
    key: str                 # premier caractère des codes de classe et de groupe
    mef: str
    mef_label: str
    mef_edition: str
    divisions: list
    # matière -> séances hebdomadaires (durée en minutes, alternance), en classe entière
    common: dict
    # langue B : séances, et répartition des élèves
    lvb_sessions: list
    # barrettes de spécialités : nom -> {matière: proportion d'élèves}
    barrettes: dict = field(default_factory=dict)
    spe_sessions: list = field(default_factory=list)
    birth_year: int = 2010


EMC = [(60, "A")]
LEVELS = [
    Level("2", "20010018110", "2NDE GENERALE ET TECHNOLOGIQUE", "2nde générale et technologique",
          [f"2D{i}" for i in range(1, 6)],
          {"020700": [(60, "H")] * 4, "043700": [(60, "H")] * 3, "043800": EMC, "050700": [(90, "H")],
           "061300": [(60, "H")] * 4, "062300": [(90, "H")] * 2, "062900": [(90, "H")],
           "074600": [(90, "H")], "100100": [(120, "H")], "030201": [(60, "H")] * 3},
          [(90, "H"), (60, "H")], birth_year=2011),
    Level("1", "20110019110", "PREMIERE GENERALE", "Première générale",
          [f"1G{i}" for i in range(1, 5)],
          {"020700": [(60, "H")] * 4, "043700": [(60, "H")] * 3, "043800": EMC, "030201": [(90, "H"), (60, "H")],
           "100100": [(120, "H")], "065300": [(120, "H")]},
          [(60, "H")] * 2,
          {"S1": {"061300": 0.6, "043900": 0.25, "030208": 0.15},
           "S2": {"062300": 0.45, "050700": 0.4, "010500": 0.15},
           "S3": {"062900": 0.65, "074700": 0.35}},
          [(120, "H")] * 2, birth_year=2010),
    Level("T", "20210019110", "TERMINALE GENERALE", "Terminale générale",
          [f"TG{i}" for i in range(1, 5)],
          {"010300": [(60, "H")] * 4, "043700": [(60, "H")] * 3, "043800": EMC, "030201": [(60, "H")] * 2,
           "100100": [(120, "H")], "065300": [(120, "H")]},
          [(60, "H")] * 2,
          {"T1": {"061300": 0.5, "050700": 0.3, "043900": 0.2},
           "T2": {"062300": 0.35, "062900": 0.35, "074700": 0.1, "010500": 0.1, "030208": 0.1}},
          [(120, "H")] * 3, birth_year=2009),
]
LVB_SHARE = {"030602": 0.6, "030102": 0.25, "030902": 0.15}
OPTION_SESSIONS = [(90, "H")] * 2   # maths expertes, maths complémentaires (3 h)

# Viviers d'enseignants : discipline (code matière, comme dans le sts_emp du collège) -> effectif,
# et matières que chacun peut assurer.
TEACHER_POOLS = {
    "020700": (3, {"020700", "010500"}),
    "010300": (1, {"010300", "010500"}),
    "043700": (3, {"043700", "043800", "043900"}),
    "050700": (2, {"050700"}),
    "061300": (4, {"061300", "480300", "480400", "074600"}),
    "062300": (3, {"062300", "065300", "074600"}),
    "062900": (3, {"062900", "065300"}),
    "074700": (1, {"074700", "074600"}),
    "100100": (2, {"100100"}),
    "030201": (3, {"030201", "030208"}),
    "030602": (2, {"030602"}),
    "030102": (1, {"030102"}),
    "030902": (1, {"030902"}),
}


def _hours(sessions) -> float:
    return sum(d / 60 / (2 if alt != "H" else 1) for d, alt in sessions)


def _set(el, tag, value):
    child = el.find(tag)
    if child is not None:
        child.text = value


def _xml(root) -> bytes:
    ET.indent(root, space="  ")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")


class _Generator:
    def __init__(self):
        self.rng = random.Random(SEED)
        self.sts = ET.parse(COLLEGE_DIR / "sts_emp_0750001A_2026.xml").getroot()
        self.eleves = ET.parse(COLLEGE_DIR / "ElevesAvecAdresses_0750001A_2026.xml").getroot()
        self.resp = ET.parse(COLLEGE_DIR / "ResponsablesAvecAdresses_0750001A_2026.xml").getroot()
        self.last_names = sorted({e.findtext("NOM") for e in self.eleves.iter("ELEVE")})
        self.first_names = {
            sex: sorted({e.findtext("PRENOM") for e in self.eleves.iter("ELEVE") if e.findtext("CODE_SEXE") == sex})
            for sex in ("1", "2")
        }
        self.adult_first_names = {
            civ: sorted({p.findtext("PRENOM") for p in self.resp.iter("PERSONNE") if p.findtext("LC_CIVILITE") == civ})
            for civ in ("M.", "MME")
        }
        # 3e du collège : origine des élèves de seconde (SCOLARITE_AN_DERNIER).
        self.college_origin = next(
            e.find("SCOLARITE_AN_DERNIER") for e in self.eleves.iter("ELEVE")
            if (e.findtext("CODE_MEF") or "").startswith("1031")
        )
        self.students = []          # dicts : id, division, sex, names, options [(code, modalité)]
        self.teachers = []          # dicts : epp, subject, can, load, pp_of
        self.units = []             # cours à produire, voir _plan

    # --- Élèves ------------------------------------------------------------------------------
    def _pick(self, shares: dict) -> str:
        return self.rng.choices(list(shares), weights=list(shares.values()))[0]

    def make_students(self):
        sid = 11001
        for level in LEVELS:
            for division in level.divisions:
                for _ in range(STUDENTS_PER_CLASS):
                    sex = self.rng.choice("12")
                    options = [("030201", "O"), (self._pick(LVB_SHARE), "O")]
                    spes = [self._pick(shares) for shares in level.barrettes.values()]
                    options += [(code, "O") for code in spes]
                    if level.key == "T" and self.rng.random() < 0.4:
                        options.append(("480400" if "061300" in spes else "480300", "F"))
                    self.students.append({
                        "id": sid, "level": level, "division": division, "sex": sex,
                        "last": self.rng.choice(self.last_names), "first": self.rng.choice(self.first_names[sex]),
                        "options": options,
                    })
                    sid += 1

    # --- Enseignants et plan des cours ---------------------------------------------------------
    def make_teachers(self):
        epp = 9001
        for discipline, (count, can) in TEACHER_POOLS.items():
            for _ in range(count):
                sex = self.rng.choice("12")
                self.teachers.append({
                    "epp": str(epp), "discipline": discipline, "can": can, "load": 0.0, "sex": sex,
                    "last": self.rng.choice(self.last_names),
                    "first": self.rng.choice(self.adult_first_names["M." if sex == "1" else "MME"]),
                    "pp_of": None,
                })
                epp += 1

    def _teacher_for(self, subject: str, hours: float) -> dict:
        candidates = [t for t in self.teachers if subject in t["can"]]
        # Moins chargé d'abord, un enseignant de la discipline avant un renfort d'une autre.
        teacher = min(candidates, key=lambda t: (t["load"], t["discipline"] != subject))
        teacher["load"] += hours
        return teacher

    def plan(self):
        for level in LEVELS:
            for division in level.divisions:
                for subject, sessions in level.common.items():
                    self.units.append({"kind": "division", "code": division, "subject": subject,
                                       "teacher": self._teacher_for(subject, _hours(sessions)), "sessions": sessions})
            members = defaultdict(lambda: defaultdict(list))     # barrette -> matière -> division -> élèves
            for st in (s for s in self.students if s["level"] is level):
                codes = [c for c, _ in st["options"]]
                members["LVB"][codes[1]].append(st)
                for barrette, code in zip(level.barrettes, codes[2:2 + len(level.barrettes)]):
                    members[barrette][code].append(st)
                for code in codes[2 + len(level.barrettes):]:
                    members["OP"][code].append(st)
            sessions_of = {"LVB": level.lvb_sessions, "OP": OPTION_SESSIONS}
            for barrette, by_subject in members.items():
                for subject, studs in by_subject.items():
                    self._groups(level, barrette, subject, studs, sessions_of.get(barrette, level.spe_sessions))
        for level in LEVELS:
            for division in level.divisions:
                teacher = next(u["teacher"] for u in self.units if u["kind"] == "division" and u["code"] == division
                               and u["teacher"]["pp_of"] is None)
                teacher["pp_of"] = division

    def _groups(self, level: Level, barrette: str, subject: str, studs: list, sessions: list):
        """Un groupe par lot de classes voisines, 36 élèves au plus."""
        per_division = defaultdict(list)
        for st in studs:
            per_division[st["division"]].append(st)
        chunks, current, size = [], [], 0
        for division in level.divisions:
            n = len(per_division.get(division, []))
            if not n:
                continue
            if current and size + n > MAX_GROUP_SIZE:
                chunks.append(current)
                current, size = [], 0
            current.append(division)
            size += n
        if current:
            chunks.append(current)
        for k, divisions in enumerate(chunks, start=1):
            self.units.append({
                "kind": "group", "code": f"{level.key}{barrette}.{GROUP_TAG[subject]}{k}", "divisions": divisions,
                "subject": subject, "teacher": self._teacher_for(subject, _hours(sessions)), "sessions": sessions,
                "label": f"{level.mef_label[:20]} {SUBJECTS[subject][1]} {k}"[:100],
            })

    # --- Sérialisation -------------------------------------------------------------------------
    def sts_emp(self) -> bytes:
        root = copy.deepcopy(self.sts)
        uaj = root.find("PARAMETRES/UAJ")
        uaj.set("CODE", UAI)
        _set(uaj, "DENOM_PRINC", NAME)
        _set(uaj, "ADRESSE", "3 AVENUE CLAUDE BERNARD")
        nomenclatures = root.find("NOMENCLATURES")
        matieres = nomenclatures.find("MATIERES")
        template = copy.deepcopy(matieres[0])
        matieres.clear()
        for code, (gestion, long_label, edition) in SUBJECTS.items():
            el = copy.deepcopy(template)
            el.set("CODE", code)
            _set(el, "CODE_GESTION", gestion)
            _set(el, "LIBELLE_COURT", long_label[:20])
            _set(el, "LIBELLE_LONG", long_label)
            _set(el, "LIBELLE_EDITION", edition)
            matieres.append(el)
        mefs = nomenclatures.find("MEFS")
        template = copy.deepcopy(mefs[0])
        mefs.clear()
        for level in LEVELS:
            el = copy.deepcopy(template)
            el.set("CODE", level.mef)
            _set(el, "LIBELLE_COURT", level.mef_label[:20])
            _set(el, "LIBELLE_LONG", level.mef_label)
            _set(el, "LIBELLE_EDITION", level.mef_edition)
            mefs.append(el)
        programmes = nomenclatures.find("PROGRAMMES")
        template = copy.deepcopy(programmes[0])
        programmes.clear()
        for level in LEVELS:
            hours = {s: _hours(sess) for s, sess in level.common.items()}
            for code in LVB_SHARE:
                hours[code] = _hours(level.lvb_sessions)
            for shares in level.barrettes.values():
                for code in shares:
                    hours[code] = _hours(level.spe_sessions)
            if level.key == "T":
                hours["480300"] = hours["480400"] = _hours(OPTION_SESSIONS)
            for code, h in hours.items():
                el = copy.deepcopy(template)
                _set(el, "CODE_MEF", level.mef)
                _set(el, "CODE_MATIERE", code)
                _set(el, "CODE_MODALITE_ELECT", "F" if code in ("480300", "480400") else "S")
                _set(el, "HORAIRE", f"{h:.2f}")
                programmes.append(el)
        individus = root.find("DONNEES/INDIVIDUS")
        template = copy.deepcopy(individus[0])
        individus.clear()
        for t in self.teachers:
            el = copy.deepcopy(template)
            el.set("ID", t["epp"])
            _set(el, "SEXE", t["sex"])
            _set(el, "CIVILITE", t["sex"])
            _set(el, "NOM_USAGE", t["last"])
            _set(el, "NOM_PATRONYMIQUE", t["last"])
            _set(el, "PRENOM", t["first"])
            _set(el, "DATE_NAISSANCE", f"{self.rng.randint(1965, 1998)}-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}")
            _set(el, "GRADE", self.rng.choice(("CERTIFIE", "CERTIFIE", "AGREGE")))
            pp = el.find("PROFS_PRINC")
            if t["pp_of"]:
                pp.find("PROF_PRINC/CODE_STRUCTURE").text = t["pp_of"]
            else:
                el.remove(pp)
            discipline = el.find("DISCIPLINES/DISCIPLINE")
            discipline.set("CODE", t["discipline"])
            gestion, long_label, _ = SUBJECTS[t["discipline"]]
            _set(discipline, "LIBELLE_COURT", gestion)
            _set(discipline, "LIBELLE_LONG", long_label)
            individus.append(el)
        divisions = root.find("DONNEES/STRUCTURE/DIVISIONS")
        template = copy.deepcopy(divisions[0])
        divisions.clear()
        for level in LEVELS:
            subjects = list(level.common) + list(LVB_SHARE) + [c for s in level.barrettes.values() for c in s]
            if level.key == "T":
                subjects += ["480300", "480400"]
            for code in level.divisions:
                el = copy.deepcopy(template)
                el.set("CODE", code)
                services = el.find("SERVICES")
                service_template = copy.deepcopy(services[0])
                services.clear()
                for subject in subjects:
                    s = copy.deepcopy(service_template)
                    s.set("CODE_MATIERE", subject)
                    services.append(s)
                mefs_el = el.find("MEFS_APPARTENANCE")
                mef_template = copy.deepcopy(mefs_el[0])
                mefs_el.clear()
                mef_template.set("CODE", level.mef)
                mefs_el.append(mef_template)
                divisions.append(el)
        return _xml(root)

    def eleves_xml(self) -> bytes:
        root = copy.deepcopy(self.eleves)
        _set(root.find("PARAMETRES"), "UAJ", UAI)
        donnees = root.find("DONNEES")
        structures, eleves, options = donnees.find("STRUCTURES"), donnees.find("ELEVES"), donnees.find("OPTIONS")
        t_struct, t_eleve, t_option = (copy.deepcopy(structures[0]), copy.deepcopy(eleves[0]), copy.deepcopy(options[0]))
        t_opt_line = copy.deepcopy(t_option.find("OPTIONS_ELEVE"))
        for el in (structures, eleves, options):
            el.clear()
        for k, st in enumerate(self.students):
            sid = str(st["id"])
            s = copy.deepcopy(t_struct)
            s.set("ELEVE_ID", sid)
            s.find("STRUCTURE/CODE_STRUCTURE").text = st["division"]
            structures.append(s)
            e = copy.deepcopy(t_eleve)
            e.set("ELEVE_ID", sid)
            ine = f"{1000000000 + st['id'] * 7919 % 900000000:010d}{'ABCDEFGHJK'[st['id'] % 10]}"
            for tag, value in (("ID_NATIONAL", ine), ("INE_BEA", ine), ("ELENOET", str(2026500 + k)),
                               ("NOM", st["last"]), ("NOM_USAGE", st["last"]), ("NOM_DE_FAMILLE", st["last"]),
                               ("PRENOM", st["first"]), ("CODE_SEXE", st["sex"]), ("CODE_MEF", st["level"].mef),
                               ("DATE_NAISS", f"{self.rng.randint(1, 28):02d}/{self.rng.randint(1, 12):02d}/{st['level'].birth_year}")):
                _set(e, tag, value)
            last_year = e.find("SCOLARITE_AN_DERNIER")
            if last_year is not None:
                e.remove(last_year)
            if st["level"].key == "2":
                origin = copy.deepcopy(self.college_origin)
                _set(origin, "CODE_STRUCTURE", f"3E{self.rng.randint(1, 5)}")
            else:
                origin = copy.deepcopy(self.college_origin)
                previous = {"1": "2D", "T": "1G"}[st["level"].key]
                for tag, value in (("CODE_STRUCTURE", f"{previous}{self.rng.randint(1, 4)}"), ("CODE_RNE", UAI),
                                   ("SIGLE", "LYC"), ("DENOM_PRINC", NAME), ("LIGNE1_ADRESSE", "3 AVENUE CLAUDE BERNARD")):
                    _set(origin, tag, value)
            e.append(origin)
            eleves.append(e)
            o = copy.deepcopy(t_option)
            o.set("ELEVE_ID", sid)
            o.set("ELENOET", str(2026500 + k))
            for line in list(o):
                o.remove(line)
            for rank, (code, modality) in enumerate(st["options"], start=1):
                line = copy.deepcopy(t_opt_line)
                _set(line, "NUM_OPTION", str(rank))
                _set(line, "CODE_MODALITE_ELECT", modality)
                _set(line, "CODE_MATIERE", code)
                o.append(line)
            options.append(o)
        return _xml(root)

    def responsables_xml(self) -> bytes:
        root = copy.deepcopy(self.resp)
        _set(root.find("PARAMETRES"), "UAJ", UAI)
        donnees = root.find("DONNEES")
        personnes, responsables, adresses = donnees.find("PERSONNES"), donnees.find("RESPONSABLES"), donnees.find("ADRESSES")
        templates = {
            "M.": next(copy.deepcopy(p) for p in personnes if p.findtext("LC_CIVILITE") == "M."),
            "MME": next(copy.deepcopy(p) for p in personnes if p.findtext("LC_CIVILITE") == "MME"),
        }
        t_links = [copy.deepcopy(responsables[0]), copy.deepcopy(responsables[1])]
        t_address = copy.deepcopy(adresses[0])
        for el in (personnes, responsables, adresses):
            el.clear()
        person_id, address_id = 60001, 30001
        for st in self.students:
            a = copy.deepcopy(t_address)
            a.set("ADRESSE_ID", str(address_id))
            _set(a, "LIGNE1_ADRESSE", f"{self.rng.randint(1, 120)} RUE {self.rng.choice(self.last_names)}")
            adresses.append(a)
            for rank, civility in enumerate(("M.", "MME"), start=1):
                p = copy.deepcopy(templates[civility])
                p.set("PERSONNE_ID", str(person_id))
                first = self.rng.choice(self.adult_first_names[civility])
                for tag, value in (("NOM", st["last"]), ("NOM_USAGE", st["last"]), ("NOM_DE_FAMILLE", st["last"]),
                                   ("PRENOM", first), ("ADRESSE_ID", str(address_id)),
                                   ("MEL", f"{first.lower()}.{st['last'].lower()}{person_id}@example.fr"),
                                   ("TEL_PORTABLE", f"06{self.rng.randint(0, 99999999):08d}")):
                    _set(p, tag, value)
                personnes.append(p)
                link = copy.deepcopy(t_links[rank - 1])
                _set(link, "ELEVE_ID", str(st["id"]))
                _set(link, "PERSONNE_ID", str(person_id))
                responsables.append(link)
                person_id += 1
            address_id += 1
        return _xml(root)

    def courses_xml(self) -> bytes:
        """Cours au format `emp_sts`, SANS créneau (pas de JOUR ni d'HEURE_DEBUT)."""
        root = ET.Element("EDT_STS")
        structure = ET.SubElement(ET.SubElement(root, "DONNEES"), "STRUCTURE")
        divisions_el, groups_el = ET.SubElement(structure, "DIVISIONS"), ET.SubElement(structure, "GROUPES")
        by_division = defaultdict(list)
        for unit in self.units:
            if unit["kind"] == "division":
                by_division[unit["code"]].append(unit)

        def services(parent, units):
            services_el = ET.SubElement(parent, "SERVICES")
            for unit in units:
                service = ET.SubElement(services_el, "SERVICE", CODE_MATIERE=unit["subject"], CODE_MOD_COURS="CG")
                teacher = ET.SubElement(ET.SubElement(service, "ENSEIGNANTS"), "ENSEIGNANT", ID=unit["teacher"]["epp"], TYPE="epp")
                cours_el = ET.SubElement(teacher, "COURS_RATTACHES")
                for duration, alternation in unit["sessions"]:
                    cours = ET.SubElement(cours_el, "COURS")
                    ET.SubElement(cours, "CODE_ALTERNANCE").text = alternation
                    ET.SubElement(cours, "DUREE").text = f"{duration // 60:02d}{duration % 60:02d}"

        for code, units in by_division.items():
            services(ET.SubElement(divisions_el, "DIVISION", CODE=code), units)
        for unit in (u for u in self.units if u["kind"] == "group"):
            group = ET.SubElement(groups_el, "GROUPE", CODE=unit["code"])
            ET.SubElement(group, "LIBELLE_LONG").text = unit["label"]
            members = ET.SubElement(group, "DIVISIONS_APPARTENANCE")
            for division in unit["divisions"]:
                ET.SubElement(members, "DIVISION_APPARTENANCE", CODE=division)
            services(group, [unit])
        return _xml(root)


def generate() -> dict[str, bytes]:
    """Les quatre fichiers du lycée : nom de fichier -> contenu."""
    gen = _Generator()
    gen.make_students()
    gen.make_teachers()
    gen.plan()
    return {
        f"sts_emp_{UAI}_{YEAR}.xml": gen.sts_emp(),
        f"ElevesAvecAdresses_{UAI}_{YEAR}.xml": gen.eleves_xml(),
        f"ResponsablesAvecAdresses_{UAI}_{YEAR}.xml": gen.responsables_xml(),
        f"emp_sts_{UAI}_{YEAR}.xml": gen.courses_xml(),
    }


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    out.mkdir(parents=True, exist_ok=True)
    for name, content in generate().items():
        (out / name).write_bytes(content)
        print(out / name)
