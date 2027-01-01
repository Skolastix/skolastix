"""
Préparation de la base du test de bout en bout du bundle servi par `spa.py`
(test_spa_bundle_e2e.py) — lancé dans un processus à part, avec `SKOLASTIX_CONFIG` pointant sur une
instance temporaire. Crée la base, un compte local administrateur, et un élève sans date de sortie.

    SKOLASTIX_CONFIG=… python -m backend.tests.spa_bundle_bootstrap <base> <courriel> <mot de passe>

Écrit sur la sortie standard, en JSON, ce dont le navigateur a besoin (identifiant de l'élève).
"""
import json
import sys


def main(slug: str, email: str, password: str) -> None:
    from backend.app.core import db_admin_ops, db_registry
    from backend.app.core.init_db import init_prod_data
    from backend.app.core.models import ResGroup, User
    from backend.app.core.models.user import UserIdentityProvider
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import Mef, MefDivision
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.student import Student

    db_admin_ops.create_database(slug)
    init_prod_data(slug=slug)
    # Mode système : la base vient d'être créée, elle n'a encore aucun utilisateur.
    db = db_registry.sessionmaker_for(slug)()
    try:
        user = User.create(db, {"first_name": "Test", "last_name": "Bundle", "email": email})
        UserIdentityProvider.register_local_password(db, user.id, email, password)
        admin = db.query(ResGroup).filter(ResGroup.name == "Admin").one()
        admin.update(db, {"user_ids": [user.id]})
        school = School.create(db, {"uai": "1234567A", "name": "Collège du bundle"})
        grade = db.query(RefGrade).filter(RefGrade.name == "6EME").first() or RefGrade.create(db, {"name": "6EME"})
        mef = Mef.create(db, {
            "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
            "max_students_per_class": 30, "forecast_student_count": 30,
        })
        division = Division.create(db, {"code": "6A", "name": "6e A", "school_id": school.id})
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
        student = Student.create(db, {"first_name": "Arthur", "last_name": "MOREAU", "mef_id": mef.id, "division_id": division.id})
        db.commit()
        print(json.dumps({"student_id": student.id}))
    finally:
        db.close()


if __name__ == "__main__":
    main(*sys.argv[1:4])
