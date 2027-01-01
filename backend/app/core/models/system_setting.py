"""
Paramètres système (`SystemSetting`) : une table clé/valeur du SOCLE, que tous les modules utilisent
(voir specs/archive/plan_modularite.md § 5.12, architecture.md § 28.I).

Le socle garde la table, l'écran « Paramètres système », la lecture et l'écriture d'une valeur, et le
refus d'une clé que personne n'a déclarée. Chaque module déclare ses clés (`declare_setting` : libellé,
caractère obligatoire ou non modifiable, place dans la liste) et ajoute ses contrôles en étendant
`SystemSetting` (`_validate_value_for_key`, `create`, `update`, `delete`, avec `super()`).

Ce qui est publié à l'écran — liste des clés et libellés, champs obligatoires et en lecture seule —
est calculé à partir des déclarations, dans leur ordre.

Type de saisie (`declare_setting(..., value_type=..., options=...)`) : « text » par défaut, « boolean »
(valeur `true` / `false`), « number » (entier positif, bornes `min` / `max` et unité `unit`
facultatives), « select » (une des `options`, liste de `{value, label}`), « time » (heure, stockée en
minutes après minuit) ou « json » (texte JSON, toujours en lecture seule à l'écran). Contrôlé à
l'écriture : chaque module déclare entièrement ses paramètres, l'interface n'en tient aucune liste.

Page de réglages (`SystemSettingsForm`, ressource `system_settings_form`, architecture.md § 28.I) :
un enregistrement unique dont chaque paramètre déclaré est un champ, rangé dans sa rubrique
(`declare_setting_section`, `section=`), avec son aide (`help`) et sa valeur par défaut (`default`,
lue quand la ligne manque). L'écran « Paramètres › Réglages » est ce formulaire ; la table reste la
mémoire des valeurs.

Paramètre **secret** (`declare_setting(..., secret=True)`, ex. une clé d'API) : sa valeur ne quitte
jamais le serveur. L'API la renvoie masquée (`mask_secret_value`), refuse de la retrouver par un
filtre, et le code serveur la lit en clair avec `get_system_setting_value`. Voir architecture.md
§ 28.I.
"""
import enum
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, TransientModel, constrains


@dataclass
class SettingDeclaration:
    key: str
    label: str
    module: str
    required: bool = False
    read_only: bool = False
    secret: bool = False
    value_type: str = "text"
    options: Optional[list] = None
    section: Optional[str] = None
    help: Optional[str] = None
    default: Optional[str] = None
    unit: Optional[str] = None
    min: Optional[int] = None
    max: Optional[int] = None
    placeholder: Optional[str] = None


@dataclass
class SettingSection:
    id: str
    label: str
    sequence: int
    module: str


VALUE_TYPES = ("text", "boolean", "number", "select", "time", "json")
_DECLARATIONS: dict[str, SettingDeclaration] = {}
_PLACES: dict[str, Any] = {}
_SECTIONS: dict[str, SettingSection] = {}


def _caller_module() -> str:
    import inspect

    return inspect.stack()[2].frame.f_globals.get("__name__", "?")


def declare_setting_section(section_id: str, label: str, *, sequence: int) -> str:
    """
    Déclare une rubrique de la page de réglages : un groupe titré, rangé par `sequence` croissante
    (les rubriques des modules s'intercalent sans se connaître). Retourne son identifiant.
    """
    module = _caller_module()
    if section_id in _SECTIONS and _SECTIONS[section_id].module != module:
        raise ValueError(f"Rubrique de réglages « {section_id} » déjà déclarée par {_SECTIONS[section_id].module}.")
    _SECTIONS[section_id] = SettingSection(section_id, label, sequence, module)
    _refresh_settings_form()
    return section_id


