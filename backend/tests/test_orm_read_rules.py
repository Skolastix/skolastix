"""
Droits appliqués à TOUTE lecture de l'ORM, et mode système `sudo` — voir core/system_mode.py,
architecture.md § 18.M, specs/archive/plan_import_export.md (lot 0).

Chaque test simule la frontière HTTP (`db.skolastix_user_id`, posé par current_db_user) pour un
utilisateur dont la lecture est restreinte par un domaine, puis vérifie un chemin de lecture : requête
directe, `get`, relations dans les deux sens, jointure, champ lié, sérialisation, et le mode système.
"""
import json
from datetime import date

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import AccessDeniedError, Base
from backend.app.core.system_mode import is_restricted, read_rules, sudo, system_copy, system_session
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, Partition
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

HIDDEN = "Caché"


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _grant(db, group, model, perms="r", domain=None):
    IrModelAccess.create(db, {
        "model": model, "group_id": group.id,
        "perm_read": "r" in perms, "perm_write": "w" in perms,
        "perm_create": "c" in perms, "perm_unlink": "u" in perms,
        "domain": json.dumps(domain) if domain is not None else None,
    })


def _user_with(db, grants):
    """Crée un utilisateur et son groupe, accorde `grants` [(modèle, perms, domaine)], et renvoie l'utilisateur."""
    user = User.create(db, {"first_name": "Restreint", "last_name": "Utilisateur", "email": None})
    group = ResGroup.create(db, {"name": f"Groupe {user.id}"})
    group.update(db, {"user_ids": [user.id]})
    for model, perms, domain in grants:
        _grant(db, group, model, perms, domain)
    db.commit()
    return user


def _act_as(db, user):
    db.skolastix_user_id = user.id if user is not None else None


@pytest.fixture
def school_data(db):
    """Une école, une classe, deux enseignants dont un caché, une partition et deux parties."""
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": school.id})
    visible = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Visible", "school_id": school.id})
    hidden = Teacher.create(db, {"code": "T2", "first_name": "Bob", "last_name": HIDDEN, "school_id": school.id})
    partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": division.id})
    shown_part = ClassPart.create(db, {"partition_id": partition.id, "name": "Allemand"})
    hidden_part = ClassPart.create(db, {"partition_id": partition.id, "name": HIDDEN})
    db.commit()
    return {
        "school": school.id, "division": division.id, "visible": visible.id, "hidden": hidden.id,
        "partition": partition.id, "shown_part": shown_part.id, "hidden_part": hidden_part.id,
    }


NOT_HIDDEN = [("last_name", "!=", HIDDEN)]
PART_NOT_HIDDEN = [("name", "!=", HIDDEN)]


