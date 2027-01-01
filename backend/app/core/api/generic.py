import inspect
from datetime import date, datetime
from typing import Any, Collection, Dict, List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, JsonValue
from sqlalchemy import JSON as SqlJSON
from sqlalchemy import LargeBinary as SqlLargeBinary
from sqlalchemy import Text as SqlText
from sqlalchemy.orm import Session

import backend.app.core.models  # noqa: F401
from backend.app.core.database import get_db
from backend.app.core.errors import ConfirmationRequiredError
from backend.app.core.i18n import _
from backend.app.core.images import binary_columns, is_binary_info
from backend.app.core.models.base import AUDIT_COLUMNS, EXTERNAL_ID_COLUMN, Base
from backend.app.core.models.stored import is_stored
from backend.app.core.modules import field_order, load_modules, ordered_names
from backend.app.core.richtext import RichText

# Modèles, extensions et assistants de tous les modules de l'instance (voir core/modules/) — ce
# sont les __init__.py des modules qui disent quoi importer : plus aucune découverte automatique.
load_modules()

router = APIRouter(prefix="/api/generic")

from backend.app.core.models.base import TransientModel, related_field

# Génération 100% automatique de la cartographie des modèles sur la base de leur table SQL
MODEL_MAP = {
    mapper.class_.__tablename__: mapper.class_
    for mapper in Base.registry.mappers
    if hasattr(mapper.class_, "__tablename__")
}

# Découvrir et ajouter dynamiquement tous les modèles transitoires (TransientModels)
def get_all_transient_models(cls):
    subclasses = set(cls.__subclasses__())
    return subclasses.union(
        [s for c in subclasses for s in get_all_transient_models(c)]
    )

for sub in get_all_transient_models(TransientModel):
    if getattr(sub, "__tablename__", None):
        MODEL_MAP[sub.__tablename__] = sub

def get_model_or_404(resource_name: str):
    if resource_name not in MODEL_MAP:
        raise HTTPException(status_code=404, detail=_("Ressource '{resource_name}' non supportée.", resource_name=resource_name))
    return MODEL_MAP[resource_name]

from pydantic import Field, create_model
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import object_session, selectinload, undefer


def sqla_to_dict(obj) -> Dict[str, Any]:
    """
    Ligne renvoyée par l'API générique pour un enregistrement, avec le nom de ses enregistrements
    liés (`relation_names`, voir core/api/relation_names.py). Pour plusieurs enregistrements, passer
    par `serialize_records`, qui lit ces noms en lot pour toute la page.
    """
    if obj is None:
        return {}
    return serialize_records([obj], binaries=True)[0]


def serialize_records(records: list, db: Optional[Session] = None, *, binaries: bool = False,
                      fields: Optional[Collection[str]] = None) -> List[Dict[str, Any]]:
    """
    Lignes de plusieurs enregistrements, avec le nom de leurs enregistrements liés lu EN LOT : une
    requête par modèle cible pour toute la liste, jamais une par ligne (architecture.md § 18.D).
    `db` : la session de la requête ; à défaut, celle des enregistrements (sans session, par
    exemple un objet pas encore enregistré, les lignes n'ont pas de `relation_names`).

    Une liste ne porte jamais les colonnes binaires (photo…) : elles ne sont même pas lues dans la
    base (chargées à la demande), une image n'y laisse que l'empreinte de sa vignette
    (core/images.py, architecture.md § 15.AR). `binaries=True` : la fiche, lecture d'UN
    enregistrement (`sqla_to_dict`).

    `fields` : projection, comme le `read(fields)` d'Odoo (audit SEP-5, BACK-2 ; architecture.md
    § 5.H) — seuls ces champs sont sérialisés, et un champ calculé non demandé n'est **pas
    évalué** ; `id` et les noms des liens demandés (`relation_names`) sont toujours fournis. None :
    tous les champs. Les champs calculés « par lot » (`@exposed(batch=…)`) sont calculés une fois
    pour toute la liste, avant les lignes.
    """
    from backend.app.core.api.relation_names import attach_relation_names

    wanted = None if fields is None else set(fields) | {"id"}
    by_model: Dict[type, List[int]] = {}
    for index, record in enumerate(records):
        if record is not None:
            by_model.setdefault(type(record), []).append(index)
    precomputed: Dict[type, Dict[str, Dict[int, Any]]] = {}
    for model, indexes in by_model.items():
        precomputed[model] = _batch_values(model, [records[i] for i in indexes], db, wanted)
    rows = [
        _record_to_dict(record, binaries=binaries, fields=wanted, precomputed=precomputed.get(type(record)))
        for record in records
    ]
    for indexes in by_model.values():
        first = records[indexes[0]]
        session = db if db is not None else (object_session(first) if hasattr(first, "__mapper__") else None)
        if session is not None:
            attach_relation_names(session, [records[i] for i in indexes], [rows[i] for i in indexes], fields=wanted)
    return rows


def _batch_values(model: type, records: list, db: Optional[Session], wanted: Optional[set]) -> Dict[str, Dict[int, Any]]:
    """
    Champs « par lot » (`@exposed(batch=…)`, core/models/base.py) des lignes d'une page : une
    exécution de chaque méthode pour toute la page. Pour un utilisateur restreint, une règle de
    lecture qui refuse en cours de calcul fait retomber chaque ligne sur sa propriété, qui rend
    alors une valeur vide pour la seule ligne concernée (§ 18.M).
    """
    from backend.app.core.models.base import AccessDeniedError, batch_fields, compute_batch

    methods = batch_fields(model) if hasattr(model, "__mapper__") else {}
    if not methods:
        return {}
    names = {name for names in methods.values() for name in names}
    if wanted is not None:
        names &= wanted
    saved = [record for record in records if getattr(record, "id", None) is not None]
    session = db if db is not None else (object_session(saved[0]) if saved else None)
    if not names or not saved or session is None:
        return {}
    try:
        return compute_batch(model, session, saved, names)
    except AccessDeniedError:
        return {}


def _record_to_dict(obj, *, binaries: bool = True, fields: Optional[set] = None,
                    precomputed: Optional[Dict[str, Dict[int, Any]]] = None) -> Dict[str, Any]:
    """
    Ligne d'un enregistrement. `fields` : les seuls champs à sérialiser (None : tous) ;
    `precomputed` : valeurs des champs « par lot » déjà calculées pour la page (`{champ: {id:
    valeur}}`), lues à la place de la propriété.
    """
    if obj is None:
        return {}
    
    names = []
    if hasattr(obj, "__table__"):
        # info={"private": True} (voir base.py) : jamais sérialisé par l'API générique, quel que
        # soit l'appelant — réservé aux colonnes qui ne doivent JAMAIS transiter par une réponse
        # HTTP générique (ex: UserIdentityProvider.password_hash), pas seulement en lecture par
        # défaut comme readOnly.
        # Colonne binaire hors de la fiche (`binaries=False`, voir serialize_records) : ni lue ni
        # renvoyée — la lire déclencherait son chargement, une requête par ligne.
        names = [
            c.name for c in obj.__table__.columns
            if not (c.info or {}).get("private") and (binaries or not is_binary_info(c.info))
        ]

    extra_fields = list(getattr(obj, "_fields", [])) + list(getattr(obj, "_extra_fields", []))
    if extra_fields:
        # Pour un TransientModel, _fields/extra_fields est la source principale, pour les autres c'est en plus des colonnes
        from backend.app.core.models.base import TransientModel
        if isinstance(obj, TransientModel):
            names = list(extra_fields)
        else:
            # Ordre stable (colonnes puis champs dérivés, dédoublonnés) : un `set` rendait l'ordre
            # des clés de la réponse aléatoire d'un démarrage à l'autre.
            names = list(dict.fromkeys(names + list(extra_fields)))
    if fields is not None:
        # Projection : un champ non demandé n'est pas même lu (un champ calculé n'est pas évalué).
        names = [name for name in names if name in fields]

    if not names and fields is None:
        return {}
        
    from backend.app.core.models.base import AccessDeniedError
    from backend.app.core.system_mode import is_restricted, sudo, system_copy

    session = object_session(obj) if hasattr(obj, "__mapper__") else None
    restricted = session is not None and getattr(obj, "id", None) is not None and is_restricted(session)
    column_names = {c.name for c in obj.__table__.columns} if hasattr(obj, "__table__") else set()
    record_id = getattr(obj, "id", None)
    d: dict[str, Any] = {}
    for field in names:
        batch = (precomputed or {}).get(field)
        if batch is not None and record_id in batch:
            val = batch[record_id]
        elif restricted and field == "display_name":
            # Le nom d'un enregistrement reste toujours visible (architecture.md § 18.D), même
            # quand il se compose de champs d'une cible que l'utilisateur ne lit pas.
            assert session is not None  # `restricted` exige une session
            with sudo(session) as sdb:  # mode système délibéré : seul le nom sort
                val = system_copy(sdb, obj).display_name
        elif restricted and field not in column_names:
            # Champ calculé qui suit une relation non lisible : valeur vide, plutôt qu'une erreur
            # qui ferait échouer toute la liste pour une seule ligne (§ 18.M).
            try:
                val = getattr(obj, field, None)
            except AccessDeniedError:
                val = None
        else:
            val = getattr(obj, field, None)
        if isinstance(val, (date, datetime)):
            d[field] = val.isoformat()
        else:
            d[field] = val
        
    # Sérialiser automatiquement toutes les relations de type collection en *_ids
    if hasattr(obj, "__mapper__"):
        for rel in obj.__mapper__.relationships:
            if rel.uselist:
                field_name = _collection_field_name(rel.key)
                if fields is not None and field_name not in fields:
                    continue
                related_objs = getattr(obj, rel.key, [])
                d[field_name] = [item.id for item in related_objs if hasattr(item, "id")]

    # Valeurs livrées par les données des modules (nomenclatures : « Demi-pensionnaire »…) traduites
    # à l'affichage, tant que l'établissement ne les a pas modifiées (voir core/i18n).
    from backend.app.core.i18n import translate_delivered_values
    d = translate_delivered_values(getattr(obj, "__tablename__", None), d)
    # Valeurs qui ne quittent jamais le serveur en clair (ex. paramètre système secret, voir
    # SystemSetting._api_masked_values) : remplacées par leur masque — seulement pour les champs
    # sérialisés (une projection n'en ajoute aucun).
    masked_values = getattr(obj, "_api_masked_values", None)
    if masked_values is not None:
        d.update({key: value for key, value in masked_values().items() if fields is None or key in d})
    return d

