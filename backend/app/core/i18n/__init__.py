"""
Traduction des textes (voir specs/archive/plan_modularite.md § 5.8, lot 9 ; architecture.md § 28.L).

Le texte **français sert de clé**. Un fichier `.po` par langue : `core/i18n/<langue>.po` pour le
socle, `i18n/<langue>.po` dans chaque module. Rien ne change tant qu'une langue n'est pas ajoutée :
en français, tout est rendu tel quel.

**La langue dépend de l'utilisateur** : celle de son compte (`User.language`), à défaut celle de
l'instance (`language` dans instance.yaml, français par défaut) ; avant la connexion, celle du
navigateur. Elle est fixée pour chaque requête (`LanguageMiddleware`, puis `current_db_user`), et
le code métier n'a pas à la transmettre : `_()` la lit.

```python
raise ValueError(_("Droit {operation} refusé sur {model}.", operation=operation, model=name))
```

Un message à trous passe ses valeurs en arguments nommés, jamais en f-string : un message déjà
complété ne pourrait plus être traduit.

**Les textes assemblés une fois (menus, schéma, actions) restent en français** ; ils sont traduits à
la sortie, pour chaque requête (`translate_tree`), avec au plus une copie traduite par langue.
"""
from __future__ import annotations

import contextvars
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

DEFAULT_LANGUAGE = "fr"
# Langues proposées à l'utilisateur, avec leur nom dans leur propre langue.
LANGUAGES = {"fr": "Français", "en": "English"}

CORE_I18N_DIR = Path(__file__).parent

# Clés des structures JSON (menus, écrans, schéma, actions) dont la valeur est un texte affiché.
DISPLAY_KEYS = frozenset({
    # `label` : libellé d'un champ, d'une colonne, d'un groupe ou d'un onglet — seul nom depuis la
    # suppression des synonymes `string` et `overrideLabel` (audit GEN-4, core/modules/ui_schema.py).
    "title", "label", "help", "placeholder", "placeholderText",
    "description", "confirm", "confirmMessage", "subtitle", "emptyText", "buttonLabel", "tooltip",
    # Résumé d'un groupe repliable et unité d'un champ nombre (GenericForm). Pas `unit` : les tuiles
    # du tableau de bord l'emploient comme code (« minutes »), pas comme texte.
    "summary", "unitLabel",
    # Rubrique d'un champ dans une fiche générée (SingleRecordForm, page de réglages).
    "formGroup",
    # Texte du bouton d'ajout d'une liste intégrée (`create_text` d'Odoo, widgetParams.createText).
    "createText",
    # Bouton de validation d'une étape d'assistant (`steps[].submitLabel`, GenericWizard.vue) : sans
    # cette clé, `N_("Suivant")` était relevé mais jamais traduit à la sortie (audit SEP-6).
    "submitLabel",
    # Compteur de sélection d'un tableau croisé (`pivotConfig.selectionLabel`, GenericPivot.vue).
    "selectionLabel",
})


# --------------------------------------------------------------------------------------------
# Langue courante
# --------------------------------------------------------------------------------------------

class _LanguageHolder:
    """Langue d'une requête. Un objet mutable : une dépendance FastAPI exécutée dans un fil de
    travail (copie du contexte) peut la changer, et la route la voit."""
    __slots__ = ("language",)

    def __init__(self, language: Optional[str]):
        self.language = language


_REQUEST_LANGUAGE: contextvars.ContextVar[Optional[_LanguageHolder]] = contextvars.ContextVar(
    "klepsydrix_language", default=None
)


def normalize(language: Optional[str]) -> Optional[str]:
    """« en-US » → « en » ; None pour une langue non proposée."""
    if not language:
        return None
    code = str(language).strip().replace("_", "-").split("-")[0].lower()
    return code if code in LANGUAGES else None


