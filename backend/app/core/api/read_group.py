"""
`read_group` générique — audit d'architecture du 2026-12-29, SEP-5 temps 2 (architecture.md § 5.I).

`GET /api/generic/{ressource}/read_group?domain=&groupby=&fields=&orderby=&lazy=&limit=&offset=`
renvoie les groupes des lignes LISIBLES qui vérifient le domaine, avec leur effectif et leurs
agrégats, calculés par la base (une requête groupée), comme le `read_group` d'Odoo : les tableaux
de bord, le tableau croisé et les groupes d'une liste n'ont plus à télécharger toute la ressource.

- `groupby` : champs publiés regroupables (`groupable`), séparés par des virgules. Un lien
  (many2one, ou champ lié qui désigne un enregistrement) donne `[id, nom]` ; une liste multiple
  (many2many) met chaque ligne dans le groupe de chacune de ses valeurs ; une date se regroupe par
  `jour`, `semaine`, `mois` (par défaut) ou `année` : `create_date:week` ; un booléen vide compte
  comme faux ; une valeur vide fait son propre groupe (`null`).
- `fields` : agrégats, `champ` (son agrégat déclaré, `aggregator` du schéma) ou `champ:agrégat`
  (`sum`, `avg`, `min`, `max`, `count`), seulement sur un champ déclaré agrégeable. `__count`
  (effectif du groupe) est toujours fourni.
- `orderby` : `clé [asc|desc]`, séparées par des virgules ; une clé est un regroupement demandé,
  `__count` ou un agrégat demandé. Par défaut : les regroupements, dans l'ordre, un lien trié sur
  le nom de l'enregistrement lié.
- `lazy` (vrai par défaut) : comme Odoo, seul le premier regroupement est fait ; les suivants se
  demandent en dépliant un groupe, avec son `__domain`. Faux : tous en une fois.
- Chaque groupe porte `__domain`, le domaine de ses lignes (le domaine demandé et la condition du
  groupe) : la liste le reprend pour charger les lignes d'un groupe déplié.
- `limit` (1 000 au plus, et par défaut) et `offset` : une page de groupes ; `length` compte tous
  les groupes.
- Droits : ceux d'une lecture ordinaire (filtre de lecture de l'utilisateur) ; le nom d'un
  enregistrement lié se lit comme dans une ligne (§ 18.D).
- `expand` (faux par défaut), comme le `web_read_group(expand=…)` d'Odoo : chaque groupe de la page
  porte aussi ses premières lignes (`__records`), les `expand_limit` premières dans l'ordre
  `expand_orderby` (celui de la liste), lues pour TOUS les groupes de la page en une seule requête
  SQL (`ROW_NUMBER() OVER (PARTITION BY <clé du groupe> ORDER BY …)`, puis `<= expand_limit`). Les
  lignes sont celles de la route de liste : mêmes droits, même projection (`expand_fields`, le
  `?fields=` de la liste), mêmes `relation_names`. Un seul regroupement à la fois (`lazy`, ou un
  seul champ) : les sous-groupes se lisent au dépliage. Garde-fou : au-delà de `expand_max_groups`
  groupes dans la page, aucune ligne n'est lue (pas de dépliage d'office).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Callable, Collection, Dict, List, Optional, Sequence, Tuple

from fastapi import Depends, HTTPException, Query
from sqlalchemy import Boolean, Date, String, cast, distinct, false, func, literal_column, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.util import ClauseAdapter

from backend.app.core.database import get_db
from backend.app.core.i18n import _
from backend.app.core.models.base import _collated, field_sql_expression, link_target, name_order_expressions

GRANULARITIES = ("day", "week", "month", "year")
DEFAULT_GRANULARITY = "month"
AGGREGATES: Dict[str, Callable[..., Any]] = {
    "sum": func.sum, "avg": func.avg, "min": func.min, "max": func.max, "count": func.count,
}
COUNT_KEY = "__count"
DOMAIN_KEY = "__domain"
# Nombre de groupes au plus par réponse, comme la taille de page de la liste (audit BACK-4) ;
# `length` dit combien il y en a en tout.
MAX_GROUPS = 1000
RECORDS_KEY = "__records"
# `expand` : lignes lues par groupe à défaut d'`expand_limit` (la limite d'un groupe d'Odoo ; la
# liste envoie sa taille de page), et nombre de groupes de la page au-delà duquel aucune ligne n'est
# lue (le front n'en déplie alors aucun d'office ; `listConfig.autoExpandMaxGroups`).
DEFAULT_EXPAND_LIMIT = 80
DEFAULT_EXPAND_MAX_GROUPS = 50


@dataclass
class _GroupBy:
    """Un regroupement demandé : `spec` (clé de la réponse, ex. `create_date:week`), le champ, sa
    nature et son expression SQL de regroupement."""
    spec: str
    field: str
    kind: str  # "link", "many2many", "date", "boolean" ou "value"
    expression: Any
    target: Optional[type] = None
    granularity: Optional[str] = None
    joins: Tuple[Tuple[Any, Any], ...] = ()  # jointures externes (table, condition) d'un many2many


@dataclass
class _Aggregate:
    spec: str
    field: str
    function: str
    expression: Any


def _split(value: Optional[str]) -> List[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _date_bucket(db: Session, expression, granularity: str):
    """Début de la période (jour, semaine du lundi, mois, année) qui contient la date : la clé du
    groupe. PostgreSQL : `date_trunc` ; SQLite : les modificateurs de `date()`."""
    if db.get_bind().dialect.name == "postgresql":
        return cast(func.date_trunc(granularity, expression), Date)
    modifiers = {
        "day": (),
        # « weekday 0 » avance au dimanche (ou y reste), « -6 days » ramène au lundi de la semaine.
        "week": ("weekday 0", "-6 days"),
        "month": ("start of month",),
        "year": ("start of year",),
    }[granularity]
    return func.date(expression, *modifiers, type_=String)


def _next_bucket(start: date, granularity: str) -> date:
    if granularity == "day":
        return start + timedelta(days=1)
    if granularity == "week":
        return start + timedelta(days=7)
    if granularity == "month":
        return date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return date(start.year + 1, 1, 1)


def _parse_groupby(db: Session, model: Any, groupby: Sequence[str]) -> List[_GroupBy]:
    from backend.app.core.access_control import _relationship
    from backend.app.core.api.search import capability

    specs: List[_GroupBy] = []
    for spec in groupby:
        field, _sep, granularity = spec.partition(":")
        if not capability(model, field, "groupable") or field == "id":
            raise ValueError(_("Regroupement impossible sur « {field} ».", field=field))
        rel = _relationship(model, field)
        if rel is not None:
            if not rel.uselist or rel.secondary is None:
                raise ValueError(_("Regroupement impossible sur « {field} ».", field=field))
            # Table d'association, puis la cible (alias de sa table, par la jointure secondaire de la
            # relation) : la clé du groupe est l'identifiant de la cible, quelle que soit la forme de
            # l'association (une table de liens, ou une table intermédiaire comme les liens MEF–classe).
            target = rel.mapper.local_table.alias()
            secondary_join = ClauseAdapter(target).traverse(rel.secondaryjoin)
            specs.append(_GroupBy(spec, field, "many2many", target.c.id, rel.mapper.class_,
                                  joins=((rel.secondary, rel.primaryjoin), (target, secondary_join))))
            if granularity:
                raise ValueError(_("« {spec} » : seule une date se regroupe par période.", spec=spec))
            continue
        expression = field_sql_expression(model, field)
        if expression is None:
            raise ValueError(_("Regroupement impossible sur « {field} ».", field=field))
        try:
            python_type = expression.type.python_type
        except (NotImplementedError, AttributeError):
            python_type = None
        is_date = python_type in (date, datetime)
        if granularity and not is_date:
            raise ValueError(_("« {spec} » : seule une date se regroupe par période.", spec=spec))
        if is_date:
            granularity = granularity or DEFAULT_GRANULARITY
            if granularity not in GRANULARITIES:
                raise ValueError(_("Période de regroupement inconnue : « {granularity} » (day, week, month, year).", granularity=granularity))
            specs.append(_GroupBy(spec, field, "date", _date_bucket(db, expression, granularity), granularity=granularity))
        elif isinstance(getattr(expression, "type", None), Boolean):
            # Un booléen vide compte comme faux : le groupe « faux » est celui de `= false`.
            specs.append(_GroupBy(spec, field, "boolean", func.coalesce(expression, false())))
        else:
            target = link_target(model, field)
            specs.append(_GroupBy(spec, field, "link" if target is not None else "value", expression, target))
    if len({group.spec for group in specs}) != len(specs):
        raise ValueError(_("Un même regroupement est demandé deux fois."))
    return specs


def _parse_aggregates(model: Any, fields: Sequence[str]) -> List[_Aggregate]:
    from backend.app.core.api.search import field_capabilities

    aggregates: List[_Aggregate] = []
    published = field_capabilities(model)
    for spec in fields:
        if spec == COUNT_KEY:
            continue
        field, _sep, function = spec.partition(":")
        declared = (published.get(field) or {}).get("aggregator")
        expression = field_sql_expression(model, field)
        if not declared or expression is None:
            raise ValueError(_("« {field} » n'est pas un champ agrégeable.", field=field))
        function = function or declared
        if function not in AGGREGATES:
            raise ValueError(_("Agrégat inconnu : « {function} » (sum, avg, min, max, count).", function=function))
        aggregates.append(_Aggregate(spec, field, function, expression))
    if len({aggregate.spec for aggregate in aggregates}) != len(aggregates):
        raise ValueError(_("Un même agrégat est demandé deux fois."))
    return aggregates


def _plain(value: Any) -> Any:
    """Valeur d'une base rendue en JSON simple (énumération, décimal, date)."""
    import enum

    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _group_condition(group: _GroupBy, raw: Any) -> list:
    """Condition de domaine des lignes du groupe (`__domain`)."""
    if raw is None:
        return [[group.field, "=", False]]
    if group.kind == "date":
        start = raw if isinstance(raw, date) else date.fromisoformat(str(raw)[:10])
        end = _next_bucket(start, group.granularity or DEFAULT_GRANULARITY)
        return ["&", [group.field, ">=", start.isoformat()], [group.field, "<", end.isoformat()]]
    return [[group.field, "=", _plain(raw)]]