class TestReadPaths:
    def test_select_is_filtered(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        names = db.scalars(select(Teacher.last_name)).all()
        assert names == ["Visible"]

    def test_get_of_a_hidden_record_returns_none(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        db.expunge_all()
        assert db.get(Teacher, school_data["hidden"]) is None
        assert db.get(Teacher, school_data["visible"]) is not None

    def test_one2many_is_filtered(self, db, school_data):
        _act_as(db, _user_with(db, [("partitions", "r", None), ("class_parts", "r", PART_NOT_HIDDEN)]))
        db.expunge_all()
        partition = db.get(Partition, school_data["partition"])
        assert [part.name for part in partition.class_parts] == ["Allemand"]

    def test_join_is_filtered(self, db, school_data):
        _act_as(db, _user_with(db, [("partitions", "r", None), ("class_parts", "r", PART_NOT_HIDDEN)]))
        rows = db.execute(select(ClassPart.name).join(Partition, ClassPart.partition_id == Partition.id)).all()
        assert [row.name for row in rows] == ["Allemand"]

    def test_collection_ids_in_serialization_are_filtered(self, db, school_data):
        from backend.app.core.api.generic import sqla_to_dict

        _act_as(db, _user_with(db, [("partitions", "r", None), ("class_parts", "r", PART_NOT_HIDDEN)]))
        db.expunge_all()
        data = sqla_to_dict(db.get(Partition, school_data["partition"]))
        assert data["class_part_ids"] == [school_data["shown_part"]]

    def test_model_without_any_read_right_reads_as_empty(self, db, school_data):
        _act_as(db, _user_with(db, [("partitions", "r", None)]))
        db.expunge_all()
        partition = db.get(Partition, school_data["partition"])
        assert partition.class_parts == []
        assert db.scalars(select(ClassPart)).all() == []


class TestMany2one:
    def test_unreadable_target_raises_access_denied(self, db, school_data):
        _act_as(db, _user_with(db, [("class_parts", "r", None)]))
        db.expunge_all()
        part = db.get(ClassPart, school_data["shown_part"])
        with pytest.raises(AccessDeniedError):
            _ = part.partition

    def test_readable_target_is_returned(self, db, school_data):
        _act_as(db, _user_with(db, [("class_parts", "r", None), ("partitions", "r", None)]))
        db.expunge_all()
        part = db.get(ClassPart, school_data["shown_part"])
        assert part.partition.id == school_data["partition"]

    def test_empty_foreign_key_is_none_without_error(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", None)]))
        db.expunge_all()
        teacher = db.get(Teacher, school_data["visible"])
        assert teacher.user_id is None
        assert teacher.user is None


class TestRelatedField:
    """Champs liés lus en mode système, comme Odoo (D11)."""

    def test_value_is_shown_even_when_the_target_is_unreadable(self, db, school_data):
        _act_as(db, _user_with(db, [("class_parts", "r", None)]))
        db.expunge_all()
        part = db.get(ClassPart, school_data["shown_part"])
        assert part.division_id == school_data["division"]

    def test_writing_requires_the_write_right_on_the_target(self, db, school_data):
        from backend.app.core.models.base import _write_related_values

        _act_as(db, _user_with(db, [("class_parts", "rw", None), ("partitions", "r", None)]))
        db.expunge_all()
        partition = db.get(Partition, school_data["partition"])
        with pytest.raises(AccessDeniedError):
            _write_related_values(db, partition, {"name": "Autre nom"})
        # Valeur inchangée : rien à écrire, donc aucun droit exigé.
        _write_related_values(db, partition, {"name": partition.name})


class TestRules:
    def test_unrestricted_user_gets_no_criteria(self, db, school_data):
        admin = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables])
        _act_as(db, admin)
        assert read_rules(db) == {}
        assert not is_restricted(db)

    def test_rules_are_forgotten_when_rights_change(self, db, school_data):
        user = _user_with(db, [("teachers", "r", NOT_HIDDEN)])
        _act_as(db, user)
        assert len(db.scalars(select(Teacher)).all()) == 1
        with sudo(db) as sdb:
            group = sdb.scalars(select(ResGroup).where(ResGroup.name == f"Groupe {user.id}")).one()
            _grant(sdb, group, "teachers", "r", None)
        assert len(db.scalars(select(Teacher)).all()) == 2


class TestSudo:
    def test_sudo_sees_hidden_rows_including_unflushed_writes_of_the_user(self, db, school_data):
        user = _user_with(db, [("teachers", "rwc", NOT_HIDDEN)])
        _act_as(db, user)
        Teacher.create(db, {"code": "T3", "first_name": "Cid", "last_name": HIDDEN, "school_id": school_data["school"]})
        with sudo(db) as sdb:
            assert sdb is not db
            hidden = sdb.scalars(select(Teacher).where(Teacher.last_name == HIDDEN)).all()
        assert len(hidden) == 2

    def test_rollback_also_cancels_what_sudo_wrote(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        with sudo(db) as sdb:
            Teacher.create(sdb, {"code": "T9", "first_name": "Eve", "last_name": "Temporaire", "school_id": school_data["school"]})
        db.rollback()
        _act_as(db, None)
        assert db.scalars(select(Teacher).where(Teacher.code == "T9")).first() is None

    def test_an_object_loaded_by_sudo_never_reaches_the_user_session(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        db.expunge_all()
        with sudo(db) as sdb:
            kept = sdb.get(Teacher, school_data["hidden"])
        assert kept.last_name == HIDDEN
        assert db.get(Teacher, school_data["hidden"]) is None

    def test_user_objects_are_refreshed_after_a_write_by_sudo(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        teacher = db.get(Teacher, school_data["visible"])
        assert teacher.first_name == "Ada"
        with sudo(db) as sdb:
            system_copy(sdb, teacher).update(sdb, {"first_name": "Adèle"})
        assert teacher.first_name == "Adèle"

    def test_nested_sudo_returns_the_same_session(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        with sudo(db) as outer:
            with sudo(db) as inner:
                assert inner is outer
            with sudo(outer) as again:
                assert again is outer

    def test_sudo_without_user_is_the_session_itself(self, db, school_data):
        with sudo(db) as sdb:
            assert sdb is db

    def test_sudo_for_an_unrestricted_user_suspends_the_user_on_the_same_session(self, db, school_data):
        admin = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables])
        _act_as(db, admin)
        with sudo(db) as sdb:
            assert sdb is db
            assert getattr(db, "skolastix_user_id", None) is None
        assert db.skolastix_user_id == admin.id

    def test_a_system_object_cannot_be_returned_by_an_rpc(self, db, school_data):
        from backend.app.core.api.generic import serialize_execution_result

        _act_as(db, _user_with(db, [("teachers", "r", NOT_HIDDEN)]))
        with sudo(db) as sdb:
            leaked = sdb.get(Teacher, school_data["hidden"])
        with pytest.raises(RuntimeError, match="mode système"):
            serialize_execution_result(leaked)
        serialize_execution_result(db.get(Teacher, school_data["visible"]))  # objet de l'utilisateur : accepté

    def test_writes_made_by_sudo_keep_the_user_as_author(self, db, school_data):
        user = _user_with(db, [("teachers", "r", NOT_HIDDEN)])
        _act_as(db, user)
        with sudo(db) as sdb:
            created = Teacher.create(sdb, {"code": "T8", "first_name": "Fay", "last_name": "Auteur", "school_id": school_data["school"]})
            assert created.create_user_id == user.id


class TestIntegrity:
    """Les contrôles et cascades tournent en mode système : ils voient les lignes cachées."""

    def test_a_constraint_sees_rows_hidden_from_the_user(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "rwc", NOT_HIDDEN)]))
        _act_as(db, None)
        db.get(Teacher, school_data["hidden"]).update(db, {"birth_date": date(2000, 1, 1)})
        db.commit()
        _act_as(db, db.scalars(select(User).where(User.first_name == "Restreint")).one())
        with pytest.raises(ValueError, match="existe déjà"):
            Teacher.create(db, {
                "code": "T4", "first_name": "Bob", "last_name": HIDDEN, "birth_date": date(2000, 1, 1),
                "school_id": school_data["school"],
            })

    def test_a_constraint_walking_from_self_sees_hidden_rows(self, db, school_data, monkeypatch):
        from backend.app.core.models.base import constrains

        seen = []

        @constrains("name")
        def _probe(self, sdb):
            seen.append(sorted(part.name for part in self.partition.class_parts))

        monkeypatch.setattr(ClassPart, "_check_probe_for_test", _probe, raising=False)
        _act_as(db, _user_with(db, [("class_parts", "rw", PART_NOT_HIDDEN), ("partitions", "r", None)]))
        part = db.get(ClassPart, school_data["shown_part"])
        part.update(db, {"name": "Allemand LV2"})
        assert seen == [["Allemand LV2", HIDDEN]]
        assert [p.name for p in db.get(Partition, school_data["partition"]).class_parts] == ["Allemand LV2"]

    def test_delete_cascades_to_dependents_hidden_from_the_user(self, db, school_data):
        _act_as(db, _user_with(db, [("partitions", "ru", None), ("class_parts", "r", PART_NOT_HIDDEN)]))
        db.get(Partition, school_data["partition"]).delete(db)
        db.commit()
        _act_as(db, None)
        assert db.get(ClassPart, school_data["hidden_part"]) is None
        assert db.get(ClassPart, school_data["shown_part"]) is None

    def test_a_record_created_outside_the_read_domain_is_returned_after_creation(self, db, school_data):
        _act_as(db, _user_with(db, [("teachers", "rwc", NOT_HIDDEN)]))
        created = Teacher.create(db, {"code": "T5", "first_name": "Gus", "last_name": HIDDEN, "school_id": school_data["school"]})
        assert created.last_name == HIDDEN
        created_id = created.id
        db.commit()
        db.expunge_all()
        assert db.get(Teacher, created_id) is None  # mais il reste hors de son domaine de lecture


