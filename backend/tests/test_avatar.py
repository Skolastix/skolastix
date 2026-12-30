"""
Photos hors des listes, vignette et route d'avatar — audit d'architecture du 2026-12-29, FRONT-7
(architecture.md § 15.AR, core/images.py, core/api/avatar_endpoints.py).

- une colonne binaire est chargée à la demande : lire une liste ne lit pas les photos ;
- une liste (et donc une liste de choix) ne renvoie jamais la photo, seulement l'empreinte de sa
  vignette ; la fiche renvoie la photo ;
- la vignette (128 px) et son empreinte sont calculées à l'enregistrement, sur tout chemin
  d'écriture, et recalculées si un client envoie l'une ou l'autre ;
- la route d'avatar applique les droits d'une lecture ordinaire, porte la base dans l'adresse, et
  se met en cache sans revalidation quand l'empreinte de l'adresse est la bonne ;
- la migration calcule les vignettes des photos déjà enregistrées.
"""
import base64
import io
import json
import re

import pytest
from fastapi import Depends, HTTPException, Response
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import event, select, update
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from backend.app.core.database import current_db_user, get_db
from backend.app.core.images import (
    THUMBNAIL_SIZE,
    backfill_thumbnails,
    make_thumbnail,
    thumbnail_version,
)
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import Base
from backend.app.core.modules.security import sync_rights
from backend.app.main import app
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

_ACTING = {"user_id": None}


def photo_value(size=(200, 260), quality=70, mode="RGB", fmt="JPEG") -> dict:
    """Photo d'identité de synthèse : du bruit, qui se compresse mal, environ 22 ko en JPEG."""
    image = Image.effect_noise(size, 40).convert(mode)
    out = io.BytesIO()
    image.save(out, fmt, **({"quality": quality} if fmt == "JPEG" else {}))
    mime = "image/jpeg" if fmt == "JPEG" else "image/png"
    return {"filename": f"photo.{fmt.lower()}", "mime_type": mime,
            "data_base64": base64.b64encode(out.getvalue()).decode()}


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def override_current_db_user(db=Depends(get_db)):
    db.skolastix_user_id = _ACTING["user_id"]
    return db.get(User, _ACTING["user_id"]) if _ACTING["user_id"] is not None else None


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = override_current_db_user
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        sync_rights(session)
        session.commit()
        yield session
    finally:
        session.close()
        _ACTING["user_id"] = None
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client(db):
    return TestClient(app)


def _user(db, group_name=None, grants=()):
    """Un compte : membre d'un groupe existant (`group_name`), ou d'un groupe neuf doté de `grants`."""
    user = User.create(db, {"first_name": "Compte", "last_name": "Test", "email": None})
    if group_name:
        group = db.query(ResGroup).filter(ResGroup.name == group_name).one()
    else:
        group = ResGroup.create(db, {"name": f"Groupe {user.id}"})
        for model, domain in grants:
            IrModelAccess.create(db, {
                "model": model, "group_id": group.id, "perm_read": True, "perm_write": False,
                "perm_create": False, "perm_unlink": False,
                "domain": json.dumps(domain) if domain is not None else None,
            })
    group.update(db, {"user_ids": [user.id]})
    db.commit()
    return user


@pytest.fixture
def admin(db):
    user = _user(db, "Admin")
    _ACTING["user_id"] = user.id
    return user


@pytest.fixture
def teachers(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    with_photo = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Photo",
                                     "school_id": school.id, "photo": photo_value()})
    without = Teacher.create(db, {"code": "T2", "first_name": "Bob", "last_name": "Sans", "school_id": school.id})
    db.commit()
    return with_photo.id, without.id


def _avatar_url(teacher_id, version=None, field="photo", resource="teachers", base="timetable"):
    query = f"?v={version}" if version else ""
    return f"/api/avatar/{base}/{resource}/{teacher_id}/{field}{query}"


# --- Vignette ------------------------------------------------------------------------------------

class TestThumbnail:
    def test_jpeg_thumbnail_fits_128_px_and_keeps_proportions(self):
        thumbnail = make_thumbnail(photo_value(size=(700, 900), quality=90))
        assert thumbnail.startswith(b"\xff\xd8")
        with Image.open(io.BytesIO(thumbnail)) as image:
            assert max(image.size) == THUMBNAIL_SIZE
            assert image.size == (100, 128)
        assert len(thumbnail) < 12_000

    def test_transparent_image_stays_png(self):
        thumbnail = make_thumbnail(photo_value(size=(300, 300), mode="RGBA", fmt="PNG"))
        assert thumbnail.startswith(b"\x89PNG")

    def test_small_image_is_not_enlarged(self):
        with Image.open(io.BytesIO(make_thumbnail(photo_value(size=(40, 50))))) as image:
            assert image.size == (40, 50)

    @pytest.mark.parametrize("value", [
        None, {}, {"data_base64": ""}, {"data_base64": "pas du base64 !"},
        {"data_base64": base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()},
    ])
    def test_no_thumbnail_without_a_readable_image(self, value):
        assert make_thumbnail(value) is None

    def test_version_is_short_and_follows_the_content(self):
        assert thumbnail_version(None) is None
        assert len(thumbnail_version(b"abc")) == 12
        assert thumbnail_version(b"abc") != thumbnail_version(b"abd")