def ranked_rows_query(db: Session, model: Any, group: _GroupBy, where: Any, *, order: Optional[str],
                      per_group: int, keys: Optional[Sequence[Any]] = None, options: Sequence[Any] = ()):
    """
    Requête des `per_group` premières lignes de chaque groupe de `group` (`expand`), dans l'ordre
    `order` de la liste (`order_clauses` : l'ordre demandé, sinon celui du modèle, l'id départage),
    en UNE requête : les lignes lisibles qui vérifient `where` sont numérotées dans leur groupe
    (`ROW_NUMBER() OVER (PARTITION BY clé ORDER BY …)`, SQLite ≥ 3.25 et PostgreSQL), puis seules
    celles de rang `<= per_group` sont lues, avec leur clé de groupe. Un many2many passe par ses
    jointures : une ligne de deux groupes est numérotée dans chacun. `keys` : les clés des groupes
    voulus (ceux de la page ; `None` y désigne le groupe vide), toutes si absent.
    Lignes rendues : `(enregistrement, clé du groupe)`, rang croissant.
    """
    key = group.expression
    rank = func.row_number().over(partition_by=key, order_by=model.order_clauses(order)).label("rank")
    ranked = select(model.id.label("record_id"), key.label("group_key"), rank).select_from(model)
    for table, onclause in group.joins:
        ranked = ranked.outerjoin(table, onclause)
    if where is not None:
        ranked = ranked.where(where)
    if keys is not None:
        known = [value for value in keys if value is not None]
        conditions = ([key.in_(known)] if known else []) + ([key.is_(None)] if len(known) < len(keys) else [])
        ranked = ranked.where(or_(*conditions) if conditions else false())
    ranked = model._apply_access_read_filter(db, ranked).subquery()
    query = (select(model, ranked.c.group_key).join(ranked, ranked.c.record_id == model.id)
             .where(ranked.c.rank <= per_group).order_by(ranked.c.rank, ranked.c.record_id))
    return query.options(*options) if options else query


