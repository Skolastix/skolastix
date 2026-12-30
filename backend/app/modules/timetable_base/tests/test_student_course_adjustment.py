"""
Élèves détachés et aménagements d'emploi du temps (spec.md, section du même nom) — lot 1 :
lignes de l'élève (StudentCourseAdjustment) et emploi du temps effectif (student_timetable.py).

Scénario commun : Paul, en 4e B, a maths avec sa classe le lundi de 10 h à 12 h. La 4e A a maths le
lundi de 10 h à 11 h ; un regroupement ULIS (sans classe) a lieu le lundi de 10 h à 11 h.
"""
from datetime import date

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base
from backend.app.core.models import SystemSetting
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.base_school.models.ref_accompaniment_project_type import RefAccompanimentProjectType
from backend.app.modules.base_school.models.student import StudentAccompanimentProject
from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment
from backend.app.modules.timetable_base.models.student_timetable import effective_roster, effective_timetable
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

TODAY = date.today()
DETACHED, NOT_FOLLOWED = "DETACHED", "NOT_FOLLOWED"


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        for day_of_week in range(1, 8):
            db.execute(Base.metadata.tables["grid_day_settings"].insert().values(day_of_week=day_of_week))
        db.commit()
        monday = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == 1).first()
        monday.update(db, {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 720})
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _slot(db, minutes):
    return db.query(Timeslot).filter(Timeslot.day_of_week == 1, Timeslot.minutes_from_midnight == minutes).one()


@pytest.fixture
def ctx(db_session):
    db = db_session
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "4EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF4", "name": "4e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 30,
    })
    d4a = Division.create(db, {"code": "4A", "name": "4e A", "school_id": school.id})
    d4b = Division.create(db, {"code": "4B", "name": "4e B", "school_id": school.id})
    for division in (d4a, d4b):
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    discipline = Discipline.create(db, {"code": "SCI", "name": "Sciences"})
    maths = Subject.create(db, {"code": "MATH", "code_nomenclature": "MATH1", "short_name": "Maths", "name": "Mathématiques", "discipline_id": discipline.id})
    ulis = Subject.create(db, {"code": "ULIS", "code_nomenclature": "ULIS1", "short_name": "ULIS", "name": "Regroupement ULIS", "discipline_id": discipline.id})
    t1 = Teacher.create(db, {"code": "T1", "first_name": "Marc", "last_name": "Dupont", "school_id": school.id})
    t2 = Teacher.create(db, {"code": "T2", "first_name": "Ana", "last_name": "Roux", "school_id": school.id})
    t3 = Teacher.create(db, {"code": "T3", "first_name": "Méline", "last_name": "Connan", "school_id": school.id})
    paul = Student.create(db, {"first_name": "Paul", "last_name": "Martin", "division_id": d4b.id, "mef_id": mef.id})
    lea = Student.create(db, {"first_name": "Léa", "last_name": "Petit", "division_id": d4b.id, "mef_id": mef.id})
    maths_4b = Course.create(db, {"subject_id": maths.id, "school_id": school.id, "timeslot_id": _slot(db, 600).id, "duration_minutes": 120, "teacher_ids": [t1.id], "division_ids": [d4b.id]})
    maths_4a = Course.create(db, {"subject_id": maths.id, "school_id": school.id, "timeslot_id": _slot(db, 600).id, "duration_minutes": 60, "teacher_ids": [t2.id], "division_ids": [d4a.id]})
    ulis_course = Course.create(db, {"subject_id": ulis.id, "school_id": school.id, "timeslot_id": _slot(db, 600).id, "duration_minutes": 60, "teacher_ids": [t3.id]})
    pps = RefAccompanimentProjectType.create(db, {"code": "PPS", "name": "PPS", "has_timetable_adjustment": True})
    pap = RefAccompanimentProjectType.create(db, {"code": "PAP", "name": "PAP", "has_timetable_adjustment": False})
    return {
        "school": school, "mef": mef, "d4a": d4a, "d4b": d4b, "paul": paul, "lea": lea, "maths": maths, "ulis": ulis,
        "t3": t3, "maths_4b": maths_4b, "maths_4a": maths_4a, "ulis_course": ulis_course, "pps": pps, "pap": pap,
    }


