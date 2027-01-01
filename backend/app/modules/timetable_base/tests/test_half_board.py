"""
Demi-pension, lot B1 (spec.md BR-006 et §0ter) : services à heures fixes et leurs contrôles de
conformité à la grille, dispense par ressource, mode d'évaluation par établissement, liste des
services non conformes dans l'assistant « Grille horaire » et refus de démarrer un calcul.
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.school import School
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
from backend.app.modules.timetable_base.models.half_board import (
    HalfBoardService,
    assert_half_board_services_conform,
    non_conforming_services,
    service_problems,
)
from backend.app.modules.timetable_base.wizards.grid_settings import WizardGridSettings
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

H1130, H1230, H1330 = 11 * 60 + 30, 12 * 60 + 30, 13 * 60 + 30


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        table = Base.metadata.tables["grid_day_settings"]
        for day in range(1, 8):
            opening = {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 1080} if day <= 5 else {}
            session.execute(table.insert().values(day_of_week=day, **opening))
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _service(db, **vals):
    data = {"name": "1er service", "start_minutes_after_midnight": H1130, "duration_minutes": 60, "days_of_week": [1, 2, 4, 5]}
    data.update(vals)
    return HalfBoardService.create(db, data)


class TestService:
    def test_service_conforme(self, db):
        service = _service(db)
        assert service.end_minutes_after_midnight == H1230
        assert service.days_of_week == [1, 2, 4, 5]
        assert service.for_divisions and service.for_teachers
        assert service.capacity is None
        assert service.is_conform
        assert service.display_name == "1er service (11h30–12h30)"

    def test_jours_par_defaut_du_lundi_au_vendredi(self, db):
        service = HalfBoardService.create(db, {"name": "S", "start_minutes_after_midnight": H1130, "duration_minutes": 60})
        assert service.days_of_week == [1, 2, 3, 4, 5]

    @pytest.mark.parametrize("vals, message", [
        ({"start_minutes_after_midnight": H1130 + 10}, "multiples du pas horaire"),
        ({"duration_minutes": 45}, "multiples du pas horaire"),
        ({"duration_minutes": 0}, "strictement positive"),
        ({"days_of_week": []}, "au moins un jour"),
        ({"days_of_week": [8]}, "compris entre 1"),
        ({"for_divisions": False, "for_teachers": False}, "classes, les enseignants"),
        ({"days_of_week": [6]}, "fermé"),
        ({"start_minutes_after_midnight": 17 * 60 + 30}, "déborde"),
    ])
    def test_service_non_conforme_refuse(self, db, vals, message):
        with pytest.raises(ValueError, match=message):
            _service(db, **vals)

    def test_deux_services_peuvent_se_chevaucher(self, db):
        _service(db)
        _service(db, name="Glissant", start_minutes_after_midnight=12 * 60)
        assert db.query(HalfBoardService).count() == 2


class TestDispenseEtMode:
    def test_dispense_par_defaut_faux(self, db):
        constraint = ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": 1})
        assert constraint.half_board_exempt is False



class TestParametresSysteme:
    """Mode d'évaluation et équilibrage : deux paramètres système communs à la base (spec.md §0ter)."""

    def _seed(self, db):
        from backend.app.modules.timetable_base.models.half_board import HALF_BOARD_SETTING_DEFAULTS
        return {key: SystemSetting.create(db, {"key": key, "value": value}) for key, value in HALF_BOARD_SETTING_DEFAULTS}

    def test_valeurs_par_defaut(self, db):
        from backend.app.modules.timetable_base.models.half_board import (
            HALF_BOARD_SETTING_DEFAULTS,
            class_evaluation_setting,
            half_board_balance_enabled,
        )
        # Base neuve (hooks.py) et migration 1.8.0 : « Automatique », équilibrage activé.
        assert dict(HALF_BOARD_SETTING_DEFAULTS) == {"CLASS_EVALUATION_MODE": "auto", "HALF_BOARD_BALANCE": "true"}
        # Sans ligne enregistrée, la lecture retombe sur les mêmes valeurs.
        assert class_evaluation_setting(db) == "auto" and half_board_balance_enabled(db) is True

    def test_valeur_controlee_selon_le_type_declare(self, db):
        from backend.app.modules.timetable_base.models.half_board import (
            class_evaluation_setting,
            half_board_balance_enabled,
        )
        settings = self._seed(db)
        with pytest.raises(ValueError, match="valeurs permises auto, division, students"):
            settings["CLASS_EVALUATION_MODE"].update(db, {"value": "classe"})
        settings["CLASS_EVALUATION_MODE"].update(db, {"value": "division"})
        assert class_evaluation_setting(db) == "division"
        with pytest.raises(ValueError, match="« true » ou « false »"):
            settings["HALF_BOARD_BALANCE"].update(db, {"value": "oui"})
        settings["HALF_BOARD_BALANCE"].update(db, {"value": "false"})
        assert half_board_balance_enabled(db) is False
        # Contrôle générique d'une liste déroulante d'un autre module (base_school). Le premier jour
        # de la semaine garde son propre message, plus parlant (test_grid_settings.py).
        with pytest.raises(ValueError, match="valeurs permises"):
            SystemSetting.create(db, {"key": "GROUP_NAME_NUMBER_FORMAT", "value": "zzz"})
        with pytest.raises(ValueError, match="entre 1 \\(lundi\\) et 7"):
            SystemSetting.create(db, {"key": "FIRST_DAY_OF_THE_WEEK", "value": "9"})

    def test_type_de_saisie_publie(self):
        # Page de réglages (system_setting.py::SystemSettingsForm) : un champ typé par paramètre.
        from backend.app.core.models.system_setting import SystemSettingsForm
        info = SystemSettingsForm._field_info
        assert info["HALF_BOARD_BALANCE"]["type"] == "boolean"
        assert [o["value"] for o in info["CLASS_EVALUATION_MODE"]["options"]] == ["auto", "division", "students"]
        assert info["GROUP_NAME_NUMBER_FORMAT"]["type"] == "select"
        assert info["STANDARD_TIMESLOT_DURATION"]["type"] == "number" and info["STANDARD_TIMESLOT_DURATION"]["unitLabel"] == "min"
        assert info["FIRST_DAY_OF_THE_WEEK"]["type"] == "select"
        assert info["GROUP_NAME_SEPARATOR"]["type"] == "text"
        assert info["HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT"]["widget"] == "clock_time"