def _expanded_records(db: Session, model: Any, group: _GroupBy, where: Any, keys: Sequence[Any], *,
                      order: Optional[str], per_group: int, fields: Optional[Collection[str]],
                      row_schema: Any = None) -> Dict[Any, List[Dict[str, Any]]]:
    """Premières lignes de chaque groupe de la page, sérialisées comme une page de la route de liste
    (`serialize_records` : projection, `relation_names`, champs calculés par lot), par clé de groupe."""
    from backend.app.core.api.generic import serialization_loader_options, serialize_records
    from backend.app.core.system_mode import prefetch_for_serialization

    wanted = None if fields is None else set(fields) | {"id"}
    query = ranked_rows_query(db, model, group, where, order=order, per_group=per_group, keys=keys,
                              options=serialization_loader_options(model, wanted))
    pairs = db.execute(query).all()
    records = list({record.id: record for record, _key in pairs}.values())
    prefetch_for_serialization(db, records)
    rows = serialize_records(records, db, fields=wanted)
    if wanted is None and row_schema is not None:
        # Sans projection, la route de liste fait passer ses lignes par le schéma de la ligne : idem.
        rows = [row_schema.model_validate(row).model_dump(mode="json", by_alias=True) for row in rows]
    by_id = {record.id: row for record, row in zip(records, rows)}
    result: Dict[Any, List[Dict[str, Any]]] = {}
    for record, key in pairs:
        result.setdefault(key, []).append(by_id[record.id])
    return result