def _line(db, student, course, mode=DETACHED, **extra):
    vals = {"student_id": student.id, "course_id": course.id, "mode": mode}
    if "accompaniment_project_id" not in extra and "begin_date" not in extra:
        vals["begin_date"] = date(2000, 1, 1)
    vals.update(extra)
    return StudentCourseAdjustment.create(db, vals)


def _roster(db, course):
    return {student.first_name: mention for student, mention in effective_roster(db, course)}


def _fragments(db, student):
    return [(f.course.id, f.start, f.end, f.week_type, f.kind, f.partial) for f in effective_timetable(db, student)]


class TestEmploiDuTempsEffectif:
    def test_sans_amenagement_rien_ne_change(self, db_session, ctx):
        assert _roster(db_session, ctx["maths_4b"]) == {"Paul": None, "Léa": None}
        assert _fragments(db_session, ctx["paul"]) == [(ctx["maths_4b"].id, 600, 720, "W", "structure", False)]

    def test_detache_remplace_la_plage_commune_seulement(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        assert _roster(db_session, ctx["ulis_course"]) == {"Paul": "detached"}
        assert _roster(db_session, ctx["maths_4b"]) == {"Paul": "partial", "Léa": None}
        assert _fragments(db_session, ctx["paul"]) == [
            (ctx["ulis_course"].id, 600, 660, "W", "detached", False),
            (ctx["maths_4b"].id, 660, 720, "W", "structure", True),
        ]

    def test_detache_sur_tout_le_cours_le_retire_de_la_liste(self, db_session, ctx):
        ctx["ulis_course"].update(db_session, {"duration_minutes": 120})
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        assert _roster(db_session, ctx["maths_4b"]) == {"Léa": None}

    def test_plage_commune_calculee_semaine_par_semaine(self, db_session, ctx):
        ctx["ulis_course"].update(db_session, {"week_type": "A"})
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        fragments = _fragments(db_session, ctx["paul"])
        assert (ctx["maths_4b"].id, 600, 720, "B", "structure", True) in fragments
        assert (ctx["maths_4b"].id, 660, 720, "A", "structure", True) in fragments
        assert (ctx["ulis_course"].id, 600, 660, "A", "detached", False) in fragments

    def test_detachement_au_milieu_donne_deux_morceaux(self, db_session, ctx):
        ctx["ulis_course"].update(db_session, {"timeslot_id": _slot(db_session, 630).id})
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        assert _fragments(db_session, ctx["paul"]) == [
            (ctx["maths_4b"].id, 600, 630, "W", "structure", True),
            (ctx["ulis_course"].id, 630, 690, "W", "detached", False),
            (ctx["maths_4b"].id, 690, 720, "W", "structure", True),
        ]

    def test_non_suivi_retire_le_cours_entier(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["maths_4b"], NOT_FOLLOWED)
        assert _roster(db_session, ctx["maths_4b"]) == {"Léa": None}
        assert _fragments(db_session, ctx["paul"]) == []

    def test_inclusion_dans_une_autre_classe(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["maths_4a"])
        assert _roster(db_session, ctx["maths_4a"]) == {"Paul": "detached"}

    def test_ligne_a_venir_sans_effet_aujourdhui(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(TODAY.year + 2, 1, 1))
        assert _roster(db_session, ctx["ulis_course"]) == {}
        assert _roster(db_session, ctx["maths_4b"]) == {"Paul": None, "Léa": None}

    def test_course_student_previews_portent_la_mention(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        previews = {p["first_name"]: p["mention"] for p in ctx["maths_4b"].student_previews}
        assert previews == {"Paul": "partiel", "Léa": None}
        assert ctx["ulis_course"].student_ids == [ctx["paul"].id]


class TestReglesDeCoherence:
    def test_detache_dans_un_cours_de_sa_classe_refuse(self, db_session, ctx):
        with pytest.raises(ValueError, match="suit déjà ce cours"):
            _line(db_session, ctx["paul"], ctx["maths_4b"])

    def test_non_suivi_sur_un_cours_hors_de_sa_classe_refuse(self, db_session, ctx):
        with pytest.raises(ValueError, match="ne suit pas ce cours"):
            _line(db_session, ctx["paul"], ctx["maths_4a"], NOT_FOLLOWED)

    def test_date_de_debut_obligatoire_sans_dispositif(self, db_session, ctx):
        with pytest.raises(ValueError, match="obligatoire"):
            StudentCourseAdjustment.create(db_session, {"student_id": ctx["paul"].id, "course_id": ctx["ulis_course"].id, "mode": DETACHED})

    def test_deux_lignes_recouvrantes_sur_le_meme_cours_refusees(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(2026, 9, 1), end_date=date(2027, 2, 1))
        with pytest.raises(ValueError, match="déjà une ligne"):
            _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(2027, 1, 1))
        _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(2027, 2, 2))

    def test_cours_compose_refuse(self, db_session, ctx):
        parent = Course.create(db_session, {"school_id": ctx["school"].id, "teacher_ids": [ctx["t3"].id]})
        parent.update(db_session, {"is_composed": True})
        with pytest.raises(ValueError, match="composé"):
            _line(db_session, ctx["paul"], parent)