# Clés de `info` jamais publiées telles quelles dans le schéma : le libellé et le type ont leur
# propre traduction (title, ui_type) ; `after` (place d'un champ ajouté par un module, voir
# core/modules/extension.py) ne sert qu'à ordonner les champs côté serveur ; `required` (colonne
# facultative en base mais obligatoire pour le module qui l'ajoute, voir plus bas) n'est pas une
# propriété JSON-Schema valide à ce niveau.
# `copy` (duplication, architecture.md § 15.AM) : une décision du serveur, parfois une fonction —
# rien que l'interface ait à lire champ par champ.
# `resources` et `related_info` (colonnes de ResourceConstraint, voir HasResourceConstraint) : la
# déclaration des champs liés générés sur les ressources, pas une propriété de la colonne elle-même.
_SCHEMA_PRIVATE_INFO_KEYS = ("label", "type", "after", "before", "required", "python_type", "copy", "resources", "related_info")


def _collection_field_name(key: str) -> str:
    """Nom publié d'une relation (même règle que sqla_to_dict et make_pydantic_model)."""
    if key.endswith("ies"):
        return f"{key[:-3]}y_ids"
    if key.endswith("s"):
        return f"{key[:-1]}_ids"
    return f"{key}_ids"


def _apply_label(info, field_kwargs: dict, json_schema_extra: dict):
    """
    Porte le libellé d'un champ dans le schéma, en distinguant **trois** états — et « clé absente »
    n'est pas « None » :

    - clé absente         : aucun libellé déclaré, le frontend retombe sur le nom du champ ;
    - ``None``            : libellé explicitement supprimé. La fiche n'affiche alors AUCUN label et
                            le widget de saisie occupe la place laissée libre (voir
                            GenericForm.vue) ;
    - chaîne, même vide   : libellé affiché tel quel — `""` réserve la place sans rien écrire, ce
                            qui n'est PAS la même chose que `None`.

    Le `title` de Pydantic ne sait pas porter le deuxième cas : un `title=None` est purement et
    simplement omis du schéma, ce qui rendrait « libellé supprimé » indiscernable de « libellé non
    déclaré ». D'où le passage par `json_schema_extra`, qui sérialise bien `"label": null`.
    """
    if "label" not in info:
        return
    if info["label"] is None:
        json_schema_extra["label"] = None
    else:
        field_kwargs["title"] = info["label"]


def _publish_capabilities(json_schema_extra: dict, *, multiple: bool = False, owned: bool = False,
                          blob: bool = False, long_text: bool = False, sql: bool = True,
                          name_search: bool = False, search_method: bool = False) -> None:
    """
    Capacités d'un champ dans une liste — `sortable`, `filterable`, `groupable` —, publiées pour
    CHAQUE champ, comme `fields_get` d'Odoo (`sortable`, `searchable`, `groupable`) : l'interface
    les lit telles quelles, sans règle à elle (GenericList.vue). Déduites de la nature du champ ;
    un `info={"sortable": …}` du modèle, déjà recopié dans `json_schema_extra`, l'emporte, sauf
    pour rendre capable un champ qui ne l'est pas au serveur (voir `sql`).

    - relation multiple (`multiple`, one2many comme many2many) : pas d'ordre, donc jamais triable ;
    - one2many (`owned`) : ni filtrable ni regroupable ; un many2many est regroupable (une ligne dans
      le groupe de chacune de ses valeurs), comme chez Odoo ;
    - JSON, fichier (`blob`) : rien ;
    - texte long ou mis en forme (`long_text`) : triable et filtrable, pas regroupable (Odoo ne
      regroupe ni un `text` ni un `html`).
    - champ calculé **sans expression SQL** (`sql=False`, voir `models/base.py::field_sql_expression`) :
      ni triable, ni filtrable, ni regroupable, comme un champ calculé non stocké d'Odoo — la liste
      trie, filtre et regroupe au serveur (audit SEP-5 temps 2, architecture.md § 5.I). Exception,
      `name_search` : le nom d'usage (`display_name`) d'un modèle qui a des colonnes de nom reste
      filtrable, par `ilike`/`like` (recherche par nom). Autre exception, `search_method` : un champ
      calculé qui déclare une méthode de recherche (`@exposed(search=…)`, le `search=` d'Odoo,
      core/models/computed_search.py) est **filtrable**, et seulement filtrable.
    """
    if not sql:
        json_schema_extra["sortable"] = False
        json_schema_extra["filterable"] = (name_search or search_method) and json_schema_extra.get("filterable", True) is not False
        json_schema_extra["groupable"] = False
        json_schema_extra.pop("aggregator", None)
        return
    json_schema_extra.setdefault("sortable", not (multiple or blob))
    json_schema_extra.setdefault("filterable", not (owned or blob))
    json_schema_extra.setdefault("groupable", not (owned or blob or long_text))


def _default_aggregator(column) -> Optional[str]:
    """
    Agrégat par défaut d'une colonne dans un regroupement (`aggregator`, le `aggregator` d'un
    champ d'Odoo, lu par `read_group`) : la somme pour un nombre qui n'est ni l'identifiant, ni une
    clé étrangère, ni un booléen ; rien sinon. `info={"aggregator": None}` le retire,
    `info={"aggregator": "avg"}` en choisit un autre.
    """
    if column.name == "id" or column.foreign_keys:
        return None
    try:
        python_type = column.type.python_type
    except NotImplementedError:
        return None
    from decimal import Decimal

    if python_type is bool or not issubclass(python_type, (int, float, Decimal)):
        return None
    return "sum"


def _is_blob_info(info) -> bool:
    return (info or {}).get("type") in ("json", "binary")


def _add_relation_names_field(model, fields: dict) -> None:
    """
    `relation_names` dans le schéma de LECTURE (sans quoi la réponse, validée par ce schéma, la
    perdrait) : nom des enregistrements liés de la ligne (core/api/relation_names.py). Champ de
    support, jamais une colonne ni un champ de fiche (`hidden`), jamais accepté en entrée (absent
    des schémas de création et de mise à jour).
    """
    from backend.app.core.api.relation_names import RELATION_NAMES_FIELD, relation_fields

    if relation_fields(model):
        fields[RELATION_NAMES_FIELD] = (Optional[Dict[str, Any]], Field(None, json_schema_extra={
            "hidden": True, "readOnly": True, "sortable": False, "filterable": False, "groupable": False,
        }))


def computed_return_type(model, field: str) -> Any:
    """Type publié d'un champ calculé (`@exposed` sur une propriété) : l'annotation de retour de sa
    méthode (`-> int`, `-> bool`, `-> list[dict]`…). L'interface en tire son widget, son alignement
    et ses filtres (nombre, case à cocher…), et la réponse est validée contre lui. `Any` si la
    méthode n'est pas annotée, si l'annotation est illisible ou si son type n'a pas de forme JSON.
    Décision du 2026-12-30 (suivi de l'audit, décision n° 2) ; architecture.md § 5.J."""
    import typing

    from pydantic import TypeAdapter

    descriptor = next((klass.__dict__[field] for klass in model.__mro__ if field in klass.__dict__), None)
    getter = getattr(descriptor, "fget", None)
    if getter is None:
        return Any
    try:
        hint = typing.get_type_hints(getter).get("return")
        if hint is None or hint is Any:
            return Any
        TypeAdapter(Optional[hint]).json_schema()
    except (NameError, TypeError):
        # Nom inconnu dans l'annotation, ou type sans forme JSON (les erreurs de schéma de Pydantic
        # sont des TypeError) : le champ reste sans type.
        return Any
    return hint