def read_group(db: Session, model: Any, *, domain: Any = None, groupby: Sequence[str], fields: Sequence[str] = (),
               orderby: Optional[str] = None, lazy: bool = True, limit: Optional[int] = None,
               offset: int = 0, expand: bool = False, expand_limit: int = DEFAULT_EXPAND_LIMIT,
               expand_orderby: Optional[str] = None, expand_fields: Optional[Collection[str]] = None,
               expand_max_groups: int = DEFAULT_EXPAND_MAX_GROUPS, row_schema: Any = None) -> Dict[str, Any]:
    """
    Groupes des lignes lisibles de `model` qui vérifient `domain` (voir le docstring du module) :
    `{"length": nombre de groupes, "groups": [...]}`. ValueError (400) sur une demande invalide.

    `expand` : chaque groupe porte ses `expand_limit` premières lignes (`__records`), dans l'ordre
    `expand_orderby`, projetées sur `expand_fields` (déjà validés, None : tous les champs) — sauf
    si la page a plus de `expand_max_groups` groupes. `row_schema` : schéma de la ligne de liste,
    appliqué aux lignes sans projection comme le fait la route de liste.
    """
    from backend.app.core.api.relation_names import _read_names
    from backend.app.core.api.search import search_clause

    if not groupby:
        raise ValueError(_("Le paramètre « groupby » est obligatoire."))
    groups = _parse_groupby(db, model, groupby[:1] if lazy else groupby)
    if expand:
        from backend.app.core.api.search import check_order

        if len(groups) != 1:
            raise ValueError(_("« expand » ne déplie qu'un seul regroupement à la fois (les sous-groupes se lisent au dépliage)."))
        check_order(model, expand_orderby)  # 400 sur une clé non triable, avant toute requête
    aggregates = _parse_aggregates(model, fields)
    decoded_domain = json.loads(domain) if isinstance(domain, str) and domain.strip() else (domain or [])
    where = search_clause(db, model, decoded_domain)

    keys = [group.expression.label(f"g{index}") for index, group in enumerate(groups)]
    has_many2many = any(group.kind == "many2many" for group in groups)
    count = (func.count(distinct(model.id)) if has_many2many else func.count(model.id)).label("n")
    values = [AGGREGATES[a.function](a.expression).label(f"a{index}") for index, a in enumerate(aggregates)]
    query = select(*keys, count, *values).select_from(model)
    for group in groups:
        for table, onclause in group.joins:
            query = query.outerjoin(table, onclause)
    if where is not None:
        query = query.where(where)
    # Regroupement par position des clés (1, 2…) : une sous-requête (champ lié) répétée dans GROUP BY
    # serait, pour PostgreSQL, une autre expression que celle de la liste des colonnes.
    query = model._apply_access_read_filter(db, query).group_by(*[literal_column(str(index + 1)) for index in range(len(groups))])
    grouped = query.subquery()

    # Ordre, sur la requête groupée prise comme sous-requête : un lien se trie sur le nom de
    # l'enregistrement lié (sous-requête corrélée à la clé du groupe), comme la liste.
    orderable: Dict[str, Tuple[List[Any], Optional[_GroupBy]]] = {COUNT_KEY: ([grouped.c.n], None)}
    for index, group in enumerate(groups):
        column = grouped.c[f"g{index}"]
        if group.target is not None:
            orderable[group.spec] = (name_order_expressions(group.target, column), group)
        else:
            orderable[group.spec] = ([_collated(column)], group)
    for index, aggregate in enumerate(aggregates):
        orderable[aggregate.spec] = ([grouped.c[f"a{index}"]], None)
    order_by = []
    requested = _split(orderby) or [group.spec for group in groups]
    for part in requested:
        words = part.split()
        key, direction = words[0], (words[1].lower() if len(words) > 1 else "asc")
        if len(words) > 2 or direction not in ("asc", "desc") or key not in orderable:
            raise ValueError(_("Ordre des groupes invalide : « {order} ».", order=part))
        for expression in orderable[key][0]:
            order_by.append((expression.desc() if direction == "desc" else expression.asc()).nulls_last())
    # Départage stable : les clés des groupes, toujours.
    order_by += [grouped.c[f"g{index}"].asc().nulls_last() for index in range(len(groups))]

    length = db.scalar(select(func.count()).select_from(grouped))
    page = select(grouped).order_by(*order_by).offset(offset)
    if limit is not None:
        page = page.limit(limit)
    rows = db.execute(page).all()

    # Noms des enregistrements liés : une requête par modèle cible (§ 18.D).
    wanted: Dict[type, set] = {}
    for index, group in enumerate(groups):
        if group.target is not None:
            wanted.setdefault(group.target, set()).update(
                row[index] for row in rows if isinstance(row[index], int) and not isinstance(row[index], bool))
    names = _read_names(db, wanted) if wanted else {}

    records: Optional[Dict[Any, List[Dict[str, Any]]]] = None
    if expand and rows and len(rows) <= expand_max_groups:
        records = _expanded_records(db, model, groups[0], where, [row[0] for row in rows], order=expand_orderby,
                                    per_group=expand_limit, fields=expand_fields, row_schema=row_schema)

    result = []
    for row in rows:
        item: Dict[str, Any] = {}
        condition: list = []
        for index, group in enumerate(groups):
            raw = row[index]
            if group.target is not None and raw is not None:
                item[group.spec] = [raw, names.get(group.target, {}).get(raw, str(raw))]
            elif group.kind == "date" and raw is not None:
                item[group.spec] = (raw if isinstance(raw, date) else date.fromisoformat(str(raw)[:10])).isoformat()
            else:
                item[group.spec] = _plain(raw)
            condition += _group_condition(group, raw)
        item[COUNT_KEY] = row[len(groups)]
        for index, aggregate in enumerate(aggregates):
            item[aggregate.spec] = _plain(row[len(groups) + 1 + index])
        item[DOMAIN_KEY] = list(decoded_domain) + condition
        if records is not None:
            item[RECORDS_KEY] = records.get(row[0], [])
        result.append(item)
    return {"length": length, "groups": result}