class TestDispositif:
    def _project(self, db, ctx, type_key="pps", student="paul", **dates):
        vals = {"student_id": ctx[student].id, "project_type_id": ctx[type_key].id}
        vals.update(dates)
        return StudentAccompanimentProject.create(db, vals)

    def test_dates_vides_suivent_le_projet(self, db_session, ctx):
        project = self._project(db_session, ctx, start_date=date(2026, 9, 1), end_date=date(2027, 7, 4))
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id)
        assert (line.effective_begin_date, line.effective_end_date) == (date(2026, 9, 1), date(2027, 7, 4))
        project.update(db_session, {"end_date": date(2027, 3, 1)})
        db_session.refresh(line)
        assert line.effective_end_date == date(2027, 3, 1)

    def test_ligne_creee_depuis_le_projet_prend_son_eleve(self, db_session, ctx):
        project = self._project(db_session, ctx)
        line = StudentCourseAdjustment.create(db_session, {"accompaniment_project_id": project.id, "course_id": ctx["ulis_course"].id, "mode": DETACHED})
        assert line.student_id == ctx["paul"].id

    def test_projet_dun_autre_eleve_refuse(self, db_session, ctx):
        project = self._project(db_session, ctx, student="lea")
        with pytest.raises(ValueError, match="autre élève"):
            _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id)

    def test_dispositif_sans_emploi_du_temps_amenage_refuse(self, db_session, ctx):
        project = self._project(db_session, ctx, type_key="pap")
        with pytest.raises(ValueError, match="ne porte pas"):
            _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id)

    def test_dates_hors_du_projet_refusees(self, db_session, ctx):
        project = self._project(db_session, ctx, start_date=date(2026, 9, 1), end_date=date(2027, 7, 4))
        with pytest.raises(ValueError, match="avant le projet"):
            _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id, begin_date=date(2026, 8, 1))

    def test_projet_avec_lignes_non_supprimable(self, db_session, ctx):
        project = self._project(db_session, ctx)
        _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id)
        with pytest.raises(Exception):
            project.delete(db_session)


