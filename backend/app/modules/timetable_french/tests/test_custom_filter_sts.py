"""
Filtre personnalisé sur un champ direct ajouté par ce module — test déplacé de
backend/tests/test_custom_filter.py (TestStructuralValidation), vérifications inchangées.
"""
import json

from backend.app.core.models.custom_filter import CustomFilter
from backend.tests.test_custom_filter import (  # noqa: F401  (db_session : fixture partagée)
    _make_user_as,
    _make_user_with_full_custom_filter_access,
    db_session,
)


class TestStructuralValidation:
    def test_accepts_valid_domain_on_a_direct_field(self, db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
        owner = _make_user_with_full_custom_filter_access(db_session)
        _make_user_as(db_session, owner.id)
        f = CustomFilter.create(db_session, {
            "name": "Exclues STS", "resource": "divisions",
            "domain": json.dumps([["is_excluded_from_sts", "=", True]]),
        })
        assert json.loads(f.domain) == [["is_excluded_from_sts", "=", True]]