class TestCost:
    """Surcoût du lot 0 : nul pour un utilisateur sans restriction, borné sinon."""

    @staticmethod
    def _count_queries(db, action) -> int:
        statements = []

        def count(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(test_engine, "before_cursor_execute", count)
        try:
            action()
        finally:
            event.remove(test_engine, "before_cursor_execute", count)
        return len(statements)

    def _create_teacher(self, db, code):
        return lambda: Teacher.create(db, {"code": code, "first_name": "N", "last_name": code, "school_id": 1})

    def test_no_extra_query_for_an_unrestricted_user(self, db, school_data):
        system_cost = self._count_queries(db, self._create_teacher(db, "S1"))
        admin = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables])
        _act_as(db, admin)
        read_rules(db)  # calculées une fois par requête
        self._create_teacher(db, "S2")()  # premier passage : droits de création mis en cache par SQLAlchemy
        admin_cost = self._count_queries(db, self._create_teacher(db, "S3"))
        # Contrôle du droit de création (une requête sur ir_model_access), comme avant le lot 0.
        assert admin_cost <= system_cost + 2

    def test_bounded_overhead_for_a_restricted_user(self, db, school_data):
        admin = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables])
        _act_as(db, admin)
        read_rules(db)
        self._create_teacher(db, "A1")()
        admin_cost = self._count_queries(db, self._create_teacher(db, "A2"))
        restricted = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables if table != "teachers"]
                                + [("teachers", "rwc", NOT_HIDDEN)])
        _act_as(db, restricted)
        read_rules(db)
        system_session(db)
        self._create_teacher(db, "R1")()
        restricted_cost = self._count_queries(db, self._create_teacher(db, "R2"))
        # Copie système de l'enregistrement, relecture système, et la seconde session qui oublie
        # son cache après chaque écriture de l'utilisateur (un oubli plus fin laisserait une
        # collection en cache ignorer une ligne qu'il vient de créer) : 5 requêtes mesurées.
        assert restricted_cost <= admin_cost + 6