def make_read_group_endpoint(model, allowed_fields: Collection[str] = (), row_schema: Any = None):
    """Route `GET /api/generic/{ressource}/read_group` (voir le docstring du module). `allowed_fields` :
    les champs que `expand_fields` peut demander, ceux de la ligne de liste (`row_schema`)."""
    from backend.app.core.api.generic import MAX_LIST_LIMIT, requested_fields

    def read_group_endpoint(
        domain: Optional[str] = Query(None, description="Domaine JSON à la façon d'Odoo : les lignes à regrouper."),
        groupby: str = Query(..., description="Champs regroupables, séparés par des virgules ; une date peut préciser sa période (`create_date:week` : day, week, month, year)."),
        fields: Optional[str] = Query(None, description="Agrégats : `champ` (agrégat déclaré) ou `champ:sum|avg|min|max|count`, séparés par des virgules."),
        orderby: Optional[str] = Query(None, description="Ordre des groupes : regroupement, `__count` ou agrégat, suivi de `asc` ou `desc`."),
        lazy: bool = Query(True, description="Vrai : seul le premier regroupement est fait (les suivants se demandent en dépliant un groupe)."),
        limit: int = Query(MAX_GROUPS, ge=1, le=MAX_GROUPS),
        offset: int = Query(0, ge=0),
        expand: bool = Query(False, description="Vrai : chaque groupe porte ses premières lignes (`__records`), lues en une requête pour toute la page, comme `web_read_group(expand=…)` d'Odoo. Un seul regroupement."),
        expand_limit: int = Query(DEFAULT_EXPAND_LIMIT, ge=1, le=MAX_LIST_LIMIT, description="Lignes lues par groupe (la taille de page de la liste)."),
        expand_orderby: Optional[str] = Query(None, description="Ordre des lignes de chaque groupe, comme `order` de la liste (par défaut : l'ordre du modèle)."),
        expand_fields: Optional[str] = Query(None, description="Projection des lignes, comme `fields` de la liste (par défaut : tous les champs)."),
        expand_max_groups: int = Query(DEFAULT_EXPAND_MAX_GROUPS, ge=0, le=MAX_GROUPS, description="Au-delà de ce nombre de groupes dans la page, aucune ligne n'est lue (pas de dépliage d'office)."),
        db: Session = Depends(get_db),
    ):
        if domain:
            try:
                json.loads(domain)
            except ValueError:
                raise HTTPException(status_code=400, detail=_("Le paramètre « domain » doit être un domaine JSON (une liste)."))
        wanted = requested_fields(model, expand_fields, None, allowed_fields) if expand else None
        return read_group(db, model, domain=domain, groupby=_split(groupby), fields=_split(fields),
                          orderby=orderby, lazy=lazy, limit=limit, offset=offset, expand=expand,
                          expand_limit=expand_limit, expand_orderby=expand_orderby, expand_fields=wanted,
                          expand_max_groups=expand_max_groups, row_schema=row_schema)
    return read_group_endpoint