class TestComputedOnSave:
    def test_create_update_and_clear(self, db, teachers):
        with_photo, without = (db.get(Teacher, i) for i in teachers)
        first = with_photo.photo_128_version
        assert first and with_photo.photo_128 and without.photo_128_version is None

        with_photo.update(db, {"photo": photo_value()})
        db.commit()
        assert with_photo.photo_128_version not in (None, first)

        with_photo.update(db, {"photo": None})
        db.commit()
        assert with_photo.photo_128 is None and with_photo.photo_128_version is None

    def test_a_version_sent_by_a_client_is_recomputed(self, db, teachers):
        teacher = db.get(Teacher, teachers[0])
        expected = teacher.photo_128_version
        teacher.update(db, {"photo_128_version": "falsifiee"})
        db.commit()
        db.expire_all()
        assert db.get(Teacher, teachers[0]).photo_128_version == expected
        other = db.get(Teacher, teachers[1])
        other.update(db, {"photo_128_version": "falsifiee"})
        db.commit()
        assert other.photo_128_version is None


# --- Chargement à la demande et sérialisation ----------------------------------------------------

class TestListsWithoutPhotos:
    def test_photo_and_thumbnail_are_deferred(self, db, teachers):
        statements = []
        listener = lambda conn, cursor, statement, *args: statements.append(statement)  # noqa: E731
        event.listen(test_engine, "before_cursor_execute", listener)
        try:
            db.expire_all()
            db.scalars(select(Teacher)).all()
        finally:
            event.remove(test_engine, "before_cursor_execute", listener)
        selected = " ".join(statements)
        assert "teachers.photo_128_version" in selected
        assert "teachers.photo," not in selected and "teachers.photo " not in selected
        assert "teachers.photo_128," not in selected and "teachers.photo_128 " not in selected

    def test_list_returns_the_version_only_and_the_record_returns_the_photo(self, client, admin, teachers):
        rows = {row["id"]: row for row in client.get("/api/generic/teachers?limit=100").json()["items"]}
        with_photo = rows[teachers[0]]
        assert "photo" not in with_photo and "photo_128" not in with_photo
        assert len(with_photo["photo_128_version"]) == 12
        assert rows[teachers[1]]["photo_128_version"] is None

        record = client.get(f"/api/generic/teachers/{teachers[0]}").json()
        assert record["photo"]["data_base64"]
        assert record["photo_128_version"] == with_photo["photo_128_version"]
        assert "photo_128" not in record

    def test_photo_is_read_with_the_record_in_a_single_query(self, client, admin, teachers):
        """La fiche lit la photo avec la ligne (`undefer`), pas par une seconde requête."""
        url = f"/api/generic/teachers/{teachers[0]}"
        client.get(url)
        statements = []
        listener = lambda conn, cursor, statement, *args: statements.append(statement)  # noqa: E731
        event.listen(test_engine, "before_cursor_execute", listener)
        try:
            assert client.get(url).status_code == 200
        finally:
            event.remove(test_engine, "before_cursor_execute", listener)
        photo_reads = [s for s in statements if re.search(r"teachers\.photo\b(?!_)", s)]
        assert len(photo_reads) == 1, photo_reads

    def test_thumbnail_is_never_published(self, client, admin):
        schema = app.openapi()["components"]["schemas"]
        read = schema["teachers_ReadPayload"]["properties"]
        assert "photo" in read and "photo_128" not in read
        assert read["photo_128_version"]["hidden"] is True
        assert "photo_128" not in schema["teachers_CreatePayload"]["properties"]
        # Ligne de liste : ni la photo ni la vignette, l'empreinte seulement.
        row = schema["teachers_ListRow"]["properties"]
        assert "photo" not in row and "photo_128" not in row and "photo_128_version" in row
        items = schema["teachers_ListResponse"]["properties"]["items"]["items"]
        assert items["$ref"].endswith("/teachers_ListRow")

    def test_companions_are_not_exchanged(self):
        from backend.app.core.data_exchange.fields import field_map

        names = set(field_map(Teacher))
        assert not {"photo", "photo_128", "photo_128_version"} & names


# --- Route d'avatar ------------------------------------------------------------------------------

