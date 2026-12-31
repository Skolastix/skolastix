"""
Groupe « Gestionnaire » du socle (core/modules/security.py, core/security.json) : tous les droits
métier, sans l'administration. Profil de la personne qui construit l'emploi du temps sans gérer les
comptes, et du compte public d'une instance de démonstration (specs/architecture.md §27.I).
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import ResGroup, SystemSetting, User
from backend.app.core.models.base import AccessDeniedError, Base
from backend.app.core.modules.security import (
    ADMIN,
    CORE_TABLES,
    EXPORT_GROUP,
    GESTIONNAIRE,
    IMPORT_GROUP,
    PERMS,
    compute_rights,
    sync_rights,
)
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

CLOSED = {"users", "user_identity_providers", "res_groups", "ir_model_access", "password_reset_tokens"}


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        sync_rights(db)
        db.commit()
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _gestionnaire(db) -> User:
    """Un membre du groupe, puis la frontière HTTP simulée (voir database.py::current_db_user)."""
    user = User.create(db, {"first_name": "Gestion", "last_name": "Naire", "email": "g@example.fr"})
    group = db.query(ResGroup).filter(ResGroup.name == GESTIONNAIRE).one()
    group.update(db, {"user_ids": [user.id]})
    db.commit()
    db.skolastix_user_id = user.id
    return user


def test_rights_are_admin_rights_minus_administration():
    groups, rules = compute_rights()
    by_model = {r.model: r for r in rules if r.group == GESTIONNAIRE}
    admin_models = {r.model for r in rules if r.group == ADMIN}

    assert CLOSED.isdisjoint(by_model)
    assert by_model["system_settings"].perms == frozenset({"read"})
    # Page de réglages (system_setting.py::SystemSettingsForm) : mêmes droits que la table.
    assert by_model["system_settings_form"].perms == frozenset({"read"})
    business = admin_models - CORE_TABLES
    assert business and all(by_model[m].perms == frozenset(PERMS) and by_model[m].domain is None for m in business)
    gestionnaire = next(g for g in groups if g.name == GESTIONNAIRE)
    assert {EXPORT_GROUP, IMPORT_GROUP} <= set(gestionnaire.implies)


@pytest.mark.requires_modules("base_school_french")
def test_member_works_on_business_data(db_session):
    _gestionnaire(db_session)
    school = School.create(db_session, {"uai": "1234567A", "name": "Collège Test"})
    school.update(db_session, {"name": "Collège Renommé"})
    teacher = Teacher.create(db_session, {"code": "T1", "first_name": "A", "last_name": "B", "school_id": school.id})
    teacher.delete(db_session)
    assert [s.name for s in School.read(db_session)] == ["Collège Renommé"]


def test_member_cannot_see_accounts_or_rights(db_session):
    _gestionnaire(db_session)
    assert User.read(db_session) == []
    assert ResGroup.read(db_session) == []
    with pytest.raises(AccessDeniedError):
        User.create(db_session, {"first_name": "X", "last_name": "Y", "email": "x@example.fr"})


def test_member_reads_settings_but_cannot_change_them(db_session):
    _gestionnaire(db_session)
    setting = SystemSetting.read(db_session)[0]
    with pytest.raises(AccessDeniedError):
        setting.update(db_session, {"value": "45"})


@pytest.mark.requires_modules("base_school_french")
def test_renaming_a_person_linked_to_an_account_updates_the_account(db_session):
    # La recopie vers le compte est une conséquence de l'écriture sur la personne, faite en mode
    # système : sans elle, le Gestionnaire ne pourrait plus corriger le nom d'un enseignant.
    school = School.create(db_session, {"uai": "1234567A", "name": "Collège Test"})
    account = User.create(db_session, {"first_name": "Ancien", "last_name": "Nom", "email": "t@example.fr"})
    teacher = Teacher.create(db_session, {"code": "T1", "first_name": "Ancien", "last_name": "Nom",
                                          "school_id": school.id, "user_id": account.id})
    db_session.commit()
    _gestionnaire(db_session)

    teacher.update(db_session, {"last_name": "Nouveau"})
    db_session.commit()
    db_session.skolastix_user_id = None
    assert db_session.get(User, account.id).last_name == "Nouveau"


@pytest.mark.requires_modules("base_school_french")
def test_deleting_a_person_linked_to_an_account_stays_refused(db_session):
    # Supprimer la personne supprime son compte : c'est de la gestion de comptes.
    school = School.create(db_session, {"uai": "1234567A", "name": "Collège Test"})
    account = User.create(db_session, {"first_name": "A", "last_name": "B", "email": "t@example.fr"})
    teacher = Teacher.create(db_session, {"code": "T1", "first_name": "A", "last_name": "B",
                                          "school_id": school.id, "user_id": account.id})
    db_session.commit()
    _gestionnaire(db_session)

    with pytest.raises(AccessDeniedError):
        teacher.delete(db_session)