class TestListSerializationCost:
    def _serialize_cost(self, db, user_id):
        from backend.app.core.api.generic import serialize_records
        from backend.app.core.system_mode import prefetch_for_serialization

        db.commit()
        db.skolastix_user_id = user_id
        db.expunge_all()
        parts = db.scalars(select(ClassPart)).all()
        prefetch_for_serialization(db, parts)
        # serialize_records : le chemin de la liste générique (noms des liens lus en lot).
        cost = TestCost._count_queries(db, lambda: serialize_records(parts, db))
        return cost, [row["division_id"] for row in serialize_records(parts, db)]

    def test_related_fields_of_a_list_cost_one_query_per_relation_not_per_row(self, db, school_data):
        for index in range(30):
            ClassPart.create(db, {"partition_id": school_data["partition"], "name": f"Groupe {index}"})
        admin = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables]).id
        restricted = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables if table != "partitions"]).id
        admin_cost, _ = self._serialize_cost(db, admin)
        restricted_cost, divisions = self._serialize_cost(db, restricted)
        assert set(divisions) == {school_data["division"]}  # champ lié visible sans lire la partition
        # 32 lignes : la sérialisation charge déjà les collections ligne par ligne pour tout le
        # monde ; le champ lié et le nom affiché lus en mode système n'ajoutent pas une requête
        # par ligne, seulement une poignée.
        assert restricted_cost <= admin_cost + 6


class TestActingUser:
    def test_a_constraint_using_the_author_still_sees_him_in_system_mode(self, db, school_data):
        """CustomFilter._validate_domain compile un domaine « user.id » pour l'auteur, en mode système."""
        from backend.app.core.models import CustomFilter

        admin = _user_with(db, [(table, "rwcu", None) for table in Base.metadata.tables])
        _act_as(db, admin)
        created = CustomFilter.create(db, {"name": "Mes filtres", "resource": "teachers",
                                           "domain": json.dumps([("create_user_id", "=", "user.id")])})
        assert created.user_id == admin.id
        restricted = _user_with(db, [("teachers", "r", NOT_HIDDEN), ("custom_filters", "rwc", None)])
        _act_as(db, restricted)
        CustomFilter.create(db, {"name": "Les miens", "resource": "teachers",
                                 "domain": json.dumps([("create_user_id", "=", "user.id")])})