class TestDerniereRessource:
    def test_eleve_detache_compte_comme_ressource(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        db_session.refresh(ctx["ulis_course"])
        ctx["ulis_course"].update(db_session, {"teacher_ids": []})
        assert ctx["ulis_course"].teachers == []


class TestRessourceEleveDetache:
    """Lot 2 : un élève détaché ne peut pas être dans deux cours qui se chevauchent (contrôle
    générique à l'enregistrement), pendant les jours où ses deux lignes sont actives."""

    def test_deux_detachements_au_meme_moment_refuses(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        with pytest.raises(ValueError, match="élève détaché"):
            _line(db_session, ctx["paul"], ctx["maths_4a"])

    def test_periodes_disjointes_autorisees(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(2026, 9, 1), end_date=date(2027, 2, 28))
        _line(db_session, ctx["paul"], ctx["maths_4a"], begin_date=date(2027, 3, 1))

    def test_semaines_differentes_autorisees(self, db_session, ctx):
        ctx["ulis_course"].update(db_session, {"week_type": "A"})
        ctx["maths_4a"].update(db_session, {"week_type": "B"})
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        _line(db_session, ctx["paul"], ctx["maths_4a"])

    def test_deplacer_un_cours_sur_un_autre_detachement_refuse(self, db_session, ctx):
        ctx["maths_4a"].update(db_session, {"timeslot_id": _slot(db_session, 480).id})
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        _line(db_session, ctx["paul"], ctx["maths_4a"])
        db_session.refresh(ctx["maths_4a"])
        with pytest.raises(ValueError, match="élève détaché"):
            ctx["maths_4a"].update(db_session, {"timeslot_id": _slot(db_session, 600).id})

    def test_cours_de_sa_classe_jamais_en_conflit(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        db_session.refresh(ctx["maths_4b"])
        ctx["maths_4b"].update(db_session, {"timeslot_id": _slot(db_session, 600).id, "duration_minutes": 60})


class TestRessourceDuCours:
    """Lot 3 : « Élèves détachés », ressource du cours (fiche cours, Fiche T)."""

    def test_ajout_cree_une_ligne_qui_commence_aujourdhui(self, db_session, ctx):
        ctx["ulis_course"].update(db_session, {"detached_student_ids": [ctx["paul"].id]})
        line = db_session.query(StudentCourseAdjustment).one()
        assert (line.student_id, line.mode.value, line.begin_date, line.accompaniment_project_id) == (ctx["paul"].id, DETACHED, TODAY, None)
        assert [s.id for s in ctx["ulis_course"].detached_students] == [ctx["paul"].id]

    def test_retrait_clot_une_ligne_commencee(self, db_session, ctx):
        from datetime import timedelta
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(2000, 1, 1))
        ctx["ulis_course"].update(db_session, {"detached_student_ids": []})
        db_session.refresh(line)
        assert line.end_date == TODAY - timedelta(days=1)
        assert ctx["ulis_course"].detached_students == []

    def test_retrait_supprime_une_ligne_a_venir(self, db_session, ctx):
        _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(TODAY.year + 2, 1, 1))
        ctx["ulis_course"].update(db_session, {"detached_student_ids": []})
        assert db_session.query(StudentCourseAdjustment).count() == 0

    def test_cours_seulement_avec_un_eleve_detache_valide(self, db_session, ctx):
        """Ergothérapie : pas d'enseignant, un seul élève détaché."""
        ergo = Course.create(db_session, {"subject_id": ctx["ulis"].id, "school_id": ctx["school"].id, "duration_minutes": 60, "detached_student_ids": [ctx["paul"].id]})
        assert [s.id for s in ergo.detached_students] == [ctx["paul"].id]


class TestImpressionEleve:
    """Lot 3 : états imprimés « Emploi du temps (élève) » et « Emplois du temps des élèves »."""

    def _body(self, html):
        return html[html.find("<body>"):]

    def test_emploi_du_temps_effectif_imprime(self, db_session, ctx):
        from backend.app.core.reports import get_report
        from backend.app.core.reports.base import render_html
        ctx["ulis_course"].update(db_session, {"timeslot_id": _slot(db_session, 630).id})
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        body = self._body(render_html(get_report("timetable_student"), db_session, [ctx["paul"].id], {}))
        assert body.count("timetable-course-box") == 3  # maths 10 h – 10 h 30, ULIS, maths 11 h 30 – 12 h
        assert body.count("partiel") == 2
        assert "Paul Martin" in body

    def test_cours_non_suivi_absent(self, db_session, ctx):
        from backend.app.core.reports import get_report
        from backend.app.core.reports.base import render_html
        _line(db_session, ctx["paul"], ctx["maths_4b"], NOT_FOLLOWED)
        body = self._body(render_html(get_report("timetable_student"), db_session, [ctx["paul"].id], {}))
        assert "timetable-course-box" not in body

    def test_une_page_par_eleve_de_la_classe(self, db_session, ctx):
        from backend.app.core.reports import get_report
        from backend.app.core.reports.base import render_html
        body = self._body(render_html(get_report("timetable_division_students"), db_session, [ctx["d4b"].id], {}))
        assert body.index("Paul Martin") > body.index("Léa Petit") or body.index("Martin") < body.index("Petit")
        assert "Paul Martin" in body and "Léa Petit" in body


class TestAccompagnants:
    """Lot 5 : accompagnants (AESH) — liens datés, suivi des heures, affectation, cours sans
    accompagnant (spec.md, « Accompagnants (AESH) »)."""

    @pytest.fixture
    def aesh(self, db_session, ctx):
        from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
        from backend.app.modules.base_school.models.student import StudentAccompanimentStaffLink
        staff = NonTeachingStaff.create(db_session, {"first_name": "Nora", "last_name": "Aesh", "role": "AESH", "school_id": ctx["school"].id})
        project = StudentAccompanimentProject.create(db_session, {"student_id": ctx["paul"].id, "project_type_id": ctx["pps"].id, "notified_accompaniment_minutes": 120})
        StudentAccompanimentStaffLink.create(db_session, {"project_id": project.id, "non_teaching_staff_id": staff.id})
        db_session.refresh(project)
        return staff, project

    def test_lien_hors_du_projet_refuse(self, db_session, ctx):
        from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
        from backend.app.modules.base_school.models.student import StudentAccompanimentStaffLink
        staff = NonTeachingStaff.create(db_session, {"first_name": "Nora", "last_name": "Aesh", "role": "AESH", "school_id": ctx["school"].id})
        project = StudentAccompanimentProject.create(db_session, {"student_id": ctx["paul"].id, "project_type_id": ctx["pps"].id, "start_date": date(2026, 9, 1), "end_date": date(2027, 7, 4)})
        with pytest.raises(ValueError, match="après le projet"):
            StudentAccompanimentStaffLink.create(db_session, {"project_id": project.id, "non_teaching_staff_id": staff.id, "end_date": date(2027, 8, 1)})

    def test_heures_et_cours_sans_accompagnant(self, db_session, ctx, aesh):
        staff, project = aesh
        assert (project.course_minutes, project.accompanied_minutes, project.unaccompanied_course_count, project.below_notification) == (120, 0, 1, True)

    def test_affectation_puis_heures_accompagnees(self, db_session, ctx, aesh):
        staff, project = aesh
        preview = project.rpc_preview_accompaniment(db_session)
        assert [(r["course_id"], r["staff_id"], r["apply"]) for r in preview["accompaniment_additions"]] == [(ctx["maths_4b"].id, staff.id, True)]
        project.rpc_apply_accompaniment(db_session, additions=preview["accompaniment_additions"], removals=[])
        db_session.refresh(ctx["maths_4b"])
        assert [s.id for s in ctx["maths_4b"].non_teaching_staffs] == [staff.id]
        fresh = db_session.get(StudentAccompanimentProject, project.id)
        db_session.refresh(fresh)
        assert (fresh.accompanied_minutes, fresh.unaccompanied_course_count, fresh.below_notification) == (120, 0, False)

    def test_cours_suivi_en_partie_laisse_de_cote(self, db_session, ctx, aesh):
        from backend.app.modules.timetable_base.models.accompaniment import accompaniment_plan
        staff, project = aesh
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        plan = accompaniment_plan(db_session, project)
        assert [e["course"].id for e in plan["additions"]] == [ctx["ulis_course"].id]
        assert [(e["course"].id, e["reason"]) for e in plan["skipped"]] == [(ctx["maths_4b"].id, "suivi en partie seulement")]

    def test_accompagnant_deja_pris_ou_indisponible(self, db_session, ctx, aesh):
        from backend.app.modules.timetable_base.models.accompaniment import accompaniment_plan
        from backend.app.modules.timetable_base.models.preference import ResourcePreference
        staff, project = aesh
        ctx["maths_4a"].update(db_session, {"non_teaching_staff_ids": [staff.id]})
        plan = accompaniment_plan(db_session, project)
        assert plan["additions"] == []
        assert "déjà dans" in plan["skipped"][0]["reason"]
        assert [e["course"].id for e in plan["removals"]] == [ctx["maths_4a"].id]

        ctx["maths_4a"].update(db_session, {"non_teaching_staff_ids": []})
        ResourcePreference.create(db_session, {"resource_type": "NonTeachingStaff", "resource_id": staff.id, "timeslot_id": _slot(db_session, 660).id, "preference_level": "Unsuited", "week_type": "W"})
        plan = accompaniment_plan(db_session, project)
        assert plan["additions"] == [] and "indisponible" in plan["skipped"][0]["reason"]

    def test_cours_sans_accompagnant_et_action_affecter(self, db_session, ctx, aesh):
        staff, project = aesh
        rows = ctx["paul"].unaccompanied_courses
        assert [(r["course_id"], r["staff_id"]) for r in rows] == [(ctx["maths_4b"].id, staff.id)]
        result = ctx["paul"].rpc_assign_staff_to_course(db_session, rows[0])
        assert "courses" in result["mutated"]
        db_session.refresh(ctx["maths_4b"])
        assert [s.id for s in ctx["maths_4b"].non_teaching_staffs] == [staff.id]
        db_session.refresh(ctx["paul"])
        assert ctx["paul"].unaccompanied_courses == []


class TestDatesQuiSuiventLeProjet:
    """Lot 4 : changement de dates d'un projet, lignes aux dates propres (spec.md, § « Dates qui
    suivent le projet »)."""

    def _project(self, db, ctx):
        return StudentAccompanimentProject.create(db, {
            "student_id": ctx["paul"].id, "project_type_id": ctx["pps"].id,
            "start_date": date(2026, 9, 1), "end_date": date(2027, 7, 4),
        })

    def test_lignes_sans_dates_suivent_sans_confirmation(self, db_session, ctx):
        project = self._project(db_session, ctx)
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id)
        assert project.save_confirmations(db_session, {"end_date": "2027-03-01"}) is None
        project.update(db_session, {"end_date": date(2027, 3, 1)})
        db_session.refresh(line)
        assert line.effective_end_date == date(2027, 3, 1)

    def test_ligne_qui_deborde_demande_confirmation(self, db_session, ctx):
        project = self._project(db_session, ctx)
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id, begin_date=date(2026, 9, 1), end_date=date(2027, 6, 1))
        spec = project.save_confirmations(db_session, {"end_date": "2027-03-01"})
        item = spec["items"][0]
        assert (item["key"], item["default"], [c["value"] for c in item["choices"]]) == (f"line:{line.id}", "shrink", ["shrink", "detach"])
        with pytest.raises(ValueError, match="propres dates"):
            project.update(db_session, {"end_date": date(2027, 3, 1)})

    def test_raccourcir_puis_decaler(self, db_session, ctx):
        project = self._project(db_session, ctx)
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id, begin_date=date(2026, 9, 1), end_date=date(2027, 6, 1))
        project._save_confirmation_answers = {f"line:{line.id}": "shrink"}
        project.update(db_session, {"end_date": date(2027, 3, 1)})
        db_session.refresh(line)
        assert line.end_date == date(2027, 3, 1)

        # La fin de la ligne est maintenant celle du projet : la décaler avec lui (choix proposé).
        spec = project.save_confirmations(db_session, {"end_date": "2027-07-04"})
        assert spec["items"][0]["default"] == "shift"
        project._save_confirmation_answers = {f"line:{line.id}": "shift"}
        project.update(db_session, {"end_date": date(2027, 7, 4)})
        db_session.refresh(line)
        assert line.end_date == date(2027, 7, 4)

    def test_detacher_du_projet(self, db_session, ctx):
        project = self._project(db_session, ctx)
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], accompaniment_project_id=project.id, begin_date=date(2027, 5, 1), end_date=date(2027, 6, 1))
        project._save_confirmation_answers = {f"line:{line.id}": "detach"}
        project.update(db_session, {"end_date": date(2027, 3, 1)})
        db_session.refresh(line)
        assert (line.accompaniment_project_id, line.begin_date, line.end_date) == (None, date(2027, 5, 1), date(2027, 6, 1))

    def test_accompagnant_hors_periode_supprime(self, db_session, ctx):
        from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
        from backend.app.modules.base_school.models.student import StudentAccompanimentStaffLink
        project = self._project(db_session, ctx)
        staff = NonTeachingStaff.create(db_session, {"first_name": "Nora", "last_name": "Aesh", "role": "AESH", "school_id": ctx["school"].id})
        link = StudentAccompanimentStaffLink.create(db_session, {"project_id": project.id, "non_teaching_staff_id": staff.id, "begin_date": date(2027, 5, 1)})
        spec = project.save_confirmations(db_session, {"end_date": "2027-03-01"})
        assert spec["items"][0]["default"] == "delete"
        project._save_confirmation_answers = {f"staff:{link.id}": "delete"}
        project.update(db_session, {"end_date": date(2027, 3, 1)})
        assert db_session.get(StudentAccompanimentStaffLink, link.id) is None

    def test_rattachement_apres_coup_aux_memes_dates(self, db_session, ctx):
        project = self._project(db_session, ctx)
        line = _line(db_session, ctx["paul"], ctx["ulis_course"], begin_date=date(2026, 9, 1), end_date=date(2027, 7, 4))
        spec = line.save_confirmations(db_session, {"accompaniment_project_id": project.id})
        assert spec["items"][0]["default"] == "follow"
        line._save_confirmation_answers = {"follow": "follow"}
        line.update(db_session, {"accompaniment_project_id": project.id})
        db_session.refresh(line)
        assert (line.begin_date, line.end_date, line.effective_end_date) == (None, None, date(2027, 7, 4))