def instance_language() -> str:
    try:
        from backend.app.core.config import settings
        return normalize(getattr(settings, "language", None)) or DEFAULT_LANGUAGE
    except Exception:  # noqa: BLE001 — configuration absente (outils, tests isolés)
        return DEFAULT_LANGUAGE


def from_accept_language(header: Optional[str]) -> Optional[str]:
    """Première langue proposée de l'en-tête Accept-Language, dans l'ordre de préférence."""
    if not header:
        return None
    candidates = []
    for position, part in enumerate(header.split(",")):
        pieces = part.strip().split(";")
        quality = 1.0
        for piece in pieces[1:]:
            if piece.strip().startswith("q="):
                try:
                    quality = float(piece.strip()[2:])
                except ValueError:
                    quality = 0.0
        candidates.append((-quality, position, pieces[0]))
    for _, _, tag in sorted(candidates):
        code = normalize(tag)
        if code:
            return code
    return None


def get_language() -> str:
    holder = _REQUEST_LANGUAGE.get()
    return (holder.language if holder and holder.language else None) or instance_language()


def set_request_language(language: Optional[str]) -> None:
    """Fixe la langue de la requête en cours (sans effet hors requête)."""
    holder = _REQUEST_LANGUAGE.get()
    if holder is not None:
        holder.language = normalize(language) or instance_language()


def begin_request(language: Optional[str]):
    return _REQUEST_LANGUAGE.set(_LanguageHolder(normalize(language)))


def end_request(token) -> None:
    _REQUEST_LANGUAGE.reset(token)


@contextmanager
def use_language(language: Optional[str]) -> Iterator[None]:
    """Exécute un bloc dans une langue donnée (scripts, tests, rapports)."""
    token = begin_request(language or instance_language())
    try:
        yield
    finally:
        end_request(token)


# --------------------------------------------------------------------------------------------
# Catalogues
# --------------------------------------------------------------------------------------------

_CATALOGS: dict[str, dict[str, str]] = {}
# Pluriels : {(contexte, singulier): [formes]} ; textes à contexte : {(contexte, texte): traduction}.
_PLURALS: dict[str, dict[tuple[Optional[str], str], list[str]]] = {}
_CONTEXTS: dict[str, dict[tuple[str, str], str]] = {}
# Règle du pluriel de chaque langue (en-tête « Plural-Forms » du `.po`) : nombre → indice de forme.
_PLURAL_RULES: dict[str, Callable[[int], int]] = {}
_LOCK = threading.Lock()
_LOADING = threading.local()


def catalog_files(language: str) -> list[Path]:
    """Le `.po` du socle, puis celui de chaque module chargé, dans l'ordre de chargement."""
    files = [CORE_I18N_DIR / f"{language}.po"]
    try:
        from backend.app.core.modules import loaded_modules
        files += [manifest.path / "i18n" / f"{language}.po" for manifest in loaded_modules()]
    except Exception:  # noqa: BLE001 — modules non chargeables (outils, tests isolés) : catalogue du socle seul
        pass
    return [path for path in files if path.is_file()]


def _load(language: str) -> None:
    import gettext as gnu_gettext

    from babel.messages.pofile import read_po

    messages: dict[str, str] = {}
    plurals: dict[tuple[Optional[str], str], list[str]] = {}
    contexts: dict[tuple[str, str], str] = {}
    rule: Optional[Callable[[int], int]] = None
    for path in catalog_files(language):
        with open(path, "rb") as handle:
            catalog = read_po(handle, locale=language)
        if rule is None:
            rule = gnu_gettext.c2py(catalog.plural_expr)
        for message in catalog:
            if not message.id or message.fuzzy:
                continue
            # Un module chargé après peut préciser la traduction d'un texte du socle ou d'un module
            # dont il dépend.
            # Babel type `string` large (texte, ou formes du pluriel) : un message au pluriel a
            # toujours une suite de formes, un message simple un texte.
            if isinstance(message.id, (list, tuple)):
                forms = list(message.string or ())
                if forms and all(forms):
                    plurals[(message.context, message.id[0])] = forms
            elif not isinstance(message.string, str):
                continue
            elif message.string and message.context:
                contexts[(message.context, message.id)] = message.string
            elif message.string:
                messages[message.id] = message.string
    _PLURALS[language] = plurals
    _CONTEXTS[language] = contexts
    _PLURAL_RULES[language] = rule or (lambda n: int(n != 1))
    _CATALOGS[language] = messages