def make_pydantic_model(model, all_optional=False, include_id=False, binaries=True):
    """
    Schéma d'une ressource : création (`all_optional=False`), mise à jour (`all_optional=True`),
    lecture (`include_id=True`). `binaries=False` (lecture seulement) : ligne d'une LISTE, sans les
    colonnes binaires (photo…), qu'une liste ne renvoie jamais (`serialize_records`, core/images.py) —
    sans quoi la validation de la réponse les remettrait, à `null`, et une ligne renvoyée telle quelle
    par l'interface effacerait la photo.
    """
    fields = {}
    if issubclass(model, TransientModel):
        if include_id:
            fields["id"] = (int, ...)
        field_info = getattr(model, "_field_info", {})
        for field in getattr(model, "_fields", []):
            info = field_info.get(field, {})
            field_kwargs = {}
            json_schema_extra = {}
            if info:
                json_schema_extra = {k: v for k, v in info.items() if k not in _SCHEMA_PRIVATE_INFO_KEYS}
                _apply_label(info, field_kwargs, json_schema_extra)
                if "type" in info:
                    json_schema_extra["ui_type"] = info["type"]
            _publish_capabilities(json_schema_extra, multiple=info.get("type") == "multiselect", blob=_is_blob_info(info))
            field_kwargs["json_schema_extra"] = json_schema_extra
            fields[field] = (Optional[Any], Field(None, **field_kwargs))
        if include_id:
            _add_relation_names_field(model, fields)
        suffix = "_ReadPayload" if include_id else ("_UpdatePayload" if all_optional else "_CreatePayload")
        base_name = getattr(model, "__tablename__", model.__name__)
        return create_model(f"{base_name}{suffix}", **fields)

    if include_id:
        fields["id"] = (int, ...)

    # Ordre des champs : celui de la table, sauf pour les champs ajoutés par un module, qui
    # prennent la place qu'ils déclarent (info["after"], voir core/modules/extension.py) — c'est
    # cet ordre que suivent les écrans construits à partir du modèle.
    places = field_order(model)
    columns_by_name = {column.name: column for column in model.__table__.columns}
    for column_name in ordered_names(list(columns_by_name), places):
        column = columns_by_name[column_name]
        if column.name == "id":
            continue
        if (column.name in AUDIT_COLUMNS or column.name == EXTERNAL_ID_COLUMN or is_stored(model, column.name)) and not include_id:
            # Champ calculé stocké (core/models/stored.py) : une colonne, recalculée par l'ORM,
            # jamais une entrée — comme les champs d'audit ci-dessous.
            # Champs d'audit (voir models/base.py) : présents dans le schéma de LECTURE — une vue
            # peut les afficher si elle les nomme explicitement — mais absents des schémas de
            # création et de mise à jour, exactement comme `id`. Ils ne sont pas « en lecture seule
            # par convention » : l'API n'offre tout simplement aucun moyen de les fixer, et
            # `stamp_audit_fields` les réécrit de toute façon à chaque flush.
            continue
        if (column.info or {}).get("private"):
            # Jamais exposée par l'API générique — ni lue (voir sqla_to_dict) ni acceptée en
            # entrée ici : un champ "private" n'existe tout simplement pas pour /api/generic/*.
            continue
        if not binaries and is_binary_info(column.info):
            continue
        try:
            py_type = column.type.python_type
        except NotImplementedError:
            py_type = Any
        # Type publié imposé par le modèle (ex. SystemSetting.key : une énumération des clés
        # déclarées par les modules, calculée au moment de publier le schéma).
        if callable((column.info or {}).get("python_type")):
            py_type = column.info["python_type"]()
            
        field_kwargs = {}
        json_schema_extra = {}
        if hasattr(column, "info") and column.info:
            json_schema_extra = {k: (v() if callable(v) else v) for k, v in column.info.items() if k not in _SCHEMA_PRIVATE_INFO_KEYS}
            _apply_label(column.info, field_kwargs, json_schema_extra)
            if "type" in column.info:
                json_schema_extra["ui_type"] = column.info["type"]
        # Texte long (colonne `Text`, comme le champ `Text` d'Odoo face au `Char`) : saisi dans une
        # zone sur plusieurs lignes, en fiche comme en cellule de liste (GenericForm.vue,
        # InlineTextArea.vue). info={"multiline": False} l'en dispense, info={"multiline": True}
        # l'impose à un texte court.
        if isinstance(column.type, SqlText) and "multiline" not in json_schema_extra:
            json_schema_extra["multiline"] = True
        # Texte mis en forme (type de colonne RichText, core/richtext.py) : éditeur de la fiche,
        # texte brut ailleurs. `html` reste le contenu produit par le serveur, en lecture seule.
        if isinstance(column.type, RichText) and "type" not in (column.info or {}):
            json_schema_extra["ui_type"] = "richtext"
        _publish_capabilities(
            json_schema_extra,
            multiple=(column.info or {}).get("type") == "multiselect",
            blob=isinstance(column.type, (SqlJSON, SqlLargeBinary)) or _is_blob_info(column.info),
            long_text=isinstance(column.type, (SqlText, RichText)),
        )
        if "aggregator" not in json_schema_extra and _default_aggregator(column) is not None:
            json_schema_extra["aggregator"] = _default_aggregator(column)

        # Nullabilité RÉELLE de la colonne SQL (distincte du wrapping Optional[...] ci-dessous,
        # qui ne reflète que "peut être omis d'un payload partiel" dès qu'une colonne a un default
        # — voir clean_payload : un champ non-nullable ne doit jamais offrir de bouton "effacer"
        # côté frontend, sans quoi le clic est un no-op silencieux).
        # Une colonne ajoutée par un module peut être facultative en base (pour que le module puisse
        # être retiré) tout en restant obligatoire pour lui : info={"required": True} (voir
        # specs/archive/plan_modularite.md § 6.2). Elle est alors publiée exactement comme une colonne NOT NULL.
        required_by_module = bool((column.info or {}).get("required"))
        nullable = column.nullable and not required_by_module
        json_schema_extra["nullable"] = nullable

        # Détection automatique de la ressource liée via la clé étrangère SQL
        if hasattr(column, "foreign_keys") and column.foreign_keys:
            fk_list = list(column.foreign_keys)
            if fk_list:
                target_table = fk_list[0].column.table.name
                json_schema_extra["resource"] = target_table
                
        if json_schema_extra:
            field_kwargs["json_schema_extra"] = json_schema_extra
        
        pydantic_default = None
        if column.default is not None and hasattr(column.default, "arg") and not callable(column.default.arg):
            pydantic_default = column.default.arg
        elif all_optional or column.nullable or column.server_default is not None:
            pydantic_default = None

        if pydantic_default is None and not all_optional and not nullable and column.default is None and column.server_default is None:
            fields[column.name] = (py_type, Field(..., **field_kwargs))
        else:
            fields[column.name] = (Optional[py_type], Field(pydantic_default, **field_kwargs))
            
    # Inclure également les champs virtuels et extra dans le schéma Pydantic
    extra_fields = ordered_names(list(getattr(model, "_fields", [])) + list(getattr(model, "_extra_fields", [])), places)
    for field in extra_fields:
        field_type = getattr(model, "_extra_field_types", {}).get(field, Any)
        field_kwargs = {}
        descriptor = getattr(model, field, None)
        if field_type is Any and isinstance(descriptor, related_field):
            # Champ lié : il publie le type de la colonne qu'il recopie (booléen, nombre…), comme un
            # champ `related` d'Odoo — sans quoi l'interface le traite en texte libre et l'API
            # accepte n'importe quelle valeur. Voir related_field.target_model.
            target_column = descriptor.target_column(model)
            if target_column is not None:
                try:
                    field_type = target_column.type.python_type
                except NotImplementedError:
                    pass
        if field_type is Any:
            field_type = computed_return_type(model, field)
        info = getattr(descriptor, "info", None)
        json_schema_extra = {}
        if info:
            json_schema_extra = {k: (v() if callable(v) else v) for k, v in info.items() if k not in _SCHEMA_PRIVATE_INFO_KEYS}
            _apply_label(info, field_kwargs, json_schema_extra)
            if "type" in info:
                json_schema_extra["ui_type"] = info["type"]
        # Champ calculé : capable au serveur seulement s'il a une expression SQL (architecture.md § 5.I).
        from backend.app.core.access_control import name_searchable
        from backend.app.core.models.base import field_sql_expression
        from backend.app.core.models.computed_search import search_method
        _publish_capabilities(
            json_schema_extra, multiple=(info or {}).get("type") == "multiselect", blob=_is_blob_info(info),
            sql=field_sql_expression(model, field) is not None,
            name_search=field == "display_name" and name_searchable(model),
            search_method=search_method(model, field) is not None,
        )
        field_kwargs["json_schema_extra"] = json_schema_extra
        fields[field] = (Optional[field_type], Field(None, **field_kwargs))
        
    # Détecter et inclure automatiquement toutes les relations collection dans le schéma Pydantic
    from sqlalchemy.orm import Mapper
    if hasattr(model, "__mapper__") and isinstance(model.__mapper__, Mapper):
        # Ordre des relations : sur leur nom publié (`…_ids`), comme les places déclarées par les
        # extensions (info["after"]), qui désignent toujours un champ tel qu'on le voit dans le schéma.
        relationships = {_collection_field_name(rel.key): rel for rel in model.__mapper__.relationships}
        rel_places = {_collection_field_name(key): anchor for key, anchor in places.items() if key in model.__mapper__.relationships}
        for rel in (relationships[name] for name in ordered_names(list(relationships), rel_places)):
            if rel.uselist:
                field_name = f"{rel.key}_ids"
                if rel.key.endswith("s"):
                    field_name = f"{rel.key[:-1]}_ids"
                if rel.key.endswith("ies"):
                    field_name = f"{rel.key[:-3]}y_ids"
                
                target_table = rel.mapper.class_.__tablename__
                rel_schema_extra = {"resource": target_table, "ui_type": "multiselect"}
                # Repli sur le nom du champ quand aucun libellé n'est déclaré, mais un libellé
                # déclaré à None reste None : _apply_label le porte alors dans le schéma extra,
                # et le `title` est laissé vide (voir sa docstring).
                rel_kwargs = {"title": field_name.replace("_", " ").title()}
                _apply_label(rel.info, rel_kwargs, rel_schema_extra)
                if "label" in rel_schema_extra:
                    rel_kwargs.pop("title", None)
                title = rel_kwargs.get("title")
                if rel.secondary is None:
                    # Relation 1-à-N "possédée" (pas un many-to-many via table d'association) :
                    # expose le nom de la FK de retour côté enfant, pour permettre au frontend
                    # d'ouvrir une popin CRUD générique filtrée sur ce champ (GenericListModal)
                    # sans aucune configuration ui.json dédiée. Absent pour un vrai m2m (ex:
                    # teacher_ids) où les enregistrements pointés existent indépendamment du
                    # parent et ne doivent pas être créés/supprimés depuis cette popin.
                    for local_col, remote_col in rel.local_remote_pairs:
                        if remote_col.table is rel.mapper.class_.__table__:
                            rel_schema_extra["parentField"] = rel.mapper.get_property_by_column(remote_col).key
                            break
                for k, v in rel.info.items():
                    if k not in _SCHEMA_PRIVATE_INFO_KEYS:
                        rel_schema_extra[k] = v() if callable(v) else v
                _publish_capabilities(rel_schema_extra, multiple=True, owned="parentField" in rel_schema_extra)
                # Une relation possédée (parentField présent, voir ci-dessus) accepte aussi des
                # "commandes" façon Odoo one2many — un dict {id?, **champs} par ligne plutôt qu'un
                # simple id — voir CRUDMixin._apply_owned_collection_commands (base.py,
                # architecture.md section 15.J). Un vrai many-to-many (secondary is not None, ex:
                # teacher_ids) reste strictement une liste d'ids : ses enregistrements existent
                # indépendamment du parent, ce mécanisme de commandes n'a pas de sens pour lui.
                item_type = Union[int, Dict[str, Any]] if rel.secondary is None else int
                fields[field_name] = (Optional[List[item_type]], Field(None, title=title, json_schema_extra=rel_schema_extra))
            
    if include_id:
        _add_relation_names_field(model, fields)
    suffix = "_ReadPayload" if include_id else ("_UpdatePayload" if all_optional else "_CreatePayload")
    if include_id and not binaries:
        suffix = "_ListRow"
    base_name = getattr(model, "__tablename__", model.__name__)
    config = None
    if not include_id and not all_optional and not getattr(model, "__copyable__", True):
        # Modèle non duplicable (architecture.md § 15.AM) : l'interface ne propose pas « Dupliquer ».
        config = ConfigDict(json_schema_extra={"copyable": False})
    return create_model(f"{base_name}{suffix}", __config__=config, **fields)

