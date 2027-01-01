"""
Bornes déclarées des champs numériques, vérifiées par le serveur à chaque écriture (suite de
l'entrée 41 du suivi de l'audit ; architecture.md § 5.L).

Un champ déclare ses bornes une seule fois, dans son `info`, à côté de son libellé :

```python
capacity = mapped_column(Integer, nullable=True, info={"label": N_("Capacité (élèves)"), "min": 1})
```

Le schéma de l'API les publie (le champ nombre du navigateur les applique) ; `CRUDMixin.create()` et
`update()` les vérifient (`check_field_bounds`), avant toute écriture. Un seul point de contrôle, le
plus bas : la route générique (POST, PATCH, `place_displacing`), l'import générique, les méthodes et
les assistants qui appellent l'ORM, les lignes d'une liste intégrée (one2many possédé, écrites par
le `create()`/`update()` de l'enfant) passent tous par lui. Aucune liste de champs à tenir à part.

Règles :

- **valeur vide** (`None`) : pas de contrôle — le caractère obligatoire est une autre règle ;
- **seuls les champs écrits** sont contrôlés, et à la mise à jour, seulement si la valeur change :
  une valeur ancienne hors bornes reste lisible et n'empêche pas de modifier un autre champ de la
  ligne (ni de renvoyer la ligne entière telle quelle) ;
- **champ lié** (`related_field`) : ses propres bornes (celles qu'affiche la fiche du modèle qui le
  porte) et celles de la colonne cible, qu'il écrit ;
- **champ calculé avec un setter** (`@exposed` sur une propriété écrivable) : les bornes de son `info` ;
- une borne peut être un nombre, un texte numérique (`"0.0"`) ou une fonction sans argument ;
- une valeur qui n'est pas un nombre n'est pas contrôlée ici (le type est vérifié ailleurs).

Le refus est une `FieldValidationError` (`VALIDATION_ERROR`, `details.fields`), avec les phrases
du refus de Pydantic (« Le champ « Capacité (élèves) » doit valoir au moins 1. ») ; une durée
(`type: "duration"`, en minutes) affiche sa borne en heures (« au plus 10h »). Les bornes ne
figurent **pas** dans le schéma de lecture : une donnée existante hors bornes ne fait jamais échouer
une lecture.

Hors de ce mécanisme : les paramètres système (`declare_setting(min=, max=)`, contrôlés par
`SystemSetting._validate_value_for_key`) et les modèles transitoires (assistants, fiches calculées
comme `TrmdDotation`), qui ont leur propre `update()` et écrivent, le cas échéant, par le `update()`
d'un modèle de la base.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from backend.app.core.errors import FieldValidationError
from backend.app.core.i18n import _, format_duration, format_number, gettext

_UNSET = object()


def _declared_info(cls: type, key: str) -> list[dict]:
    """`info` qui déclarent les bornes du champ `key` : celui de la colonne, ou celui du champ lié (plus
    celui de sa colonne cible) ou du champ calculé écrivable. Vide pour tout autre nom."""
    table = getattr(cls, "__table__", None)
    column = table.columns.get(key) if table is not None else None
    if column is not None:
        return [column.info or {}]
    descriptor = next((klass.__dict__[key] for klass in cls.__mro__ if key in klass.__dict__), None)
    if descriptor is None:
        return []
    if getattr(descriptor, "_is_related", False):
        target = descriptor.target_column(cls)
        return [getattr(descriptor, "info", None) or {}] + ([target.info or {}] if target is not None else [])
    if isinstance(descriptor, property) and descriptor.fset is not None:
        return [getattr(descriptor, "info", None) or {}]
    return []


def _bound(info: dict, name: str) -> Optional[float]:
    raw = info.get(name)
    if callable(raw):
        raw = raw()
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _shown(limit: float, info: dict) -> str:
    """La borne telle que l'utilisateur la lit : une durée en heures, un entier sans décimale."""
    if info.get("type") == "duration":
        return format_duration(int(limit))
    return format_number(int(limit) if limit.is_integer() else limit)


def _label(cls: type, key: str, infos: list[dict]) -> str:
    label = next((info["label"] for info in infos if info.get("label")), None)
    return gettext(str(label)) if label else key


def bound_errors(cls: type, vals: dict, record: Any = None) -> list[dict[str, Any]]:
    """
    Champs de `vals` hors de leurs bornes : `[{field, label, message}]`, dans l'ordre de `vals`.
    `record` : l'enregistrement mis à jour (une valeur inchangée n'est pas contrôlée), `None` à la
    création.
    """
    errors: list[dict[str, Any]] = []
    for key, value in vals.items():
        number = _number(value)
        if number is None:
            continue
        infos = [info for info in _declared_info(cls, key) if "min" in info or "max" in info]
        if not infos:
            continue
        if record is not None and getattr(record, key, _UNSET) == value:
            continue
        for info in infos:
            low, high = _bound(info, "min"), _bound(info, "max")
            message = None
            if low is not None and number < low:
                message = _("Le champ « {label} » doit valoir au moins {limit}.",
                            label=_label(cls, key, infos), limit=_shown(low, info))
            elif high is not None and number > high:
                message = _("Le champ « {label} » doit valoir au plus {limit}.",
                            label=_label(cls, key, infos), limit=_shown(high, info))
            if message:
                errors.append({"field": key, "label": _label(cls, key, infos), "message": message})
                break
    return errors


def check_field_bounds(cls: type, vals: dict, record: Any = None) -> None:
    """Lève `FieldValidationError` si une valeur écrite sort des bornes déclarées (voir le module)."""
    errors = bound_errors(cls, vals, record)
    if errors:
        raise FieldValidationError(errors)