class TestGrilleHoraire:
    def test_pas_horaire_change_rend_le_service_non_conforme(self, db):
        service = _service(db)
        problems = service_problems(db, service, step=60)
        assert problems and "multiples du pas horaire (60 minutes)" in problems[0]

    def test_l_assistant_liste_les_services_non_conformes_sans_bloquer(self, db):
        _service(db)
        day_rows = [
            {"day_of_week": d, "hour_day_start_minutes_after_midnight": 480 if d <= 5 else None,
             "hour_day_end_minutes_after_midnight": 1080 if d <= 5 else None}
            for d in range(1, 8)
        ]
        result = WizardGridSettings(id=1).rpc_compute_impact(db, day_rows, 60)
        assert "1 service(s) de demi-pension ne seront plus conformes" in result["confirm_html"]
        assert "Paramètres › Demi-pension" in result["confirm_html"]

    def test_l_assistant_ne_dit_rien_si_les_services_restent_conformes(self, db):
        _service(db)
        day_rows = [
            {"day_of_week": d, "hour_day_start_minutes_after_midnight": 480 if d <= 5 else None,
             "hour_day_end_minutes_after_midnight": 1080 if d <= 5 else None}
            for d in range(1, 8)
        ]
        result = WizardGridSettings(id=1).rpc_compute_impact(db, day_rows, 30)
        assert "demi-pension" not in result["confirm_html"]

    def test_le_calcul_refuse_de_demarrer_tant_qu_un_service_est_non_conforme(self, db):
        service = _service(db)
        assert_half_board_services_conform(db)  # conforme : rien
        # La grille change (fermeture du jeudi à 12h) : le service déborde ce jour-là.
        thursday = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == 4).first()
        thursday.update(db, {"hour_day_end_minutes_after_midnight": 12 * 60})
        db.expire_all()
        assert [s.id for s, _ in non_conforming_services(db)] == [service.id]
        assert db.get(HalfBoardService, service.id).is_conform is False
        with pytest.raises(ValueError, match="Le calcul ne peut pas démarrer"):
            assert_half_board_services_conform(db)


class TestApi:
    """Aller-retour par l'API générique : `days_of_week` est une liste d'entiers (JSON)."""

    @pytest.fixture
    def client(self, db):
        from fastapi.testclient import TestClient

        from backend.app.core.database import current_db_user, get_db
        from backend.app.main import app
        from backend.tests.db_test_utils import make_admin_user_override

        def override_get_db():
            session = TestSessionLocal()
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
        try:
            yield TestClient(app)
        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(current_db_user, None)

    def test_creation_et_lecture_par_l_api(self, client):
        created = client.post("/api/generic/half_board_services", json={
            "name": "2e service", "start_minutes_after_midnight": H1230, "duration_minutes": 60,
            "days_of_week": [1, 2, 4, 5], "capacity": 120,
        })
        assert created.status_code == 200, created.text
        body = created.json()
        assert body["days_of_week"] == [1, 2, 4, 5]
        assert body["is_conform"] is True
        listed = client.get("/api/generic/half_board_services").json()
        items = listed["items"] if isinstance(listed, dict) else listed
        assert [item["name"] for item in items] == ["2e service"]

    def test_service_non_conforme_refuse_par_l_api(self, client):
        response = client.post("/api/generic/half_board_services", json={
            "name": "Samedi", "start_minutes_after_midnight": H1230, "duration_minutes": 60, "days_of_week": [6],
        })
        assert response.status_code == 400
        assert "fermé" in response.text


class TestCasePauseDejeunerNonExigee:
    """La case `half_board_exempt` se saisit dans les fiches enseignant et classe (onglet
    « Contraintes mobiles ») : elle y est exposée par un champ lié vers ResourceConstraint, avec
    le libellé et l'aide du modèle. Sans ce champ lié, le formulaire affichait une case qui
    n'existait pas dans le schéma de la ressource."""

    def test_publiee_sur_les_fiches_enseignant_et_classe(self):
        from backend.app.core.api.generic import make_pydantic_model
        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.teacher import Teacher
        for model in (Teacher, Division):
            prop = make_pydantic_model(model, include_id=True).model_json_schema()["properties"]["half_board_exempt"]
            assert prop["title"] == "Pause déjeuner non exigée"
            assert prop["help"].startswith("Si coché, le calcul ne garantit plus à cette ressource une pause déjeuner")
            assert {"type": "boolean"} in prop["anyOf"]

    def test_cocher_la_case_de_la_fiche_ecrit_la_contrainte(self, db):
        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.teacher import Teacher
        school = db.query(School).first()
        teacher = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
        division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": school.id})
        assert teacher.half_board_exempt is False and division.half_board_exempt is False
        teacher.update(db, {"half_board_exempt": True})
        division.update(db, {"half_board_exempt": True})
        for resource_type, resource in (("Teacher", teacher), ("Division", division)):
            constraint = db.query(ResourceConstraint).filter_by(resource_type=resource_type, resource_id=resource.id).one()
            assert constraint.half_board_exempt is True