# Taille de page maximale de la route de liste (audit BACK-4) : sans borne, un seul
# `?limit=100000` occupait le worker unique, pour toutes les bases de l'instance, avec le seul droit
# de lecture. Le front pagine par 500 (`fetchAllGenericItems`) et ne demande jamais plus de 1 000.
MAX_LIST_LIMIT = 1000


# Paramètres de la route de liste qui ne sont jamais des filtres.
_LIST_PARAMS = ("skip", "limit", "order", "school_id", "ids", "fields", "projection", "domain")

_FIELDS_DESCRIPTION = (
    "Projection, comme le `read(fields)` d'Odoo : noms des champs à renvoyer, séparés par des virgules. "
    "Un champ calculé non demandé n'est pas évalué ; `id` et `relation_names` (noms des liens demandés) "
    "sont toujours fournis. Sans ce paramètre : tous les champs."
)
_DOMAIN_DESCRIPTION = (
    "Domaine de recherche JSON à la façon d'Odoo (`[[\"name\", \"ilike\", \"dup\"]]`), compilé au serveur "
    "comme les droits : champs publiés filtrables seulement (architecture.md § 5.I). Se combine aux autres filtres."
)
_PROJECTION_DESCRIPTION = (
    "Projection nommée déclarée par le modèle (`_projections`, ex. `grid` pour les cours de la grille), "
    "à la place de `fields`."
)


def requested_fields(model, fields: Optional[str], projection: Optional[str], allowed: Collection[str]) -> Optional[set]:
    """
    Champs demandés par `?fields=` ou `?projection=` (architecture.md § 5.H), validés contre les
    champs que la route sait renvoyer (`allowed`, ceux de son schéma) : un nom inconnu est une
    erreur 400, jamais ignoré en silence. None : pas de projection, tous les champs.
    """
    if fields is not None and projection is not None:
        raise HTTPException(status_code=400, detail=_("Les paramètres « fields » et « projection » ne se combinent pas."))
    if projection is not None:
        declared = (getattr(model, "_projections", None) or {}).get(projection)
        if declared is None:
            raise HTTPException(status_code=400, detail=_("Projection « {projection} » inconnue pour cette ressource.", projection=projection))
        names = list(declared)
    elif fields is not None:
        names = [name.strip() for name in fields.split(",") if name.strip()]
    else:
        return None
    from backend.app.core.api.relation_names import RELATION_NAMES_FIELD

    names = [name for name in names if name != RELATION_NAMES_FIELD]
    unknown = sorted(set(names) - set(allowed))
    if unknown:
        raise HTTPException(status_code=400, detail=_("Champs inconnus : {fields}.", fields=", ".join(unknown)))
    return set(names) | {"id"}


def serialization_loader_options(model, fields: Optional[Collection[str]]) -> list:
    """
    Options de chargement d'une page de `model` avant sa sérialisation : les collections publiées
    (`*_ids`) et les relations que lisent les champs calculés et liés (`field_depends`), chargées
    en une requête par relation pour toute la page (`selectinload`) au lieu d'une par ligne — pour
    les seuls champs demandés (`fields`, None : tous). Les règles de lecture s'y appliquent comme à
    un chargement à la demande (§ 18.M).
    """
    from backend.app.core.api.relation_names import relation_path_options
    from backend.app.core.models.base import field_depends

    mapper = sa_inspect(model, raiseerr=False)
    if mapper is None or not hasattr(model, "__mapper__"):
        return []
    options = [
        selectinload(rel.class_attribute) for rel in mapper.relationships
        if rel.uselist and (fields is None or _collection_field_name(rel.key) in fields)
    ]
    derived = list(getattr(model, "_fields", [])) + list(getattr(model, "_extra_fields", []))
    paths: list = []
    for name in derived:
        if fields is None or name in fields:
            paths.extend(path for path in field_depends(model, name) if path not in paths)
    return options + relation_path_options(model, paths)


def _projected_response(payload):
    """
    Réponse d'une lecture projetée (`?fields=`) : encodée telle quelle, sans passer par le schéma
    complet de la ressource, qui exigerait ses champs obligatoires et remettrait à `null` tous les
    champs non demandés. Les noms ont été validés contre ce même schéma (`requested_fields`).
    """
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import JSONResponse

    return JSONResponse(jsonable_encoder(payload))


def make_list_endpoint(model, allowed_fields: Collection[str] = ()):
    def list_endpoint(
        request: Request,
        school_id: Optional[int] = None,
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=MAX_LIST_LIMIT),
        order: Optional[str] = Query(None, description="Ordre de tri à la façon d'Odoo (« name, start_date desc »), à la place de l'ordre du modèle : champs publiés triables seulement ; un lien se trie sur le nom de l'enregistrement lié."),
        fields: Optional[str] = Query(None, description=_FIELDS_DESCRIPTION),
        projection: Optional[str] = Query(None, description=_PROJECTION_DESCRIPTION),
        search_domain: Optional[str] = Query(None, alias="domain", description=_DOMAIN_DESCRIPTION),
        db: Session = Depends(get_db)
    ):
        from backend.app.core.api.search import check_order, search_clause

        wanted = requested_fields(model, fields, projection, allowed_fields)
        # Un champ est "filtrable" s'il correspond à un attribut de classe réel (colonne, related_field,
        # relation...) ou à un champ déclaré par un TransientModel (_fields) — une seule condition
        # valable pour les deux types de modèle, pas besoin de savoir lequel on a en face.
        def is_filterable(key: str) -> bool:
            return hasattr(model, key) or key in getattr(model, "_fields", [])

        domain: dict[str, Any] = {}
        if school_id is not None and is_filterable("school_id"):
            domain["school_id"] = school_id

        # Filtre par liste d'IDs explicite (ex: "ids=12,45,78") — nécessaire pour tout consommateur
        # qui veut filtrer sur un champ dérivé non-SQL (related_field, ex: division_id/mef_id sur
        # Service : une simple property Python, pas une colonne filtrable en SQL) : plutôt que
        # filtrer côté serveur sur ce champ, on calcule les IDs pertinents côté client puis on
        # filtre ici sur `id`, une vraie colonne, toujours filtrable. Voir GenericListModal (prop
        # `ids`) et GenericPivot, architecture.md section 15.L. Passer une liste comme valeur du
        # domaine "id" est reconnu génériquement par CRUDMixin._apply_domain comme un IN(...).
        ids_param = request.query_params.get("ids")
        if ids_param:
            try:
                domain["id"] = [int(v) for v in ids_param.split(",") if v.strip() != ""]
            except ValueError:
                raise HTTPException(status_code=400, detail=_("Le paramètre 'ids' doit être une liste d'entiers séparés par des virgules."))

        for key, value in request.query_params.items():
            if key in _LIST_PARAMS or not is_filterable(key):
                continue
            # Cast du type Python de l'attribut (ex: "true" -> bool, "3" -> int) quand SQLAlchemy
            # sait en exposer un — vraie colonne SQL, mais aussi hybrid_property avec .expression
            # (ex: Timeslot.active, voir timeslot.py) : les deux exposent .type.python_type de la
            # même façon au niveau classe. Sinon (related_field, champ TransientModel...), qui
            # n'ont pas de .type, l'exception retombe sur la valeur brute.
            try:
                column_type = getattr(model, key).type.python_type
                domain[key] = (value.lower() in ("true", "1", "yes")) if column_type == bool else column_type(value)
            except Exception:  # noqa: BLE001 — valeur de la requête : un échec de conversion laisse la valeur brute
                domain[key] = value

        # `order` : ordre demandé par l'appelant (celui d'une vue, une colonne choisie…), à la place
        # de `__default_order__` — voir CRUDMixin.order_clauses. Une ressource virtuelle
        # (TransientModel) calcule ses lignes elle-même : elle n'a pas de tri SQL à proposer.
        read_kwargs: dict[str, Any] = {}
        if order is not None:
            if not hasattr(model, "order_clauses"):
                raise ValueError(_("La ressource « {resource} » ne se trie pas côté serveur.", resource=getattr(model, "__tablename__", model.__name__)))
            check_order(model, order)  # valide l'ordre avant tout comptage : 400 sur une clé inconnue
            read_kwargs["order"] = order
        # `domain` : domaine de recherche compilé au serveur (architecture.md § 5.I) ; une ressource
        # virtuelle calcule ses lignes elle-même et n'a pas de requête SQL à filtrer.
        where = None
        if search_domain:
            if not hasattr(model, "order_clauses"):
                raise ValueError(_("La ressource « {resource} » ne se filtre pas côté serveur.", resource=getattr(model, "__tablename__", model.__name__)))
            where = search_clause(db, model, search_domain)
        if where is not None:
            read_kwargs["where"] = where
        # Collections (listes `*_ids`) et relations lues par les champs calculés et liés, des seuls
        # champs demandés : chargées en une requête par relation pour toute la page.
        options = serialization_loader_options(model, wanted)
        if options:
            read_kwargs["options"] = options
        total = model.count(db, domain, where=where) if where is not None else model.count(db, domain)
        items = model.read(db, domain=domain, limit=limit, offset=skip, **read_kwargs)
        from backend.app.core.system_mode import prefetch_for_serialization
        prefetch_for_serialization(db, items)
        payload = {
            "total": total,
            "items": serialize_records(items, db, fields=wanted),
        }
        return payload if wanted is None else _projected_response(payload)
    return list_endpoint

