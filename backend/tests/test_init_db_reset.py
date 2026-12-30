"""
Réinitialisation d'une base (init_db.py::drop_existing_tables, appelée par init_prod_data) : toutes
les tables disparaissent, y compris une table qu'aucun modèle ne déclare plus et qui référence
encore des tables des modèles — reste d'un ancien schéma, comme `student_class_parts` (remplacée par
`student_class_part_links`) dans une base de développement du 2026-12-30. Avec les clés étrangères
actives, `Base.metadata.drop_all()` seul échouait alors au milieu de la suppression.
"""
import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.pool import StaticPool

import backend.app.core.api.generic  # noqa: F401  (tous les modèles)
from backend.app.core.init_db import drop_existing_tables
from backend.app.core.models.base import Base
from backend.tests.db_test_utils import is_postgres_backend

pytestmark = pytest.mark.skipif(is_postgres_backend(), reason="base SQLite en mémoire, clés étrangères actives")


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        # Table orpheline, en cascade comme les anciennes tables de jointure, qui référence une table
        # remplie (`schools`) et une table supprimée avant elle (`divisions`, qui dépend de
        # `schools`) : en vidant `schools` pour la supprimer, SQLite prépare la suppression en cascade
        # dans la table orpheline et ne trouve plus `divisions`. Seul `name` est rempli : `uai` vient de
        # base_school_french, absent de la passe « socle » de la CI.
        connection.execute(text(
            "CREATE TABLE division_school_links ("
            " school_id INTEGER REFERENCES schools(id) ON DELETE CASCADE,"
            " division_id INTEGER REFERENCES divisions(id) ON DELETE CASCADE)"
        ))
        connection.execute(text("INSERT INTO schools (name) VALUES ('Collège')"))
    yield engine
    engine.dispose()


def test_drop_all_des_modeles_bute_sur_la_table_orpheline(engine):
    with pytest.raises(Exception, match="no such table"):
        Base.metadata.drop_all(bind=engine)


def test_toutes_les_tables_sont_supprimees_puis_recreees(engine):
    drop_existing_tables(engine)
    assert inspect(engine).get_table_names() == []
    Base.metadata.create_all(bind=engine)
    assert "division_school_links" not in inspect(engine).get_table_names()
    assert "schools" in inspect(engine).get_table_names()