def catalog(language: str) -> dict[str, str]:
    if language == DEFAULT_LANGUAGE:
        return {}
    if language not in _CATALOGS:
        if getattr(_LOADING, "active", False):
            # Appel imbriqué pendant le chargement : l'import d'un module (déclenché par la liste
            # des catalogues) peut lui-même traduire un texte. Rendu tel quel, sans attendre un
            # verrou que ce même fil détient déjà.
            return {}
        with _LOCK:
            if language not in _CATALOGS:
                _LOADING.active = True
                try:
                    _load(language)
                finally:
                    _LOADING.active = False
    return _CATALOGS[language]


def reset_catalogs() -> None:
    """Pour les tests et après `extract` : relire les fichiers au prochain usage."""
    with _LOCK:
        _CATALOGS.clear()
        _PLURALS.clear()
        _CONTEXTS.clear()
        _PLURAL_RULES.clear()
        _TREES.clear()


def gettext(text: str, language: Optional[str] = None) -> str:
    language = language or get_language()
    if language == DEFAULT_LANGUAGE or not isinstance(text, str):
        return text
    return catalog(language).get(text, text)


def _(text: str, **values) -> str:
    translated = gettext(text)
    return translated.format(**values) if values else translated


def npgettext(context: Optional[str], singular: str, plural: str, n: int, **values) -> str:
    """
    Pluriel : la forme qui convient au nombre `n`, selon la règle de la langue (en-tête du `.po`).
    Sans traduction, la règle du français, langue des textes source : 0 et 1 au singulier. Les
    valeurs à placer (dont, en général, le nombre lui-même) passent en arguments nommés :

        ngettext("{count} cours", "{count} cours", count, count=count)
    """
    language = get_language()
    forms = None
    if language != DEFAULT_LANGUAGE:
        catalog(language)
        forms = _PLURALS.get(language, {}).get((context, singular))
    if forms:
        text = forms[min(_PLURAL_RULES[language](n), len(forms) - 1)]
    else:
        text = singular if n <= 1 else plural
    return text.format(**values) if values else text


def ngettext(singular: str, plural: str, n: int, **values) -> str:
    return npgettext(None, singular, plural, n, **values)


def pgettext(context: str, text: str, **values) -> str:
    """Un même texte français, deux sens : le contexte les distingue (`pgettext("menu", "Ouvrir")`)."""
    language = get_language()
    translated = text
    if language != DEFAULT_LANGUAGE:
        catalog(language)
        translated = _CONTEXTS.get(language, {}).get((context, text), text)
    return translated.format(**values) if values else translated


def N_(text: str) -> str:
    """Marque un texte à traduire plus tard, à l'affichage (relevé par `extract`), sans le traduire."""
    return text


# --------------------------------------------------------------------------------------------
# Formats d'affichage : heures, durées, dates, nombres (pendant de frontend/src/utils/format.ts)
# --------------------------------------------------------------------------------------------
#
# Une seule fonction par type de format, dans la langue de l'utilisateur. Le FRANÇAIS garde
# exactement ses conventions (« 08h30 », « 1h30 », « 17/12/2026 à 15h47 »), écrites ici : les
# formats standard du français donneraient « 08:30 ». Les AUTRES LANGUES prennent les formats
# standard (Babel, données CLDR) : en anglais britannique « 08:30 », « 17/12/2026, 15:47 ». Les
# DURÉES n'ont pas de format standard compact : un modèle traduisible (« {h}h{m} »).
#
# Ne concerne que l'AFFICHAGE : les échanges (dates ISO, minutes depuis minuit), les fichiers
# administratifs (STS-web, SIECLE), les noms de fichiers et les textes ENREGISTRÉS en base (nom
# d'une répartition, time_utils.minutes_to_hours) gardent leur format fixe.