def make_get_endpoint(model, allowed_fields: Collection[str] = ()):
    def get_endpoint(
        item_id: int,
        fields: Optional[str] = Query(None, description=_FIELDS_DESCRIPTION),
        db: Session = Depends(get_db),
    ):
        wanted = requested_fields(model, fields, None, allowed_fields)
        # La fiche est la seule lecture qui renvoie les colonnes binaires (photo…), chargées sinon à
        # la demande (core/images.py) : lues avec la ligne, dans la même requête — si elles sont
        # demandées. Une ressource virtuelle (TransientModel) n'a ni colonne ni options de chargement.
        options = tuple(undefer(getattr(model, name)) for name in binary_columns(model) if wanted is None or name in wanted)
        items = model.read(db, domain={"id": item_id}, **({"options": options} if options else {}))
        item = items[0] if items else None
        if not item:
            raise HTTPException(status_code=404, detail=_("Élément introuvable."))
        if wanted is None:
            return sqla_to_dict(item)
        return _projected_response(serialize_records([item], db, binaries=True, fields=wanted)[0])
    return get_endpoint


NAME_SEARCH_LIMIT = 20


def make_name_search_endpoint(model):
    """
    `GET /api/generic/{ressource}/name_search?q=&limit=&domain=` — le `name_search` d'Odoo (audit
    SEP-5 temps 1, FRONT-1 ; architecture.md § 5.H) : les `[id, display_name]` des enregistrements
    LISIBLES dont le nom correspond à `q`, pour les listes de choix d'une relation, sans charger
    toute la ressource liée. Droits de lecture ordinaires (filtre de lecture de l'utilisateur) ;
    le nom lui-même est lu comme les noms des liens d'une ligne (mode système, en lot, traduit).

    - `q` : chaque mot doit figurer (sans tenir compte de la casse) dans au moins une des colonnes
      de nom du modèle (`_rec_names_search`, à défaut `name`) — « dupont jean » trouve « DUPONT
      Jean ». Vide : les premiers enregistrements dans l'ordre du modèle.
    - `domain` : domaine JSON à la façon d'Odoo, en plus (le `domain` d'un champ many2one).
    - Un modèle sans colonne de nom filtre sur son `display_name`, calculé en Python, parmi ses
      enregistrements lisibles (petites tables de liaison) ; sans `q`, aucune différence.
    """
    def name_search_endpoint(
        q: str = Query("", description="Texte cherché dans le nom."),
        limit: int = Query(NAME_SEARCH_LIMIT, ge=1, le=MAX_LIST_LIMIT),
        domain: Optional[str] = Query(None, description="Domaine JSON à la façon d'Odoo, ajouté à la recherche."),
        db: Session = Depends(get_db),
    ):
        import json

        from sqlalchemy import and_, select

        from backend.app.core.access_control import _compile_domain_list, _name_search_clause, current_user
        from backend.app.core.api.relation_names import _read_names

        query = select(model.id)
        if domain:
            try:
                decoded = json.loads(domain)
            except ValueError:
                raise HTTPException(status_code=400, detail=_("Le paramètre « domain » doit être un domaine JSON."))
            if decoded:
                query = query.where(_compile_domain_list(model, decoded, current_user(db)))
        words = q.split()
        searchable = bool(getattr(model, "_rec_names_search", None)) or "name" in model.__table__.columns
        if words and searchable:
            query = query.where(and_(*[_name_search_clause(model, "ilike", word) for word in words]))
        query = model._apply_access_read_filter(db, query).order_by(*model.order_clauses())
        if words and not searchable:
            ids = list(db.scalars(query))
            names = _read_names(db, {model: set(ids)}).get(model, {}) if ids else {}
            folded = [word.casefold() for word in words]
            ids = [i for i in ids if i in names and all(word in names[i].casefold() for word in folded)][:limit]
        else:
            ids = list(db.scalars(query.limit(limit)))
            names = _read_names(db, {model: set(ids)}).get(model, {}) if ids else {}
        return [[i, names.get(i, str(i))] for i in ids]
    return name_search_endpoint

def make_create_endpoint(model, payload_schema: type[BaseModel]):
    # Schéma créé à l'exécution (make_pydantic_model) : FastAPI lit l'annotation pour valider le
    # corps de la requête ; mypy n'accepte pas une variable comme type.
    def create_endpoint(payload: payload_schema, db: Session = Depends(get_db)):  # type: ignore[valid-type]
        from backend.app.core.modules.activation import inactive_modules, strip_inactive_fields
        # Champs d'un module désactivé dans cette base (lot 10) : jamais écrits.
        body: BaseModel = payload  # une instance de `payload_schema`
        cleaned_payload = strip_inactive_fields(model, model.clean_payload(body.model_dump()), inactive_modules(db))
        # Aucune traduction d'exception ici : les exceptions métier de la couche modèle
        # (ValueError, AccessDeniedError, UnsupportedOperationError…) sont mappées une fois pour
        # toutes par core/error_handlers.py. Tout ce qui n'y figure pas est un bug et doit remonter
        # en 500 — voir architecture.md §18.J pour ce qu'un `except Exception` masquait ici.
        new_item = model.create(db, cleaned_payload)
        if new_item is None:
            from fastapi.responses import JSONResponse
            return JSONResponse(content={"id": 0, "status": "purged"})
        db.refresh(new_item)
        return sqla_to_dict(new_item)
    return create_endpoint

# Schéma de mise à jour de chaque ressource (rempli avec les routes, en fin de fichier) : relu par
# `form_update_values` pour valider des valeurs de fiche reçues hors du PATCH.
UPDATE_SCHEMAS: Dict[type, type[BaseModel]] = {}


def prepare_update_values(db: Session, item, payload: Dict[str, Any], confirmations: Optional[str] = None) -> Dict[str, Any]:
    """
    Chemin d'écriture d'une fiche (PATCH générique), de la charge utile validée par le schéma de
    mise à jour jusqu'aux valeurs que reçoit `item.update()` : nettoyage (`clean_payload`), champs
    d'un module désactivé, masques renvoyés tels quels, confirmation à l'enregistrement. Partagé par
    le PATCH et par `form_update_values` (valeurs d'une fiche passées à une méthode, comme
    `Course.place_displacing`) : une seule façon d'écrire ce qu'une fiche envoie.
    """
    from backend.app.core.modules.activation import inactive_modules, strip_inactive_fields
    model = type(item)
    # Champs d'un module désactivé dans cette base (lot 10) : ils gardent leur valeur.
    cleaned_vals = strip_inactive_fields(model, model.clean_payload(payload, allow_null=True), inactive_modules(db))
    # Masque renvoyé tel quel (le client n'a jamais eu la vraie valeur, voir sqla_to_dict) :
    # valeur inchangée, retirée avant que le modèle et ses extensions ne la voient.
    masked_values = getattr(item, "_api_masked_values", None)
    if masked_values is not None:
        for field_name, mask in masked_values().items():
            if field_name in cleaned_vals and cleaned_vals[field_name] == mask:
                del cleaned_vals[field_name]
    # Confirmation à l'enregistrement (architecture.md, « Confirmation à l'enregistrement ») : un
    # modèle qui déclare `save_confirmations(db, vals)` peut demander des choix avant d'écrire
    # (ex. lignes datées hors des nouvelles dates d'un projet). Sans réponses : 409 avec les
    # effets à confirmer ; avec `?confirmations=<json>` : les réponses sont posées sur
    # l'enregistrement (`_save_confirmation_answers`), que son update() applique.
    hook = getattr(item, "save_confirmations", None)
    if callable(hook):
        import json as _json
        answers = _json.loads(confirmations) if confirmations else None
        spec = hook(db, cleaned_vals)
        if spec and spec.get("items"):
            if answers is None:
                raise ConfirmationRequiredError(spec)
            item._save_confirmation_answers = answers
    return cleaned_vals


