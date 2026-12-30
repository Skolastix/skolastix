"""
Une ligne de contraintes horaires par ressource (audit d'architecture GEN-6 points 2 et 3) : règle
`uq_resource_constraints_resource` (core/models/unique.py). Une base d'avant timetable_base 1.12.0
peut avoir des doublons : le script `pre_delete_orphan_resource_constraints` les retire AVANT que
l'ajout automatique du schéma ne crée la contrainte (qui refuserait une table en double).
"""
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base, sqlite_foreign_keys_suspended
from backend.app.core.modules.schema import add_missing_schema
from backend.app.core.modules.upgrade import migration_versions
from backend.app.modules.timetable_base.migrations.v1_12_0 import pre_delete_orphan_resource_constraints as migration
from backend.tests.db_test_utils import drop_sqlite_unique_constraint


def test_duplicates_are_removed_before_the_constraint_is_created(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(bind=engine)
    drop_sqlite_unique_constraint(engine, "resource_constraints", "uq_resource_constraints_resource")
    with sessionmaker(bind=engine)() as db:
        from backend.app.modules.base_school.models.school import School
        from backend.app.modules.base_school.models.teacher import Teacher

        vals = {"name": "Collège"}
        if "uai" in School.__table__.columns:  # module base_school_french : code UAI obligatoire
            vals["uai"] = "0750001A"
        school = School.create(db, vals)
        teacher = Teacher.create(db, {"code": "T1", "last_name": "DUPONT", "school_id": school.id})
        db.commit()
        teacher_id = teacher.id
    with engine.begin() as connection:
        for _ in range(2):
            connection.execute(text("INSERT INTO resource_constraints (resource_type, resource_id) VALUES ('Teacher', :id)"),
                               {"id": teacher_id})
        kept = connection.execute(text("SELECT MIN(id) FROM resource_constraints")).scalar()
    with sqlite_foreign_keys_suspended(engine) as connection:
        migration.migrate(sessionmaker()(bind=connection), "1.11.0")
        assert "contrainte d'unicité uq_resource_constraints_resource" in add_missing_schema(connection, Base.metadata)
        assert connection.execute(text("SELECT id FROM resource_constraints")).scalars().all() == [kept]
        connection.commit()
    engine.dispose()


def test_the_script_runs_before_the_schema_additions():
    from backend.app.core.modules import loaded_modules

    manifest = next(module for module in loaded_modules() if module.name == "timetable_base")
    scripts = [path.name for version, directory in migration_versions(manifest) if str(version) == "1.12.0"
               for path in directory.glob("*_delete_orphan_resource_constraints.py")]
    assert scripts == ["pre_delete_orphan_resource_constraints.py"]