# Variante régionale de chaque langue pour les formats (même choix que locale() côté interface).
_FORMAT_LOCALES = {"fr": "fr_FR", "en": "en_GB"}


def _format_locale(language: str) -> str:
    return _FORMAT_LOCALES.get(language, language)


def format_time(minutes_from_midnight: Optional[int], pad_hour: bool = True) -> str:
    """Heure de la journée, en minutes depuis minuit : « 08h30 » (ou « 8h30 » sans `pad_hour`)."""
    if minutes_from_midnight is None:
        return ""
    hours, minutes = divmod(int(minutes_from_midnight), 60)
    language = get_language()
    if language == DEFAULT_LANGUAGE:
        return f"{hours:02d}h{minutes:02d}" if pad_hour else f"{hours}h{minutes:02d}"
    from datetime import time

    from babel.dates import format_time as babel_format_time
    from babel.dates import get_time_format

    pattern = get_time_format("short", locale=_format_locale(language)).pattern
    if not pad_hour:
        pattern = pattern.replace("HH", "H").replace("hh", "h")
    return babel_format_time(time(hours, minutes), pattern, locale=_format_locale(language))


def format_duration(minutes: Optional[int], show_zero_minutes: bool = False) -> str:
    """Durée, en minutes : « 1h30 », « 2h » (ou « 2h00 » avec `show_zero_minutes`)."""
    if minutes is None:
        return ""
    hours, rest = divmod(int(minutes), 60)
    if rest == 0 and not show_zero_minutes:
        return _("{h}h", h=hours)
    return _("{h}h{m}", h=hours, m=str(rest).zfill(2))


def format_date(value) -> str:
    """Date : « 17/12/2026 »."""
    language = get_language()
    if language == DEFAULT_LANGUAGE:
        return value.strftime("%d/%m/%Y")
    from babel.dates import format_date as babel_format_date

    return babel_format_date(value, "short", locale=_format_locale(language))


def format_datetime(value) -> str:
    """Date et heure : « 17/12/2026 à 15h47 » en français ; « 17/12/2026, 15:47 » en anglais."""
    language = get_language()
    if language == DEFAULT_LANGUAGE:
        return value.strftime("%d/%m/%Y à %Hh%M")
    from babel.dates import format_datetime as babel_format_datetime

    return babel_format_datetime(value, "short", locale=_format_locale(language))


def format_number(value) -> str:
    """Nombre : le français garde l'affichage actuel (chiffres bruts) ; les autres langues, le
    format standard (« 1,234.5 » en anglais britannique)."""
    if value is None:
        return ""
    language = get_language()
    if language == DEFAULT_LANGUAGE:
        return str(value)
    from babel.numbers import format_decimal

    return format_decimal(value, locale=_format_locale(language))


# --------------------------------------------------------------------------------------------
# Valeurs livrées par les données des modules
# --------------------------------------------------------------------------------------------

# Colonnes des données livrées (`data/*.json`) dont la valeur est un texte à traduire à l'affichage.
DELIVERED_TEXT_COLUMNS = ("name", "long_name", "label")
_DELIVERED: Optional[dict[str, dict[str, set]]] = None