def form_update_values(db: Session, item, values: Dict[str, Any]) -> Dict[str, Any]:
    """
    Valeurs d'une fiche reçues en argument d'une méthode (`/call/…`) plutôt que par le PATCH —
    « Retirer et placer » depuis la fiche d'un cours (`Course.place_displacing(values=…)`), qui
    enregistre la place et la fiche dans la même transaction. Validées par le schéma de mise à jour
    de la ressource (même 422 `VALIDATION_ERROR` champ par champ que le PATCH), puis
    `prepare_update_values` ; l'appelant les passe à `item.update()` (droits d'écriture,
    `@constrains`, champs stockés : ceux de toute écriture).
    """
    from fastapi.exceptions import RequestValidationError
    from pydantic import ValidationError

    model = type(item)
    schema: type[BaseModel] = UPDATE_SCHEMAS.get(model) or make_pydantic_model(model, all_optional=True)
    try:
        payload = schema.model_validate(values).model_dump(exclude_unset=True)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    return prepare_update_values(db, item, payload)


def make_update_endpoint(model, payload_schema: type[BaseModel]):
    # Annotation construite à l'exécution, comme pour la création (voir make_create_endpoint).
    def update_endpoint(item_id: int, payload: payload_schema, confirmations: Optional[str] = None, db: Session = Depends(get_db)):  # type: ignore[valid-type]
        items = model.read(db, domain={"id": item_id})
        item = items[0] if items else None
        if not item:
            raise HTTPException(status_code=404, detail=_("Élément introuvable."))
        body: BaseModel = payload  # une instance de `payload_schema`
        cleaned_vals = prepare_update_values(db, item, body.model_dump(exclude_unset=True), confirmations)
        # Traduction des exceptions métier : core/error_handlers.py (voir create_endpoint).
        updated_item = item.update(db, cleaned_vals)
        if updated_item is None:
            return {"id": item_id, "status": "purged"}
        # db.refresh() DISCARDE tout changement d'attribut non flushé (remplacé par l'état
        # actuellement en base) : un modèle qui, comme Course.update(), continue à modifier
        # self APRÈS le dernier flush interne à CRUDMixin.update() (ex: recompute_status(),
        # appelée après le flush de la ligne 476/486 de base.py) verrait ces changements
        # silencieusement perdus par le refresh ci-dessous sans ce flush préalable.
        db.flush()
        # Une ressource virtuelle (TransientModel, ex. la page de réglages) n'a rien à recharger :
        # son update() renvoie déjà l'enregistrement relu.
        if hasattr(updated_item, "__mapper__"):
            db.refresh(updated_item)
        return sqla_to_dict(updated_item)
    return update_endpoint

def make_onchange_endpoint(model):
    from pydantic import BaseModel
    
    class OnchangePayload(BaseModel):
        values: dict
        field_changed: str
        
    def onchange_endpoint(payload: OnchangePayload, db: Session = Depends(get_db)):
        try:
            # L'instance de brouillon reste en mémoire (voir process_onchange) : db ne sert qu'aux
            # méthodes @onchange qui déclarent un paramètre `db` pour résoudre une relation en
            # lecture seule (ex: address_city_id -> RefCity.country_id).
            diff = model.process_onchange(db, payload.values, payload.field_changed)
            return {"status": "success", "diff": diff}
        except Exception as e:  # noqa: BLE001 — @onchange, code métier arbitraire : l'erreur va au formulaire
            return {"status": "error", "message": str(e), "diff": {}}
    
    return onchange_endpoint

def make_defaults_endpoint(model):
    from pydantic import BaseModel

    class DefaultsPayload(BaseModel):
        context: dict = {}

    def defaults_endpoint(payload: DefaultsPayload, db: Session = Depends(get_db)):
        # 1. Défauts statiques déjà connus du schéma (column.default), même logique que
        # make_pydantic_model — pour que le frontend n'ait pas à dupliquer field.default.
        defaults = {}
        if hasattr(model, "__table__"):
            for column in model.__table__.columns:
                if column.default is not None and hasattr(column.default, "arg") and not callable(column.default.arg):
                    defaults[column.name] = column.default.arg
        # 2. Défauts calculés dynamiquement par le modèle à partir du contexte (voir
        # CRUDMixin.default_get, pendant de default_get() côté Odoo). Traduction des exceptions
        # métier : core/error_handlers.py (voir create_endpoint).
        dynamic_defaults = model.default_get(db, payload.context)
        defaults.update(dynamic_defaults or {})
        return defaults

    return defaults_endpoint

def require_delete_confirmation(db: Session, records: list, confirmations: Optional[str]) -> None:
    """
    Confirmation à la suppression (`CRUDMixin.delete_confirmations`, audit d'architecture SEP-4) :
    si la suppression de l'un des enregistrements a des effets ailleurs, et que l'appel ne porte
    pas `?confirmations=<json>`, rien n'est supprimé et la réponse est 409 `confirmation_required`
    avec ces effets (fusionnés pour une sélection). L'interface les montre (useSaveConfirmation.ts)
    puis rejoue la même suppression, confirmée. Les effets eux-mêmes sont appliqués par `delete()`,
    dans la même transaction que la suppression, que l'appel soit confirmé ou non : un appel direct
    à l'API qui confirme d'emblée les subit aussi.
    """
    if confirmations is not None:
        return
    from backend.app.core.models.base import merge_confirmations

    specs = []
    for record in records:
        hook = getattr(record, "delete_confirmations", None)
        if callable(hook):
            specs.append(hook(db))
    spec = merge_confirmations(*specs)
    if spec:
        raise ConfirmationRequiredError(spec)


def make_delete_endpoint(model, resource_name: str):
    def delete_endpoint(item_id: int, confirmations: Optional[str] = None, db: Session = Depends(get_db)):
        items = model.read(db, domain={"id": item_id})
        item = items[0] if items else None
        if not item:
            raise HTTPException(status_code=404, detail=_("Élément introuvable."))
        require_delete_confirmation(db, [item], confirmations)
        # Traduction des exceptions métier : core/error_handlers.py (voir create_endpoint).
        item.delete(db)
        return {"status": "success", "message": _("Élément {id} de {resource} supprimé avec succès.", id=item_id, resource=resource_name)}
    return delete_endpoint

class BulkDeletePayload(BaseModel):
    """Suppression d'une sélection (voir architecture.md § 15.AJ)."""
    ids: List[int]


def make_bulk_delete_endpoint(model, resource_name: str):
    def bulk_delete_endpoint(payload: BulkDeletePayload, confirmations: Optional[str] = None, db: Session = Depends(get_db)):
        """
        Supprime toute la sélection, ou rien : une seule transaction (get_db annule tout à la
        première erreur). Boucler côté interface sur DELETE /{id} laisserait, au 7e refus, les 6
        premières lignes déjà supprimées.

        browse() et non read() : les ids sont DÉSIGNÉS — un seul inaccessible ou disparu, et rien
        n'est supprimé (refus explicite plutôt qu'une suppression partielle silencieuse).

        Une ligne peut disparaître en cascade de la suppression d'une autre de la sélection (ex. :
        une salle et son groupe de salles) : vérifiée en base juste avant sa propre suppression,
        elle est alors simplement comptée comme supprimée.
        """
        from sqlalchemy import select

        records = model.browse(db, payload.ids)
        require_delete_confirmation(db, records, confirmations)
        for record in records:
            still_there = db.execute(select(model.id).where(model.id == record.id)).first()
            if still_there is None:
                continue
            record.delete(db)
        return {"status": "success", "deleted": len(records)}
    return bulk_delete_endpoint


class CallPayload(BaseModel):
    """
    Appel d'une méthode d'un modèle (`/call/{method}`). Arguments positionnels et nommés : des
    valeurs JSON (audit SEP-3 : plus un `Any` dans le contrat) ; la méthode les reçoit telles
    quelles, sa signature reste son propre contrat (`db` est fourni par la route).
    """
    args: Optional[List[JsonValue]] = []
    kwargs: Optional[Dict[str, JsonValue]] = {}

def serialize_execution_result_guard(result) -> None:
    """
    Garde-fou de sortie (voir core/system_mode.py) : un objet lu par `sudo` ne repart jamais tel
    quel vers l'utilisateur. Renvoyer une donnée lue sans filtre doit être une décision écrite —
    un dictionnaire construit exprès —, jamais un objet système qui aurait fuité par accident.
    """
    if hasattr(result, "__table__"):
        from backend.app.core.system_mode import is_system_object
        if is_system_object(result):
            raise RuntimeError(
                f"Un objet {type(result).__name__} lu en mode système (sudo) ne peut pas être renvoyé "
                "tel quel à l'utilisateur : renvoyer un dictionnaire construit explicitement."
            )


def serialize_execution_result(result):
    if result is None:
        return None
    serialize_execution_result_guard(result)
    if isinstance(result, list):
        if result and all(hasattr(item, "__table__") or isinstance(item, TransientModel) for item in result):
            # Liste d'enregistrements : noms des liens lus en lot (serialize_records), après le
            # garde-fou de chaque objet.
            for item in result:
                serialize_execution_result_guard(item)
            return serialize_records(result)
        return [serialize_execution_result(item) for item in result]
    if isinstance(result, dict):
        return {k: serialize_execution_result(v) for k, v in result.items()}
    # Si c'est un modèle classique SQLAlchemy ou TransientModel
    if hasattr(result, "__table__") or isinstance(result, TransientModel):
        return sqla_to_dict(result)
    return result