class TestAvatarRoute:
    def test_served_with_an_immutable_private_cache_when_the_version_matches(self, client, admin, db, teachers):
        version = db.get(Teacher, teachers[0]).photo_128_version
        response = client.get(_avatar_url(teachers[0], version))
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.headers["cache-control"] == "private, max-age=31536000, immutable"
        assert response.headers["etag"] == f'"{version}"'
        assert response.content == db.get(Teacher, teachers[0]).photo_128

    @pytest.mark.parametrize("version", [None, "perimee"])
    def test_revalidated_without_the_current_version(self, client, admin, teachers, version):
        response = client.get(_avatar_url(teachers[0], version))
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-cache"

    def test_not_modified_when_the_browser_has_it(self, client, admin, db, teachers):
        version = db.get(Teacher, teachers[0]).photo_128_version
        response = client.get(_avatar_url(teachers[0]), headers={"If-None-Match": f'"{version}"'})
        assert response.status_code == 304 and response.content == b""

    @pytest.mark.parametrize("case", ["no_photo", "unknown_record", "not_an_image", "unknown_resource", "transient"])
    def test_not_found(self, client, admin, teachers, case):
        url = {
            "no_photo": _avatar_url(teachers[1]),
            "unknown_record": _avatar_url(999_999),
            "not_an_image": _avatar_url(teachers[0], field="last_name"),
            "unknown_resource": _avatar_url(teachers[0], resource="nope"),
            "transient": _avatar_url(1, resource="wizard_data_imports", field="data_file"),
        }[case]
        assert client.get(url).status_code == 404

    def test_rights_of_an_ordinary_read(self, client, db, teachers):
        # Sans droit de lecture sur les enseignants : rien, comme une fiche inexistante.
        _ACTING["user_id"] = _user(db, grants=[("schools", None)]).id
        assert client.get(_avatar_url(teachers[0])).status_code == 404
        # Lecture restreinte par une règle qui écarte cet enseignant : introuvable.
        _ACTING["user_id"] = _user(db, grants=[("teachers", [["last_name", "!=", "Photo"]])]).id
        assert client.get(_avatar_url(teachers[0])).status_code == 404
        # La même règle laisse passer un enseignant visible.
        _ACTING["user_id"] = _user(db, grants=[("teachers", [["last_name", "=", "Photo"]])]).id
        assert client.get(_avatar_url(teachers[0])).status_code == 200

    def test_route_reads_only_the_thumbnail(self, client, admin, teachers):
        url = _avatar_url(teachers[0])
        client.get(url)
        statements = []
        listener = lambda conn, cursor, statement, *args: statements.append(statement)  # noqa: E731
        event.listen(test_engine, "before_cursor_execute", listener)
        try:
            assert client.get(url).status_code == 200
        finally:
            event.remove(test_engine, "before_cursor_execute", listener)
        reads = [s for s in statements if "FROM teachers" in s]
        assert len(reads) == 1, statements
        assert "teachers.photo_128" in reads[0] and "teachers.photo," not in reads[0]
        assert "teachers.last_name" not in reads[0]


def _request_with_path(path_params: dict, headers: dict | None = None) -> Request:
    return Request({
        "type": "http", "method": "GET", "path": "/", "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "path_params": path_params,
    })


class TestDatabaseInPath:
    """Une balise <img> n'envoie pas d'en-tête : la base de l'avatar est dans son adresse."""

    def test_path_param_names_the_database(self, monkeypatch):
        from backend.app.core import database, db_registry
        from backend.app.core.modules import upgrade

        monkeypatch.setattr(db_registry, "is_known_slug", lambda slug: slug == "college")
        monkeypatch.setattr(upgrade, "ensure_database_ready", lambda slug: None)
        response = Response()
        assert database.resolve_database(_request_with_path({"db_slug": "college"}), response) == "college"
        assert response.headers["x-skolastix-database"] == "college"
        with pytest.raises(HTTPException) as unknown:
            database.resolve_database(_request_with_path({"db_slug": "autre"}), Response())
        assert unknown.value.status_code == 404

    def test_avatar_route_is_authenticated(self):
        from backend.app.core.route_guard import _depends_on

        route = next(r for r in app.routes if getattr(r, "path", "").startswith("/api/avatar/"))
        assert route.path == "/api/avatar/{db_slug}/{resource}/{record_id}/{field}"
        assert _depends_on(route.dependant, current_db_user)


# --- Bases existantes ----------------------------------------------------------------------------

def test_backfill_computes_thumbnails_of_existing_photos(db, teachers):
    # Photo enregistrée avant la vignette : colonnes compagnes vides, comme après l'ajout du schéma.
    db.execute(update(Teacher.__table__).values(photo_128=None, photo_128_version=None))
    db.commit()
    assert backfill_thumbnails(db.connection(), Teacher) == 1
    db.commit()
    db.expire_all()
    with_photo, without = (db.get(Teacher, i) for i in teachers)
    assert with_photo.photo_128_version == thumbnail_version(with_photo.photo_128)
    assert without.photo_128 is None
    assert backfill_thumbnails(db.connection(), Teacher) == 0, "rejouée : rien à refaire"


def test_module_migration_covers_every_model_with_a_photo():
    import inspect as py_inspect

    from backend.app.core.api.generic import MODEL_MAP
    from backend.app.core.images import image_columns
    from backend.app.modules.base_school.migrations.v1_11_0 import post_photo_thumbnails  # noqa: F401

    source = py_inspect.getsource(post_photo_thumbnails)
    with_images = sorted(model.__name__ for model in set(MODEL_MAP.values()) if image_columns(model))
    assert with_images == ["NonTeachingStaff", "Student", "Teacher"]
    assert all(name in source for name in with_images)
