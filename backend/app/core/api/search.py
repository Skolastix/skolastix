"""
Recherche au serveur des listes génériques — audit d'architecture du 2026-12-29, SEP-5 temps 2
(architecture.md § 5.I).

Le même langage de domaines que les droits (`access_control.compile_search_domain`), avec une
garde pour un domaine écrit par l'utilisateur :

- seuls les champs que le modèle **publie** filtrables (`filterable` du schéma, comme le
  `searchable` de `fields_get` d'Odoo) entrent dans un domaine, et seuls les champs publiés
  triables dans un ordre (`sortable`) : jamais un champ privé (`password_hash`), jamais un champ
  calculé sans expression SQL, sauf s'il déclare une méthode de recherche (`@exposed(search=…)`,
  core/models/computed_search.py : filtrable, jamais triable) ;
- une relation traversée (`subject_id.name`, `any`, recherche par nom d'un lien) ne teste que les
  lignes de la cible que l'utilisateur a le droit de lire.

Les capacités publiées sont relevées une fois par modèle, sur le schéma de la ligne de liste que
construit `generic.py` (`register_capabilities`) : la garde lit exactement ce que l'interface lit.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import false
from sqlalchemy.orm import Session

from backend.app.core.i18n import _

# Capacités publiées par modèle : {champ: json_schema_extra du schéma de la ligne de liste}.
_CAPABILITIES: Dict[type, Dict[str, Dict[str, Any]]] = {}

# L'identifiant n'a pas de métadonnées dans le schéma : il se filtre et se trie, il ne se regroupe pas.
_ID_CAPABILITIES = {"sortable": True, "filterable": True, "groupable": False}


def register_capabilities(model: type, row_schema) -> None:
    """Relève les capacités publiées de `model` sur son schéma de ligne (generic.py, au démarrage)."""
    published = {
        name: dict(field.json_schema_extra or {}) if isinstance(field.json_schema_extra, dict) else {}
        for name, field in row_schema.model_fields.items()
    }
    if "id" in published:
        published["id"] = {**published["id"], **_ID_CAPABILITIES}
    _CAPABILITIES[model] = published


def field_capabilities(model: type) -> Dict[str, Dict[str, Any]]:
    """Capacités publiées des champs de `model` (`sortable`, `filterable`, `groupable`, `aggregator`…) ;
    `{}` pour un modèle sans route générique."""
    if model not in _CAPABILITIES:
        from backend.app.core.api.generic import MODEL_MAP, make_pydantic_model

        if model in MODEL_MAP.values():
            register_capabilities(model, make_pydantic_model(model, include_id=True, binaries=False))
        else:
            _CAPABILITIES[model] = {}
    return _CAPABILITIES[model]


def capability(model: type, name: str, key: str) -> bool:
    """Le champ `name` de `model` est-il publié avec la capacité `key` (`sortable`, `filterable`,
    `groupable`) ? Un champ non publié n'en a aucune."""
    if name == "id":
        return _ID_CAPABILITIES[key]
    published = field_capabilities(model).get(name)
    return published is not None and published.get(key, True) is not False


class ListDomainGuard:
    """Garde d'un domaine de recherche (voir `access_control.DomainGuard`) : champs publiés filtrables
    seulement, relations traversées limitées aux lignes lisibles par l'utilisateur de la session.
    Nécessaire : les règles de lecture de l'ORM (`system_mode`, § 18.M) filtrent les entités lues
    par une requête, pas celles d'une sous-requête `EXISTS` (`any`, `has`) — vérifié par
    `test_generic_search.py`."""

    def __init__(self, db: Session):
        from backend.app.core.access_control import current_user

        self.db = db
        self.user = current_user(db)

    def check(self, model: type, name: str) -> None:
        if not capability(model, name, "filterable"):
            raise ValueError(_("Le champ « {field} » ne se filtre pas côté serveur.", field=name))

    def restrict(self, model: type):
        if self.user is None:  # mode système : aucun filtre de lecture
            return None
        from backend.app.core.access_control import access_domain_clause

        has_access, clause = access_domain_clause(self.db, model, self.user, "read")
        return clause if has_access else false()

    def computed_clause(self, model: type, name: str, op: str, value):
        """Terme sur un champ calculé à méthode de recherche (`@exposed(search=…)`) : la méthode est
        appelée dans la session de l'utilisateur, avec ses règles de lecture, et rend `id in (…)` —
        combiné ensuite, comme tout le domaine, au filtre de lecture de la liste
        (core/models/computed_search.py)."""
        from backend.app.core.models.computed_search import computed_search_clause

        return computed_search_clause(self.db, model, name, op, value, guard=self)


def search_clause(db: Session, model: type, domain) -> Optional[Any]:
    """Condition SQL du domaine de recherche `domain` (JSON ou liste) sur `model`, gardée ; None :
    aucune condition. ValueError (400) sur un domaine mal formé ou un champ non filtrable."""
    from backend.app.core.access_control import compile_search_domain, current_user

    if domain is None:
        return None
    return compile_search_domain(model, domain, current_user(db), ListDomainGuard(db))


def check_order(model: Any, order: Optional[str]) -> None:
    """Refuse (ValueError, 400) un ordre qui porte sur un champ non publié triable (`parse_order`
    a déjà refusé un champ sans expression SQL)."""
    for key, _desc in model.parse_order(order):
        if not capability(model, key, "sortable"):
            raise ValueError(_("Tri impossible sur « {key} » : ce champ ne se trie pas.", key=key))