def _check_rpc_access(model, method_name: str, func, db: Session):
    """
    Garde-fou RPC (voir architecture.md, moteur de droits, base.py::requires_access) : une méthode
    appelée via /call/{method_name} n'appelle pas systématiquement create()/update()/delete() (déjà
    protégées) — un calcul, un export, le déclenchement du solveur y échapperaient sinon totalement.
    Refus par défaut pour toute méthode non décorée @requires_access. Mode système
    (db.skolastix_user_id absent) : toujours autorisé, comme le reste du moteur de droits.
    """
    # Nom "privé" (préfixe _) : jamais appelable à distance, quel que soit le mode. Ces méthodes
    # sont des rouages internes, écrits en supposant un appelant qui connaît leurs invariants — les
    # exposer reviendrait à traiter toute la surface interne des modèles comme une API publique.
    # Refusé AVANT le contrôle de mode système ci-dessous : ce n'est pas une question de droits.
    if method_name.startswith("_"):
        raise HTTPException(status_code=403, detail=_("Méthode '{method_name}' non autorisée en appel distant (méthode interne).", method_name=method_name))

    # Méthode apportée par un module désactivé dans cette base (lot 10) : refusée comme le reste de
    # son API. Une méthode qu'il ne fait que surcharger reste appelable (voir activation.py, limite).
    from backend.app.core.modules.activation import active_attribute, class_module, inactive_modules, refusal
    inactive = inactive_modules(db)
    if inactive and active_attribute(model, method_name, inactive) is None:
        owner = next((class_module(cls) for cls in model.__mro__ if method_name in cls.__dict__), None)
        if owner is not None and owner in inactive:
            raise refusal(owner)

    user_id = getattr(db, "skolastix_user_id", None)
    if user_id is None:
        return
    required_operation = getattr(func, "_requires_access", None)
    if required_operation is None:
        raise HTTPException(status_code=403, detail=_("Méthode '{method_name}' non autorisée en appel distant (non décorée @requires_access).", method_name=method_name))
    from backend.app.core.access_control import access_rows_for, current_user
    user = current_user(db)
    if not access_rows_for(db, model, user, required_operation):
        raise HTTPException(status_code=403, detail=_("Droit « {required_operation} » refusé sur {tablename}.", required_operation=required_operation, tablename=model.__tablename__))


def make_class_call_endpoint(model):
    def class_call_endpoint(
        method_name: str,
        payload: CallPayload,
        db: Session = Depends(get_db)
    ):
        if not hasattr(model, method_name):
            raise HTTPException(status_code=404, detail=_("Méthode '{method_name}' introuvable sur le modèle {name}.", method_name=method_name, name=model.__name__))

        func = getattr(model, method_name)
        if not callable(func):
            raise HTTPException(status_code=400, detail=_("L'attribut '{method_name}' n'est pas exécutable.", method_name=method_name))

        _check_rpc_access(model, method_name, func, db)

        args = payload.args or []
        # Valeurs JSON reçues, plus la session, fournie par la route.
        kwargs: Dict[str, Any] = dict(payload.kwargs or {})
        
        try:
            sig = inspect.signature(func)
            if "db" in sig.parameters:
                kwargs["db"] = db
        except (TypeError, ValueError):  # inspect.signature : objet sans signature lisible
            pass
            
        # Traduction des exceptions métier : core/error_handlers.py. Particulièrement important
        # ici : une méthode RPC est du code métier arbitraire, donc la source la plus probable de
        # vrais bugs — que l'ancien `except Exception` renvoyait en 400 « erreur d'exécution »,
        # indistinguable d'une erreur de saisie et invisible en supervision.
        result = func(*args, **kwargs)
        return serialize_execution_result(result)

    return class_call_endpoint

def make_instance_call_endpoint(model):
    def instance_call_endpoint(
        item_id: int,
        method_name: str,
        payload: CallPayload,
        db: Session = Depends(get_db)
    ):
        items = model.read(db, domain={"id": item_id})
        instance = items[0] if items else None

        if not instance:
            raise HTTPException(status_code=404, detail=_("Instance introuvable."))
            
        if not hasattr(instance, method_name):
            raise HTTPException(status_code=404, detail=_("Méthode '{method_name}' introuvable sur l'instance.", method_name=method_name))
            
        func = getattr(instance, method_name)
        if not callable(func):
            raise HTTPException(status_code=400, detail=_("L'attribut '{method_name}' n'est pas exécutable.", method_name=method_name))

        _check_rpc_access(model, method_name, func, db)

        args = payload.args or []
        # Valeurs JSON reçues, plus la session, fournie par la route.
        kwargs: Dict[str, Any] = dict(payload.kwargs or {})
        
        try:
            sig = inspect.signature(func)
            if "db" in sig.parameters:
                kwargs["db"] = db
        except (TypeError, ValueError):  # inspect.signature : objet sans signature lisible
            pass
            
        # Traduction des exceptions métier : core/error_handlers.py (voir class_call_endpoint).
        # Le rollback explicite est conservé et l'exception RE-LEVÉE telle quelle : `get_db` en
        # ferait un de toute façon, mais le rendre visible ici évite qu'une future modification de
        # cet endpoint ne laisse une transaction à moitié écrite derrière elle.
        try:
            result = func(*args, **kwargs)
            db.commit()
            return serialize_execution_result(result)
        except Exception:
            db.rollback()
            raise

    return instance_call_endpoint

def make_actions_endpoint(model):
    def actions_endpoint(db: Session = Depends(get_db)):
        from backend.app.core.i18n import translate_tree
        from backend.app.core.modules.activation import active_attribute, filter_actions, inactive_modules
        inactive = inactive_modules(db)
        if not inactive:
            return translate_tree(getattr(model, "__actions__", []))
        # Lot 10 : sans les actions déclarées par un module désactivé dans cette base, ni celles qui
        # ouvrent l'un de ses rapports ou assistants.
        return translate_tree(filter_actions(active_attribute(model, "__actions__", inactive, []), inactive))
    return actions_endpoint

class ExportPayload(BaseModel):
    """Export d'une liste (voir architecture.md § 29, core/data_exchange/export.py)."""
    fields: List[str]
    ids: Optional[List[int]] = None            # lignes désignées (sélection, ou liste filtrée affichée)
    domain: Optional[Dict[str, Any]] = None     # à défaut, recherche (filtrage silencieux)
    format: str = "xlsx"
    import_compatible: bool = False
    labels: Optional[Dict[str, str]] = None     # libellés des colonnes tels que l'écran les affiche


def _require_exchange_group(db: Session, group_name: str) -> None:
    from backend.app.core.access_control import user_has_group

    if not user_has_group(db, group_name):
        raise HTTPException(status_code=403, detail=_("Droit refusé : il faut appartenir au groupe « {group} ».", group=_(group_name)))


def make_exchange_fields_endpoint(model):
    def exchange_fields_endpoint(db: Session = Depends(get_db)):
        """Champs exportables et importables de la ressource (catalogue, core/data_exchange/fields.py)."""
        from backend.app.core.data_exchange.fields import model_fields
        model._check_class_access(db, "read")
        return [exchange_field.as_dict() for exchange_field in model_fields(model)]
    return exchange_fields_endpoint


def make_import_action_endpoint(model):
    def import_action_endpoint(db: Session = Depends(get_db)):
        """
        Étapes de l'assistant d'import pour cette ressource (core/data_exchange/wizard.py) : la liste
        des champs proposés dans la correspondance dépend du modèle. Groupe « Import de données »
        exigé ; les droits sur le modèle sont contrôlés à l'écriture.
        """
        from backend.app.core.data_exchange.wizard import import_action
        from backend.app.core.i18n import translate_tree
        from backend.app.core.modules.security import IMPORT_GROUP

        _require_exchange_group(db, IMPORT_GROUP)
        if getattr(model, "__importable__", True) is False:
            raise HTTPException(status_code=403, detail=_("Cette liste ne peut pas être importée."))
        return translate_tree(import_action(model))
    return import_action_endpoint