def declare_setting(key: str, label: str, *, required: bool = False, read_only: bool = False, secret: bool = False,
                    after: Any = None, value_type: str = "text", options: Optional[list] = None,
                    section: Optional[str] = None, help: Optional[str] = None, default: Optional[str] = None,
                    unit: Optional[str] = None, min: Optional[int] = None, max: Optional[int] = None,
                    placeholder: Optional[str] = None) -> str:
    """
    Déclare une clé de paramètre système. `after` : clé après laquelle la placer dans la liste (ou
    liste d'ancres de repli, voir core/modules/extension.py::ordered_names) — par défaut en fin.
    `secret` : valeur jamais renvoyée en clair par l'API (voir la docstring du fichier).
    `value_type` / `options` / `unit` / `min` / `max` : type de saisie (voir la docstring du fichier).
    `section` : rubrique de la page de réglages (`declare_setting_section`) ; `help` : aide affichée
    à côté du libellé ; `default` : valeur (texte stocké) lue quand la ligne manque.
    Retourne la clé, pour en faire une constante du module.
    """
    if value_type not in VALUE_TYPES:
        raise ValueError(f"Type de paramètre système inconnu : {value_type!r}.")
    if (value_type == "select") != bool(options):
        raise ValueError(f"Paramètre système {key} : des options pour une liste déroulante, et seulement pour elle.")

    module = _caller_module()
    if key in _DECLARATIONS and _DECLARATIONS[key].module != module:
        raise ValueError(_("Paramètre système « {key} » déjà déclaré par {module}.", key=key, module=_DECLARATIONS[key].module))
    _DECLARATIONS[key] = SettingDeclaration(key, label, module, required, read_only, secret, value_type, options,
                                            section, help, default, unit, min, max, placeholder)
    if after is not None:
        _PLACES[key] = after
    _refresh_settings_form()
    return key


def declared_settings() -> list[SettingDeclaration]:
    from backend.app.core.modules import ordered_names

    names = list(_DECLARATIONS)
    return [_DECLARATIONS[name] for name in ordered_names(names, {k: v for k, v in _PLACES.items() if k in names})]


def secret_setting_keys() -> list[str]:
    return [declaration.key for declaration in declared_settings() if declaration.secret]


# Longueur à partir de laquelle les 4 derniers caractères d'un secret sont montrés, pour que
# l'administrateur reconnaisse la clé enregistrée : en deçà, ils en dévoileraient une trop grande part.
_SECRET_SUFFIX_MIN_LENGTH = 16
_SECRET_MASK = "••••"


def mask_secret_value(value: Optional[str]) -> str:
    """Forme publiée d'une valeur secrète : vide si aucune valeur, sinon un masque."""
    if not value:
        return ""
    if len(value) >= _SECRET_SUFFIX_MIN_LENGTH:
        return _SECRET_MASK + value[-4:]
    return _SECRET_MASK * 2


_KEY_ENUM_CACHE: dict = {}


def setting_key_enum():
    """Type publié de la clé : une énumération des clés déclarées, dans leur ordre (schéma OpenAPI)."""
    keys = tuple(declaration.key for declaration in declared_settings())
    if keys not in _KEY_ENUM_CACHE:
        _KEY_ENUM_CACHE[keys] = enum.Enum("SystemSettingKey", {key: key for key in keys}, type=str)
    return _KEY_ENUM_CACHE[keys]


def _key_options():
    return [{"value": d.key, "label": d.label} for d in declared_settings()]


def _keys_condition(attribute: str) -> list:
    """Condition déclarative d'interface (domaine, voir utils/fieldExpressions.ts) : vraie pour les
    lignes dont la clé est déclarée avec `attribute` (required, read_only)."""
    return [["key", "in", [d.key for d in declared_settings() if getattr(d, attribute)]]]