def delivered_values() -> dict[str, dict[str, set]]:
    """{table: {colonne: {textes livrés}}}, d'après les `data/*.json` des modules chargés."""
    global _DELIVERED
    if _DELIVERED is None:
        import json

        found: dict[str, dict[str, set]] = {}
        try:
            from backend.app.core.modules import loaded_modules
            manifests = loaded_modules()
        except Exception:  # noqa: BLE001 — modules non chargeables (outils, tests isolés) : aucune donnée livrée
            manifests = []
        for manifest in manifests:
            for path in sorted((manifest.path / "data").glob("*.json")):
                document = json.loads(path.read_text(encoding="utf-8"))
                for record in document.get("records", []):
                    for column in DELIVERED_TEXT_COLUMNS:
                        if isinstance(record.get(column), str):
                            found.setdefault(document["model"], {}).setdefault(column, set()).add(record[column])
        _DELIVERED = found
    return _DELIVERED


def translate_delivered_values(table: Optional[str], record: dict) -> dict:
    """
    Traduit, dans un enregistrement renvoyé par l'API, les valeurs identiques au texte livré par les
    données d'un module. Une valeur saisie ou modifiée par l'établissement n'a pas de traduction et
    reste telle quelle. `display_name` suit le nom quand il en est la copie.
    """
    language = get_language()
    if language == DEFAULT_LANGUAGE or not table:
        return record
    columns = delivered_values().get(table)
    if not columns:
        return record
    messages = catalog(language)
    for column, texts in columns.items():
        value = record.get(column)
        if value in texts and value in messages:
            if record.get("display_name") == value:
                record["display_name"] = messages[value]
            record[column] = messages[value]
    return record


# --------------------------------------------------------------------------------------------
# Traduction en sortie des structures assemblées
# --------------------------------------------------------------------------------------------

_TREES: dict[tuple[str, str, int], Any] = {}


def translate_tree(node: Any, language: Optional[str] = None, keys: frozenset = DISPLAY_KEYS) -> Any:
    """
    Copie de `node` (dictionnaires et listes) où les valeurs des clés d'affichage sont traduites. En
    français, `node` lui-même est rendu, sans copie. Les options d'une liste déroulante
    (`options: [{value, label}]`) et les noms des filtres prédéfinis sont traduits aussi.
    """
    language = language or get_language()
    if language == DEFAULT_LANGUAGE:
        return node
    messages = catalog(language)
    if not messages:
        return node

    def walk(value: Any, parent_key: Optional[str] = None) -> Any:
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                if isinstance(item, str) and (key in keys or (key == "name" and parent_key == "predefinedFilters")):
                    result[key] = messages.get(item, item)
                else:
                    result[key] = walk(item, key)
            return result
        if isinstance(value, list):
            return [walk(item, parent_key) for item in value]
        return value

    return walk(node)


def translate_cached(name: str, node: Any, language: Optional[str] = None, keys: frozenset = DISPLAY_KEYS) -> Any:
    """`translate_tree` mémorisé : une copie par langue et par structure (assemblée une fois)."""
    language = language or get_language()
    if language == DEFAULT_LANGUAGE:
        return node
    cache_key = (name, language, id(node))
    if cache_key not in _TREES:
        _TREES[cache_key] = translate_tree(node, language, keys)
    return _TREES[cache_key]


def translate_detail(detail: Any) -> Any:
    """Message d'erreur renvoyé au client : traduit s'il figure tel quel au catalogue."""
    if isinstance(detail, str):
        return gettext(detail)
    if isinstance(detail, dict) and isinstance(detail.get("message"), str):
        return {**detail, "message": gettext(detail["message"])}
    return detail


class LanguageMiddleware:
    """
    Middleware ASGI : ouvre la langue de la requête, celle du navigateur (Accept-Language) à
    défaut de mieux. Pour un utilisateur connecté, `current_db_user` la remplace ensuite par celle
    de son compte (ou de l'instance). Middleware « brut », comme `DbSlugContextMiddleware`.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        header = None
        for name, value in scope.get("headers", ()):
            if name == b"accept-language":
                header = value.decode("latin-1")
                break
        token = begin_request(from_accept_language(header))
        try:
            await self.app(scope, receive, send)
        finally:
            end_request(token)