def make_export_endpoint(model, resource_name: str):
    def export_endpoint(payload: ExportPayload, db: Session = Depends(get_db)):
        """
        Fichier d'export de la ressource. Deux conditions : appartenir au groupe « Export de
        données » ET avoir le droit de lecture sur le modèle ; les lignes restent filtrées par les
        domaines de l'utilisateur.
        """
        from fastapi.responses import Response

        from backend.app.core.data_exchange import formats
        from backend.app.core.data_exchange.export import export_table
        from backend.app.core.modules.security import EXPORT_GROUP

        _require_exchange_group(db, EXPORT_GROUP)
        model._check_class_access(db, "read")
        if payload.format not in ("csv", "xlsx", "ods"):
            raise HTTPException(status_code=400, detail=_("Format d'export non pris en charge : {fmt}.", fmt=payload.format))
        if not payload.fields:
            raise HTTPException(status_code=400, detail=_("Aucune colonne à exporter."))
        try:
            table = export_table(db, model, paths=payload.fields, ids=payload.ids, domain=payload.domain,
                                 import_compatible=payload.import_compatible, labels=payload.labels)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        content = formats.write(payload.format, table.header, table.rows)
        spec = formats.FORMATS[payload.format]
        filename = f"{resource_name}_{datetime.now().strftime('%Y-%m-%d_%H%M')}.{spec['extension']}"
        return Response(content=content, media_type=spec["mime_type"],
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    return export_endpoint


class CopyPayload(BaseModel):
    """Duplication d'une sélection (voir architecture.md § 15.AM)."""
    ids: List[int]
    # Valeurs imposées à chaque copie (pendant du `default` de copy() chez Odoo).
    default: Optional[Dict[str, Any]] = None


def make_copy_endpoint(model):
    def copy_endpoint(payload: CopyPayload, db: Session = Depends(get_db)):
        """
        Duplique toute la sélection, ou rien : une seule transaction (get_db annule tout à la
        première erreur). browse() et non read() : les ids sont désignés, un seul illisible ou
        disparu et rien n'est copié (même raisonnement que bulk_delete). Droits, règles métier et
        refus d'un modèle non duplicable : CRUDMixin.copy(), traduits par core/error_handlers.py.
        """
        copies = [record.copy(db, payload.default) for record in model.browse(db, payload.ids)]
        db.flush()
        for new_item in copies:
            db.refresh(new_item)
        return {"status": "success", "items": serialize_records(copies, db)}
    return copy_endpoint


# Génération dynamique des routes explicites et typées au chargement pour toutes les ressources.
# Chaque route refuse l'accès si le module de la ressource est désactivé dans la base (lot 10,
# voir core/modules/activation.py).
from backend.app.core.api.read_group import make_read_group_endpoint  # noqa: E402
from backend.app.core.api.search import register_capabilities  # noqa: E402
from backend.app.core.modules.activation import resource_guard  # noqa: E402

for resource_name, model in MODEL_MAP.items():
    guard = [Depends(resource_guard(resource_name))]
    create_schema = make_pydantic_model(model, all_optional=False)
    update_schema = make_pydantic_model(model, all_optional=True)
    UPDATE_SCHEMAS[model] = update_schema
    read_schema = make_pydantic_model(model, include_id=True)
    # Ligne de liste : la fiche sans ses colonnes binaires (core/images.py), pour un modèle qui en a.
    row_schema = make_pydantic_model(model, include_id=True, binaries=False) if binary_columns(model) else read_schema
    base_name = getattr(model, "__tablename__", model.__name__)
    list_schema = create_model(
        f"{base_name}_ListResponse",
        total=(int, ...),
        items=(List[row_schema], ...)  # type: ignore[valid-type]  # schéma de ligne créé à l'exécution
    )
    
    # Capacités publiées (triable, filtrable, regroupable, agrégat), lues par la recherche au serveur
    # (core/api/search.py, architecture.md § 5.I) sur ce même schéma de ligne.
    register_capabilities(model, row_schema)

    # Champs qu'une projection (`?fields=`) peut demander : ceux du schéma de la réponse.
    row_fields = [name for name in row_schema.model_fields if name != "relation_names"]
    read_fields = [name for name in read_schema.model_fields if name != "relation_names"]

    # 1. Lister les ressources (GET /api/generic/{resource_name})
    router.add_api_route(
        path=f"/{resource_name}",
        endpoint=make_list_endpoint(model, row_fields),
        methods=["GET"],
        response_model=list_schema,
        summary=f"Lister les {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )
    # 1.5. Obtenir les actions génériques du modèle (GET /api/generic/{resource_name}/actions)
    router.add_api_route(
        path=f"/{resource_name}/actions",
        endpoint=make_actions_endpoint(model),
        methods=["GET"],
        response_model=List[Dict[str, Any]],
        summary=f"Obtenir les actions métier sur {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )
    
    # 1.55. Recherche par nom pour les listes de choix (GET /api/generic/{resource_name}/name_search),
    # avant la route `/{item_id}` — sinon « name_search » serait pris pour un identifiant. Modèles
    # réels seulement : une ressource virtuelle n'a pas de requête SQL à filtrer.
    if not issubclass(model, TransientModel):
        router.add_api_route(
            path=f"/{resource_name}/name_search",
            endpoint=make_name_search_endpoint(model),
            methods=["GET"],
            response_model=List[List[Union[int, str]]],
            summary=f"Rechercher des {resource_name} par leur nom ([id, nom])",
            tags=[resource_name],
            dependencies=guard,
        )
        # Groupes, effectifs et agrégats calculés par la base (architecture.md § 5.I) — avant
        # `/{item_id}`, pour la même raison.
        router.add_api_route(
            path=f"/{resource_name}/read_group",
            endpoint=make_read_group_endpoint(model, row_fields, row_schema),
            methods=["GET"],
            response_model=Dict[str, Any],
            summary=f"Regrouper des {resource_name} (effectifs et agrégats)",
            tags=[resource_name],
            dependencies=guard,
        )

    # 1.6. Import et export génériques (architecture.md § 29) — avant les routes `/{item_id}`,
    # sinon « exchange_fields » serait pris pour un identifiant. Modèles réels seulement.
    if not issubclass(model, TransientModel):
        router.add_api_route(
            path=f"/{resource_name}/exchange_fields",
            endpoint=make_exchange_fields_endpoint(model),
            methods=["GET"],
            response_model=List[Dict[str, Any]],
            summary=f"Champs exportables et importables de {resource_name}",
            tags=[resource_name],
            dependencies=guard,
        )
        router.add_api_route(
            path=f"/{resource_name}/import_action",
            endpoint=make_import_action_endpoint(model),
            methods=["GET"],
            response_model=Dict[str, Any],
            summary=f"Étapes de l'assistant d'import de {resource_name}",
            tags=[resource_name],
            dependencies=guard,
        )
        router.add_api_route(
            path=f"/{resource_name}/export",
            endpoint=make_export_endpoint(model, resource_name),
            methods=["POST"],
            summary=f"Exporter des {resource_name} (CSV, XLSX, ODS)",
            tags=[resource_name],
            dependencies=guard,
        )
        # Duplication (architecture.md § 15.AM) — un modèle non duplicable garde la route, qui
        # répond 405 (CRUDMixin.copy) : même contrat que la création d'une ressource transitoire.
        router.add_api_route(
            path=f"/{resource_name}/copy",
            endpoint=make_copy_endpoint(model),
            methods=["POST"],
            response_model=Dict[str, Any],
            summary=f"Dupliquer des {resource_name} (tout ou rien)",
            tags=[resource_name],
            dependencies=guard,
        )

    # 2. Obtenir une ressource spécifique (GET /api/generic/{resource_name}/{item_id})
    router.add_api_route(
        path=f"/{resource_name}/{{item_id}}",
        endpoint=make_get_endpoint(model, read_fields),
        methods=["GET"],
        response_model=read_schema,
        summary=f"Obtenir un(e) {resource_name} par ID",
        tags=[resource_name],
        dependencies=guard,
    )

    # 3. Créer une nouvelle ressource (POST /api/generic/{resource_name})
    router.add_api_route(
        path=f"/{resource_name}",
        endpoint=make_create_endpoint(model, create_schema),
        methods=["POST"],
        response_model=read_schema,
        summary=f"Créer un(e) {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )
    
    # 4. Mettre à jour une ressource (PATCH /api/generic/{resource_name}/{item_id})
    router.add_api_route(
        path=f"/{resource_name}/{{item_id}}",
        endpoint=make_update_endpoint(model, update_schema),
        methods=["PATCH"],
        response_model=read_schema,
        summary=f"Mettre à jour un(e) {resource_name} par ID",
        tags=[resource_name],
        dependencies=guard,
    )
    
    # 5. Supprimer une ressource (DELETE /api/generic/{resource_name}/{item_id})
    router.add_api_route(
        path=f"/{resource_name}/{{item_id}}",
        endpoint=make_delete_endpoint(model, resource_name),
        methods=["DELETE"],
        response_model=Dict[str, Any],
        summary=f"Supprimer un(e) {resource_name} par ID",
        tags=[resource_name],
        dependencies=guard,
    )

    # 5bis. Supprimer une sélection, tout ou rien (POST /api/generic/{resource_name}/bulk_delete)
    router.add_api_route(
        path=f"/{resource_name}/bulk_delete",
        endpoint=make_bulk_delete_endpoint(model, resource_name),
        methods=["POST"],
        response_model=Dict[str, Any],
        summary=f"Supprimer plusieurs {resource_name} (tout ou rien)",
        tags=[resource_name],
        dependencies=guard,
    )

    # 6. Onchange de formulaire (POST /api/generic/{resource_name}/onchange)
    router.add_api_route(
        path=f"/{resource_name}/onchange",
        endpoint=make_onchange_endpoint(model),
        methods=["POST"],
        response_model=Dict[str, Any],
        summary=f"Obtenir les modifications automatiques pour {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )

    # 6bis. Valeurs par défaut d'un nouvel enregistrement, dépendantes d'un contexte
    # (POST /api/generic/{resource_name}/defaults) — pendant de default_get() côté Odoo.
    router.add_api_route(
        path=f"/{resource_name}/defaults",
        endpoint=make_defaults_endpoint(model),
        methods=["POST"],
        response_model=Dict[str, Any],
        summary=f"Obtenir les valeurs par défaut pour un nouvel(le) {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )

    # 6. Appel de méthode de classe dynamique (POST /api/generic/{resource_name}/call/{method_name})
    router.add_api_route(
        path=f"/{resource_name}/call/{{method_name}}",
        endpoint=make_class_call_endpoint(model),
        methods=["POST"],
        response_model=Any,
        summary=f"Appeler une méthode de classe sur {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )

    # 7. Appel de méthode d'instance dynamique (POST /api/generic/{resource_name}/{item_id}/call/{method_name})
    router.add_api_route(
        path=f"/{resource_name}/{{item_id}}/call/{{method_name}}",
        endpoint=make_instance_call_endpoint(model),
        methods=["POST"],
        response_model=Any,
        summary=f"Appeler une méthode d'instance sur {resource_name}",
        tags=[resource_name],
        dependencies=guard,
    )