class SystemSetting(Base):
    __tablename__ = "system_settings"
    # Jamais dupliqué seul (architecture.md § 15.AM) : une seule ligne par clé.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Simple texte en base (la liste des clés appartient aux modules) ; même longueur qu'avant, et
    # publié comme une énumération des clés déclarées (`python_type`, voir generic.py).
    key: Mapped[str] = mapped_column(String(49), index=True, unique=True, nullable=False, info={
        "label": N_("Paramètre système"),
        "type": "select",
        "options": _key_options,
        "python_type": setting_key_enum,
    })
    value: Mapped[str] = mapped_column(Text, nullable=False, info={
        "label": N_("Valeur"), "placeholder": N_("ex: 30"),
        # Requis uniquement pour les paramètres qui doivent toujours porter une valeur exploitable
        # (voir architecture.md §15.F.bis) — un seul champ `value` partagé par toutes les clés, donc
        # une condition PAR LIGNE plutôt qu'un `required` statique qui s'appliquerait à toutes.
        # Calculée à partir des déclarations (declare_setting(..., required=True)).
        "requiredExpr": lambda: _keys_condition("required"),
        # Paramètres gérés par un assistant ou un traitement (déclarés read_only=True) : restriction
        # d'interface (readOnlyExpr, comme toute colonne — voir architecture.md §15.E) ; l'API
        # générique reste fonctionnelle pour l'admin et les scripts.
        "readOnlyExpr": lambda: _keys_condition("read_only"),
        # La saisie se fait dans la page de réglages (SystemSettingsForm, plus bas), où chaque
        # paramètre est un champ typé ; les secrets n'y quittent jamais le serveur.
    })

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : le libellé déclaré du paramètre (« Pas horaire
        standard… »), traduit ; à défaut, sa clé."""
        from backend.app.core.i18n import translate_detail
        declaration = _DECLARATIONS.get(self.key)
        if declaration is None:
            return self.key or str(self.id or "")
        section = _SECTIONS.get(declaration.section) if declaration.section else None
        label = translate_detail(declaration.label)
        return f"{translate_detail(section.label)} : {label}" if section else label

    @constrains("key")
    def _check_key_is_declared(self, db):
        if self.key not in _DECLARATIONS:
            raise ValueError(_("Paramètre système inconnu : « {key} » (aucun module ne le déclare).", key=self.key))

    def _api_masked_values(self) -> dict:
        """
        Champs à remplacer avant de quitter le serveur (api/generic.py::sqla_to_dict). En retour,
        un masque renvoyé tel quel par le client est ignoré à l'écriture (make_update_endpoint).
        """
        if self.key in secret_setting_keys():
            return {"value": mask_secret_value(self.value)}
        return {}

    @classmethod
    def _apply_domain(cls, query, domain: dict):
        # Filtrer sur la valeur reviendrait à deviner un secret par essais successifs : un filtre
        # sur `value` ne trouve jamais une ligne secrète.
        query = super()._apply_domain(query, domain)
        if "value" in domain and secret_setting_keys():
            query = query.filter(cls.key.notin_(secret_setting_keys()))
        return query

    @classmethod
    def get_system_setting_value(cls, db, key: str) -> Optional[str]:
        from backend.app.core.system_mode import sudo

        # Seule la colonne `value` est lue, pas l'objet entier : cette lecture sert aussi au schéma
        # de l'API, construit au chargement, AVANT la mise à niveau de la base par défaut — lire
        # toutes les colonnes faisait échouer le démarrage dès qu'une colonne était ajoutée au
        # socle (constaté avec `external_id`, architecture.md § 29.H).
        # Lu en mode système, comme `ir.config_parameter.get_param` chez Odoo : un paramètre sert
        # le calcul de l'application, quel que soit le droit de l'utilisateur sur cet écran.
        with sudo(db) as sdb:
            return sdb.execute(select(cls.value).where(cls.key == key).limit(1)).scalar()

    @classmethod
    def get_system_setting_values(cls, db, keys) -> dict:
        """
        Plusieurs paramètres en une requête (`key IN (...)`) : `{clé: valeur}`, None pour une clé
        absente. Pour une route qui en lit plusieurs (audit d'architecture, BACK-8 point 3) — mêmes
        règles que `get_system_setting_value` (colonnes lues, mode système).
        """
        from backend.app.core.system_mode import sudo

        keys = [key.value if hasattr(key, "value") else key for key in keys]
        # Mode système, comme `get_system_setting_value` : un paramètre sert le calcul de
        # l'application, quel que soit le droit de l'utilisateur sur l'écran des paramètres.
        with sudo(db) as sdb:
            found: dict[str, str] = {row.key: row.value for row in sdb.execute(select(cls.key, cls.value).where(cls.key.in_(keys)))}
        return {key: found.get(key) for key in keys}

    @classmethod
    def _validate_value_for_key(cls, db, key, value, bypass_grid_checks: bool = False, **kwargs):
        """
        Contrôle d'une valeur selon sa clé — point d'extension des modules (voir la docstring du
        fichier). Ici, le contrôle du type déclaré ; une valeur vide reste permise (le caractère
        obligatoire est l'affaire de `required`).
        """
        key = key.value if hasattr(key, "value") else key
        declaration = _DECLARATIONS.get(key)
        if declaration is None or value is None or str(value) == "":
            return
        text_value = str(value)
        if declaration.value_type == "boolean" and text_value not in ("true", "false"):
            raise ValueError(_("Le paramètre « {key} » attend « true » ou « false ».", key=key))
        if declaration.value_type in ("number", "time") and not text_value.isdigit():
            raise ValueError(_("Le paramètre « {key} » attend un nombre entier positif.", key=key))
        # Hors bornes accepté pendant l'assistant « Grille horaire », qui traverse des états
        # intermédiaires (bypass_grid_checks, voir timetable_base/models/system_settings.py).
        if declaration.value_type == "time" and not bypass_grid_checks and int(text_value) >= 24 * 60:
            raise ValueError(_("Le paramètre « {key} » attend une heure de la journée.", key=key))
        if declaration.value_type == "number":
            if declaration.min is not None and int(text_value) < declaration.min:
                raise ValueError(_("Le paramètre « {key} » vaut au moins {value}.", key=key, value=declaration.min))
            if declaration.max is not None and int(text_value) > declaration.max:
                raise ValueError(_("Le paramètre « {key} » vaut au plus {value}.", key=key, value=declaration.max))
        if declaration.value_type == "json":
            import json
            try:
                json.loads(text_value)
            except ValueError:
                raise ValueError(_("Le paramètre « {key} » attend un texte JSON.", key=key)) from None
        if declaration.value_type == "select":
            assert declaration.options is not None  # exigées pour une liste déroulante (declare_setting)
            allowed_values = [str(option["value"]) for option in declaration.options]
            if text_value not in allowed_values:
                allowed = ", ".join(allowed_values)
                raise ValueError(_("Valeur invalide pour le paramètre « {key} » : valeurs permises {values}.", key=key, values=allowed))

    @classmethod
    # `bypass_grid_checks` se passe par nom (jamais en position) : une surcharge de module, qui le
    # relaie par **kwargs (règle 2 des extensions), reste ainsi compatible pour mypy.
    def create(cls, db, vals: dict, *, bypass_grid_checks: bool = False, **kwargs):
        if vals.get("key") is not None and vals.get("value") is not None:
            cls._validate_value_for_key(db, vals["key"], vals["value"], bypass_grid_checks=bypass_grid_checks)
        return super().create(db, vals)

    def update(self, db, vals: dict, *, bypass_grid_checks: bool = False, **kwargs):
        if self.key in secret_setting_keys():
            if 'key' in vals and vals['key'] != self.key:
                # Sous une autre clé, la valeur deviendrait lisible.
                raise ValueError(_("La clé d'un paramètre secret ne peut pas être changée : supprimez-le puis créez l'autre."))
        if 'value' in vals and str(vals['value']) != str(self.value):
            self._validate_value_for_key(db, self.key, vals['value'], bypass_grid_checks=bypass_grid_checks)
        return super().update(db, vals)


# --------------------------------------------------------------------------------------------
# Page de réglages : un enregistrement unique, un champ par paramètre déclaré
# --------------------------------------------------------------------------------------------

SETTINGS_FORM_ID = 1


def form_settings() -> list[SettingDeclaration]:
    """Paramètres dans l'ordre de la page : rubriques par `sequence`, puis ordre des déclarations ;
    un paramètre sans rubrique vient en dernier."""
    declarations = declared_settings()
    position = {declaration.key: index for index, declaration in enumerate(declarations)}

    def sort_key(declaration: SettingDeclaration):
        section = _SECTIONS.get(declaration.section) if declaration.section else None
        return (section.sequence if section else 10 ** 6, section.id if section else "", position[declaration.key])

    return sorted(declarations, key=sort_key)


def _field_info(declaration: SettingDeclaration) -> dict:
    """Description publiée d'un paramètre comme champ de la page de réglages (schéma de l'API)."""
    info: dict = {"label": declaration.label}
    section = _SECTIONS.get(declaration.section) if declaration.section else None
    if section:
        info["formGroup"] = section.label
    if declaration.help:
        info["help"] = declaration.help
    if declaration.placeholder:
        info["placeholder"] = declaration.placeholder
    if declaration.required:
        info["required_field"] = True
    if declaration.read_only or declaration.value_type == "json":
        info["readOnly"] = True
    if declaration.secret:
        info["type"] = "text"
        info["widget"] = "secret"
    elif declaration.value_type == "time":
        info["type"] = "number"
        info["widget"] = "clock_time"
    elif declaration.value_type == "select":
        info["type"] = "select"
        info["options"] = declaration.options
    else:
        info["type"] = declaration.value_type
    if declaration.value_type == "json" and declaration.unit:
        info["unitLabel"] = declaration.unit
    if declaration.value_type == "number":
        for name in ("min", "max"):
            if getattr(declaration, name) is not None:
                info[name] = getattr(declaration, name)
        if declaration.unit:
            info["unitLabel"] = declaration.unit
    return info


def _refresh_settings_form() -> None:
    """Recalcule les champs de la page de réglages après chaque déclaration (les modules déclarent
    leurs paramètres à l'import, avant que le schéma de l'API ne soit construit)."""
    form = globals().get("SystemSettingsForm")
    if form is None:
        return
    from backend.app.core.modules.activation import class_module_name
    from backend.app.core.modules.extension import _FIELD_OWNERS

    declarations = form_settings()
    form._fields[:] = ["id", "display_name"] + [declaration.key for declaration in declarations]
    form._field_info.clear()
    form._field_info.update({declaration.key: _field_info(declaration) for declaration in declarations})
    # Un paramètre déclaré par un module désactivé dans une base n'y est ni publié ni écrit
    # (activation.py::filter_openapi, strip_inactive_fields), comme un champ ajouté par ce module.
    owners = _FIELD_OWNERS.setdefault(form, {})
    owners.clear()
    for declaration in declarations:
        module = class_module_name(declaration.module)
        if module != "core":
            owners[declaration.key] = module


def _to_field_value(declaration: SettingDeclaration, stored: Optional[str]):
    """Texte stocké → valeur du champ (booléen, entier, objet JSON)."""
    if stored is None or stored == "":
        return None if declaration.value_type != "boolean" else False
    if declaration.value_type == "boolean":
        return stored == "true"
    if declaration.value_type in ("number", "time"):
        return int(stored) if stored.isdigit() else stored
    if declaration.value_type == "json":
        import json
        try:
            return json.loads(stored)
        except ValueError:
            return stored
    return stored


def _to_stored_value(declaration: SettingDeclaration, value) -> str:
    """Valeur du champ → texte stocké."""
    if value is None:
        return ""
    if declaration.value_type == "boolean":
        return "true" if value in (True, "true") else "false"
    if declaration.value_type == "json" and not isinstance(value, str):
        import json
        return json.dumps(value)
    return str(value)


class SystemSettingsForm(TransientModel):
    """
    Page de réglages (architecture.md § 28.I) : un seul enregistrement (`id` 1) dont chaque
    paramètre déclaré est un champ — libellé, aide, type, rubrique viennent de `declare_setting`.
    Lire donne les valeurs de la table (ou la valeur par défaut déclarée) ; écrire met à jour, dans
    la transaction de la requête, chaque paramètre modifié par `SystemSetting.update` (contrôles des
    modules compris) : une erreur annule tout.
    """
    __tablename__ = "system_settings_form"
    _fields: list = []
    _field_info: dict = {}

    def __init__(self, values: dict):
        self.id = SETTINGS_FORM_ID
        self._values = values
        for key, value in values.items():
            setattr(self, key, value)

    @property
    def display_name(self) -> str:
        return _("Réglages")

    @classmethod
    def _load(cls, db) -> "SystemSettingsForm":
        from backend.app.core.system_mode import sudo

        # Mode système délibéré et étroit : la page de réglages n'est qu'une vue de la table
        # system_settings. Le droit de lecture vérifié est celui de system_settings_form ; on lit
        # ici les seules paires clé-valeur, et les secrets sortent masqués (_api_masked_values).
        # Chaque écriture repasse par SystemSetting.update, avec les droits de system_settings.
        with sudo(db) as sdb:
            stored = {key: value for key, value in sdb.execute(select(SystemSetting.key, SystemSetting.value))}
        values = {}
        for declaration in form_settings():
            raw = stored.get(declaration.key, declaration.default)
            values[declaration.key] = _to_field_value(declaration, raw)
        return cls(values)

    @classmethod
    def read(cls, db, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        wanted = (domain or {}).get("id")
        if wanted is not None and int(wanted) != SETTINGS_FORM_ID:
            return []
        return [cls._load(db)]

    def _api_masked_values(self) -> dict:
        """Secrets : leur masque, jamais leur valeur (même convention que SystemSetting)."""
        return {key: mask_secret_value(self._values.get(key)) for key in secret_setting_keys() if key in self._values}

    def update(self, db, vals: dict):
        from backend.app.core.i18n import translate_detail

        rows = {row.key: row for row in db.query(SystemSetting).filter(SystemSetting.key.in_(list(vals))).all()} if vals else {}
        for declaration in form_settings():
            if declaration.key not in vals:
                continue
            if declaration.read_only or declaration.value_type == "json":
                continue
            stored = _to_stored_value(declaration, vals[declaration.key])
            row = rows.get(declaration.key)
            current = row.value if row is not None else (declaration.default or "")
            if stored == current:
                continue
            if declaration.required and stored == "":
                raise ValueError(_("« {label} » est obligatoire.", label=translate_detail(declaration.label)))
            try:
                if row is None:
                    SystemSetting.create(db, {"key": declaration.key, "value": stored})
                else:
                    row.update(db, {"value": stored})
            except ValueError as error:
                # Les contrôles nomment le paramètre par sa clé technique : à l'écran, son libellé.
                raise ValueError(str(error).replace(declaration.key, translate_detail(declaration.label))) from error
        return type(self)._load(db)


_refresh_settings_form()
