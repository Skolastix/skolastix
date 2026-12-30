"""
Modèles d'export (core/models/export_template.py) et correspondances d'import mémorisées
(core/models/data_import_mapping.py, wizard.py) — voir architecture.md § 29.L.
"""
import base64
import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import (
    DataImportMapping, ExportTemplate, IrModelAccess, ResGroup, SystemSetting, User,
)
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.core.models.base import AccessDeniedError, Base
from backend.app.core.modules.security import EXPORT_GROUP, IMPORT_GROUP
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

OWN_OR_SHARED = ["|", ["user_id", "=", "user.id"], ["is_shared", "=", True]]


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _exporter(db, name):
    """Un compte avec les droits de core/security.json pour le groupe « Export de données »."""
    user = User.create(db, {"first_name": name, "last_name": name, "email": None})
    group = ResGroup.create(db, {"name": f"{EXPORT_GROUP} {name}"})
    group.update(db, {"user_ids": [user.id]})
    IrModelAccess.create(db, {"model": "export_templates", "group_id": group.id, "perm_read": True, "domain": json.dumps(OWN_OR_SHARED)})
    IrModelAccess.create(db, {"model": "export_templates", "group_id": group.id, "perm_write": True, "perm_create": True,
                              "perm_unlink": True, "domain": json.dumps([["user_id", "=", "user.id"]])})
    IrModelAccess.create(db, {"model": "teachers", "group_id": group.id, "perm_read": True})
    db.commit()
    return user.id


def _template(db, name, shared=False, paths=("last_name", "school_id/name")):
    return ExportTemplate.create(db, {"name": name, "resource": "teachers", "field_paths": json.dumps(list(paths)), "is_shared": shared})


class TestExportTemplates:
    def test_private_seen_by_its_author_only_shared_seen_by_all(self, db):
        alice, bob = _exporter(db, "Alice"), _exporter(db, "Bob")
        db.skolastix_user_id = alice
        _template(db, "Privé d'Alice")
        _template(db, "Partagé d'Alice", shared=True)
        db.commit()
        db.skolastix_user_id = bob
        assert [t.name for t in ExportTemplate.read(db)] == ["Partagé d'Alice"]
        db.skolastix_user_id = alice
        assert sorted(t.name for t in ExportTemplate.read(db)) == ["Partagé d'Alice", "Privé d'Alice"]

    def test_only_the_author_modifies_or_deletes_and_ownership_is_never_spoofed(self, db):
        alice, bob = _exporter(db, "Alice"), _exporter(db, "Bob")
        db.skolastix_user_id = alice
        shared = _template(db, "Partagé", shared=True)
        db.commit()
        db.skolastix_user_id = bob
        with pytest.raises(AccessDeniedError):
            db.get(ExportTemplate, shared.id).update(db, {"name": "Volé"})
        db.rollback()
        db.skolastix_user_id = bob
        mine = ExportTemplate.create(db, {"name": "À moi", "resource": "teachers", "field_paths": '["code"]', "user_id": alice})
        assert mine.user_id == bob

    def test_paths_are_checked_when_saving(self, db):
        db.skolastix_user_id = _exporter(db, "Alice")
        with pytest.raises(ValueError, match="inconnu"):
            _template(db, "Faux", paths=("champ_inexistant",))
        db.rollback()
        db.skolastix_user_id = None  # mode système pour créer le second compte
        db.skolastix_user_id = _exporter(db, "Carole")
        with pytest.raises(ValueError, match="au moins une colonne"):
            _template(db, "Vide", paths=())

    def test_a_path_removed_since_is_ignored_on_reading(self, db):
        db.skolastix_user_id = _exporter(db, "Alice")
        template = _template(db, "Ancien")
        db.execute(ExportTemplate.__table__.update().where(ExportTemplate.id == template.id)
                   .values(field_paths=json.dumps(["last_name", "champ_d_un_module_retire"])))
        db.expire_all()
        assert db.get(ExportTemplate, template.id).paths() == ["last_name", "champ_d_un_module_retire"]
        # Le tri entre colonnes connues et disparues est fait par l'interface
        # (utils/dataExchange.ts::templateColumns, testé par Vitest) : la lecture ne bloque pas.


def _csv(text):
    return {"filename": "export.csv", "mime_type": "text/csv", "data_base64": base64.b64encode(text.encode()).decode()}


class TestRememberedMapping:
    def test_a_successful_import_mapping_is_reproposed_for_the_same_header(self, db):
        from backend.app.core.data_exchange.wizard import WizardDataImport

        wizard = WizardDataImport(id=1)
        header = "Matricule;Prénom usuel;Nom;Collège\n"
        file1 = _csv(header + "T1;Ada;Lovelace;Collège Test\n")
        first = wizard.rpc_analyze(db, target_resource="teachers", data_file=file1)
        # « Matricule » et « Collège » ne correspondent à aucun champ : l'utilisateur les associe.
        rows = first["mapping_rows"]
        assert [row["target"] for row in rows] == [None, None, None, None]
        targets = ["code", "first_name", "last_name", "school_id"]
        for row, target in zip(rows, targets):
            row["target"] = target
        result = wizard.rpc_import(db, target_resource="teachers", data_file=file1, mapping_rows=rows)
        assert result["result_report"]["applied"]
        db.commit()
        assert db.scalars(select(DataImportMapping)).one().targets() == targets

        file2 = _csv(header.replace("Nom", "NOM") + "T2;Bob;Martin;Collège Test\n")  # même en-tête, à la casse près
        second = wizard.rpc_analyze(db, target_resource="teachers", data_file=file2)
        assert [row["target"] for row in second["mapping_rows"]] == targets
        assert "dernier import" in second["analysis_html"]

    def test_a_failed_import_remembers_nothing(self, db):
        from backend.app.core.data_exchange.wizard import WizardDataImport

        wizard = WizardDataImport(id=1)
        data_file = _csv("code;first_name;last_name;school_id\nT1;Ada;Lovelace;Inconnu\n")
        rows = wizard.rpc_analyze(db, target_resource="teachers", data_file=data_file)["mapping_rows"]
        assert not wizard.rpc_import(db, target_resource="teachers", data_file=data_file, mapping_rows=rows)["result_report"]["applied"]
        assert db.scalars(select(DataImportMapping)).all() == []