class TestGrilleDeLEleve:
    """Filtre « Élèves » du visualiseur (archive/proposition_visualiseur_evolutions.md § 4) : mêmes morceaux
    que l'impression, posés sur les créneaux de la grille, date du jour ou premier jour de l'année."""

    def test_morceaux_poses_sur_la_grille(self, db_session, ctx):
        from backend.app.modules.timetable_base.models.student_timetable import fragment_rows
        _line(db_session, ctx["paul"], ctx["ulis_course"])
        rows = fragment_rows(db_session, ctx["paul"], TODAY)
        assert [(r["course_id"], r["timeslot_id"], r["duration_minutes"], r["kind"], r["partial"]) for r in rows] == [
            (ctx["ulis_course"].id, _slot(db_session, 600).id, 60, "detached", False),
            (ctx["maths_4b"].id, _slot(db_session, 660).id, 60, "structure", True),
        ]

    def test_date_premier_jour_si_l_annee_n_a_pas_commence(self, db_session, ctx):
        from backend.app.modules.base_school.models.period import Period
        from backend.app.modules.base_school.models.period_type import PeriodType
        from backend.app.modules.timetable_base.models.student_timetable import timetable_date
        assert timetable_date(db_session) == TODAY
        later = date(TODAY.year + 1, 9, 1)
        period_type = PeriodType.create(db_session, {"name": "Trimestres"})
        Period.create(db_session, {"code": "T1", "name": "T1", "period_type_id": period_type.id, "school_id": ctx["school"].id,
                                   "start_date": later, "end_date": date(TODAY.year + 1, 12, 1)})
        assert timetable_date(db_session) == later
