"""
Assemblage des menus et des écrans à partir du `ui.json` de chaque module (specs/archive/plan_modularite.md § 5.5).

Le `ui.json` d'un module est une **liste d'opérations**. Chacune dit **où** agir et **quoi** faire :

| Où | Désigne |
|---|---|
| `"menu": "module.id"` | un menu, à n'importe quel niveau |
| `"panel": "module.id"` | un panneau ; puis `field`, `before_field`, `after_field`, ou `into` (onglet, groupe) |
| `"path": "$…"` | n'importe quoi, en JSONPath (RFC 9535) ; seul, depuis la racine ; avec `menu`/`panel`, à l'intérieur |

| Quoi | Effet |
|---|---|
| `insert` | ajoute à la fin, ou avant/après l'élément nommé par `before`/`after` |
| `attributes` | change les propriétés citées (`null` : retire la propriété) ; jamais les contenus |
| `replace` | remplace l'élément entier, qui garde son `id` |
| `move` | déplace l'élément avec son contenu (`into`, `before`, `after`, `before_field`, `after_field`) |
| `remove` | retire l'élément et son contenu |

**Ordre des menus voisins et des tuiles d'un tableau de bord** : par défaut, celui des opérations
(`before`/`after`). Une rubrique dont les entrées portent toutes un entier `sequence`, ou un tableau de
bord dont toutes les tuiles en portent un, les range par ordre croissant, une fois tous les modules
appliqués : un module y place son élément sans connaître ceux des autres. Dans une même collection, soit
tous les éléments ont une `sequence`, soit aucun (sinon le démarrage échoue, avec les éléments en cause).

Les formes courtes `menu` et `panel` sont traduites en JSONPath : le chargeur inscrit sur chaque menu
et panneau le module qui l'a créé (clé interne `__module__`). Une cible introuvable, un chemin qui
trouve plusieurs éléments sans `"multiple": true`, un chemin par position (`[3]`), deux menus voisins
de même `id`, ou un champ ajouté à un écran dont les champs ne sont pas décrits : autant d'erreurs
qui empêchent le démarrage, avec le nom du module.

**La réponse envoyée à l'interface est identique à celle d'avant les modules** : les clés internes
(`__module__`, …) sont retirées, comme les `id` des onglets et groupes de champs (ils ne servent
qu'à les viser), et un champ écrit en forme courte (`"name"`) le redevient s'il n'a reçu aucune
propriété. En interne, tous les champs sont des objets `{"key": …}` : un filtre JSONPath sur `key`
les trouve tous.
"""
from __future__ import annotations

import copy
import json
import re
from typing import Any, Optional

import jsonpath

from backend.app.core.modules.manifest import ModuleError

MODULE_KEY = "__module__"
SHORT_KEY = "__short__"
LAYOUT_TYPES = {"notebook", "page", "group"}
CONTENT_KEYS = {"children", "panels", "fields", "columns", "tiles"}
_POSITION_RE = re.compile(r"\[\s*-?\d+\s*(:[^\]]*)?\]")


class _Root:
    """Racine du document : une liste de menus de premier niveau."""


class UiSchemaError(ModuleError):
    """L'arbre assemblé ne suit pas le schéma des écrans (ui_schema.py)."""


# --------------------------------------------------------------------------------------------
# Normalisation (entrée) et nettoyage (sortie)
# --------------------------------------------------------------------------------------------

def _normalize_fields(fields: list) -> list:
    result = []
    for item in fields:
        if isinstance(item, str):
            result.append({"key": item, SHORT_KEY: True})
        elif isinstance(item, dict):
            item = dict(item)
            if "children" in item and isinstance(item["children"], list):
                item["children"] = _normalize_fields(item["children"])
            result.append(item)
        else:
            result.append(item)
    return result


def _prepare_new(node: Any, module: str) -> Any:
    """Marque menus et panneaux insérés par `module`, normalise les champs des formulaires."""
    if isinstance(node, list):
        return [_prepare_new(item, module) for item in node]
    if not isinstance(node, dict):
        return node
    node = copy.deepcopy(node)
    if "id" in node and MODULE_KEY not in node:
        node[MODULE_KEY] = module
    if isinstance(node.get("children"), list):
        node["children"] = [_prepare_new(c, module) for c in node["children"]]
    if isinstance(node.get("panels"), list):
        node["panels"] = [_prepare_panel(p, module) for p in node["panels"]]
    return node


def _prepare_panel(panel: Any, module: str) -> Any:
    if not isinstance(panel, dict):
        return panel
    panel = copy.deepcopy(panel)
    if "id" in panel and MODULE_KEY not in panel:
        panel[MODULE_KEY] = module
    form = panel.get("formConfig")
    if isinstance(form, dict) and isinstance(form.get("fields"), list):
        form["fields"] = _normalize_fields(form["fields"])
    if isinstance(panel.get("tiles"), list):
        panel["tiles"] = _prepare_tiles(panel["tiles"], module)
    # Conteneur (panneaux imbriqués, architecture.md § 15) : ses panneaux sont préparés de même.
    if isinstance(panel.get("panels"), list):
        panel["panels"] = [_prepare_panel(child, module) for child in panel["panels"]]
    return panel


def iter_panels(panels) -> list:
    """Panneaux d'un écran **à plat** : les conteneurs (panneaux imbriqués) remplacés par leurs
    panneaux, dans l'ordre. Les rôles ne dépendent pas de la place d'un panneau."""
    flat = []
    for panel in panels or []:
        if not isinstance(panel, dict):
            continue
        if isinstance(panel.get("panels"), list):
            flat.extend(iter_panels(panel["panels"]))
        else:
            flat.append(panel)
    return flat


def _prepare_tiles(items: list, module: str) -> list:
    """Tuiles d'un tableau de bord (panneau `GenericDashboard`, architecture.md § 28.Q) : chacune
    porte un `id` et un `type`, et reçoit le module qui l'a déclarée, comme menus et panneaux."""
    prepared = []
    for item in items:
        if not isinstance(item, dict) or not item.get("id") or not item.get("type"):
            raise ModuleError(f"Module « {module} » : une tuile porte un « id » et un « type » : {item!r}.")
        groups = item.get("groups")
        if groups is not None and not (isinstance(groups, list) and all(isinstance(g, str) for g in groups)):
            raise ModuleError(
                f"Module « {module} » : « groups » de la tuile « {item['id']} » est la balise de droits "
                "(liste de noms de groupes), pas un paramètre de la tuile."
            )
        item = copy.deepcopy(item)
        item.setdefault(MODULE_KEY, module)
        prepared.append(item)
    return prepared


def clean_for_output(node: Any, in_fields: bool = False) -> Any:
    """Retire les clés internes ; remet en forme courte les champs restés sans propriété."""
    if isinstance(node, list):
        return [clean_for_output(item, in_fields) for item in node]
    if not isinstance(node, dict):
        return node
    if in_fields and node.get(SHORT_KEY) and set(node) == {"key", SHORT_KEY}:
        return node["key"]
    result = {}
    is_layout = in_fields and node.get("type") in LAYOUT_TYPES
    for key, value in node.items():
        if key.startswith("__") and key.endswith("__"):
            continue
        if is_layout and key == "id":
            continue
        if key == "fields" and isinstance(value, list):
            result[key] = clean_for_output(value, True)
        elif key == "children" and in_fields:
            result[key] = clean_for_output(value, True)
        else:
            result[key] = clean_for_output(value, False)
    return result


# --------------------------------------------------------------------------------------------
# Localisation des éléments
# --------------------------------------------------------------------------------------------


def _only_removed_columns(items: Any) -> bool:
    """Insertion de colonnes qui ne fait que retirer des colonnes (`{clé: {"hidden": true}}`)."""
    return isinstance(items, dict) and bool(items) and all(isinstance(v, dict) and v.get("hidden") is True for v in items.values())

def _get(root: Any, parts: tuple) -> Any:
    node = root
    for part in parts:
        node = node[part]
    return node


def _find_paths(root: Any, path: str, module: str) -> list[tuple]:
    if _POSITION_RE.search(path):
        raise ModuleError(f"Module « {module} » : le chemin « {path} » vise un élément par sa position ; filtrer par id, key, component ou resourceKey.")
    try:
        return [tuple(match.parts) for match in jsonpath.finditer(path, root)]
    except jsonpath.JSONPathError as error:
        raise ModuleError(f"Module « {module} » : chemin JSONPath invalide « {path} » ({error}).") from error


def _qualified(ref: str, module: str, kind: str) -> tuple[str, str]:
    if "." not in ref:
        raise ModuleError(f"Module « {module} » : « {kind}: {ref} » doit être qualifié par son module (« module.id »).")
    owner, _, ident = ref.partition(".")
    return owner, ident


def _short_form_path(ref: str, module: str, kind: str) -> str:
    owner, ident = _qualified(ref, module, kind)
    return f"$..[?@.{MODULE_KEY}=={json.dumps(owner)} && @.id=={json.dumps(ident)}]"


def _path_sort_key(parts: tuple) -> tuple:
    return tuple((0, part, "") if isinstance(part, int) else (1, 0, str(part)) for part in parts)


class UiAssembler:
    def __init__(self) -> None:
        self.root: list = []
        self.removed: dict[tuple[str, str], str] = {}

    # -- résolution d'une opération -------------------------------------------------------
    def _resolve(self, op: dict, module: str) -> list[tuple]:
        base: tuple = ()
        label = None
        if "menu" in op or "panel" in op:
            kind = "menu" if "menu" in op else "panel"
            ref = op[kind]
            label = f"{kind} « {ref} »"
            found = _find_paths(self.root, _short_form_path(ref, module, kind), module)
            if not found:
                owner, ident = _qualified(ref, module, kind)
                remover = self.removed.get((owner, ident))
                why = f" (supprimé par le module « {remover} »)" if remover else ""
                raise ModuleError(f"Module « {module} » : {label} introuvable{why}.")
            if len(found) > 1:
                raise ModuleError(f"Module « {module} » : {label} désigne plusieurs éléments.")
            base = found[0]
            if "path" in op:
                inner = _find_paths(_get(self.root, base), op["path"], module)
                found = [base + p for p in inner]
            else:
                found = [base]
        elif "path" in op:
            label = f"chemin « {op['path']} »"
            found = _find_paths(self.root, op["path"], module)
        else:
            raise ModuleError(f"Module « {module} » : opération sans cible (menu, panel ou path) : {op}.")
        if not found:
            raise ModuleError(f"Module « {module} » : {label} introuvable.")
        if len(found) > 1 and not op.get("multiple"):
            raise ModuleError(f"Module « {module} » : {label} trouve {len(found)} éléments ; ajouter \"multiple\": true si c'est voulu.")
        return found

    # -- champs d'un panneau ----------------------------------------------------------------
    @staticmethod
    def _form_fields(panel: dict, module: str, ref: str) -> list:
        form = panel.get("formConfig") if isinstance(panel, dict) else None
        if not isinstance(form, dict) or not isinstance(form.get("fields"), list):
            raise ModuleError(
                f"Module « {module} » : le panneau « {ref} » ne décrit pas ses champs ; y ajouter un champ "
                "masquerait tous les autres. Décrire d'abord les champs de cet écran."
            )
        return form["fields"]

    @staticmethod
    def _locate_in_fields(fields: list, predicate) -> Optional[tuple[list, int]]:
        for index, item in enumerate(fields):
            if isinstance(item, dict) and predicate(item):
                return fields, index
            if isinstance(item, dict) and isinstance(item.get("children"), list):
                found = UiAssembler._locate_in_fields(item["children"], predicate)
                if found:
                    return found
        return None

    def _field_slot(self, fields: list, module: str, ref: str, *, field: Optional[str] = None, group: Optional[str] = None):
        if field is not None:
            found = self._locate_in_fields(fields, lambda item: item.get("key") == field)
            what = f"le champ « {field} »"
        else:
            found = self._locate_in_fields(fields, lambda item: item.get("type") in LAYOUT_TYPES and item.get("id") == group)
            what = f"l'onglet ou le groupe « {group} »"
        if not found:
            raise ModuleError(f"Module « {module} » : {what} est introuvable dans le panneau « {ref} ».")
        return found

    # -- application ------------------------------------------------------------------------
    def apply(self, op: dict, module: str) -> None:
        actions = [key for key in ("insert", "attributes", "replace", "move", "remove") if key in op]
        if len(actions) != 1:
            raise ModuleError(f"Module « {module} » : une opération fait exactement une action (insert, attributes, replace, move, remove) : {op}.")
        action = actions[0]
        field_targeting = "panel" in op and "path" not in op and any(k in op for k in ("field", "before_field", "after_field", "into"))
        if field_targeting:
            self._apply_on_fields(op, module, action)
            return
        # Cibles traitées de la dernière à la première (ordre du document) : retirer, déplacer ou
        # insérer dans une liste décale les éléments qui suivent, jamais ceux qui précèdent — ainsi
        # les chemins des cibles restantes restent valables.
        targets = self._resolve(op, module)
        for parts in sorted(targets, key=_path_sort_key, reverse=True):
            self._apply_on_element(parts, op, module, action)

    def _apply_on_fields(self, op: dict, module: str, action: str) -> None:
        (parts,) = self._resolve({k: v for k, v in op.items() if k == "panel"}, module)
        panel = _get(self.root, parts)
        ref = op["panel"]
        fields = self._form_fields(panel, module, ref)
        if action == "insert":
            items = op["insert"] if isinstance(op["insert"], list) else [op["insert"]]
            items = _normalize_fields(copy.deepcopy(items))
            if "before_field" in op or "after_field" in op:
                anchor = op.get("before_field") or op.get("after_field")
                container, index = self._field_slot(fields, module, ref, field=anchor)
                position = index if "before_field" in op else index + 1
            elif "into" in op:
                container, index = self._field_slot(fields, module, ref, group=op["into"])
                container = container[index].setdefault("children", [])
                position = self._position(container, op, module)
            elif "field" in op:
                raise ModuleError(f"Module « {module} » : insert dans un panneau se place avec before_field, after_field ou into.")
            else:
                container, position = fields, len(fields)
            container[position:position] = items
            return
        if "field" in op:
            container, index = self._field_slot(fields, module, ref, field=op["field"])
        elif "into" in op:
            container, index = self._field_slot(fields, module, ref, group=op["into"])
        else:
            raise ModuleError(f"Module « {module} » : {action} sur un champ demande « field » (ou « into » pour un groupe).")
        node = container[index]
        if action == "attributes":
            self._set_attributes(node, op["attributes"], module)
        elif action == "remove":
            del container[index]
        elif action == "replace":
            new = _normalize_fields([copy.deepcopy(op["replace"])])[0]
            if "key" in node:
                new["key"] = node["key"]
            if "id" in node:
                new["id"] = node["id"]
            container[index] = new
        elif action == "move":
            spec = op["move"]
            item = container.pop(index)
            if "before_field" in spec or "after_field" in spec:
                anchor = spec.get("before_field") or spec.get("after_field")
                target, position = self._field_slot(fields, module, ref, field=anchor)
                position = position if "before_field" in spec else position + 1
            elif "into" in spec:
                group_container, group_index = self._field_slot(fields, module, ref, group=spec["into"])
                target = group_container[group_index].setdefault("children", [])
                position = len(target)
            else:
                raise ModuleError(f"Module « {module} » : move d'un champ demande before_field, after_field ou into.")
            target.insert(position, item)

    @staticmethod
    def _set_attributes(node: dict, attributes: dict, module: str) -> None:
        forbidden = CONTENT_KEYS & set(attributes)
        if forbidden:
            raise ModuleError(f"Module « {module} » : attributes ne modifie pas les contenus ({', '.join(sorted(forbidden))}) ; utiliser insert, remove ou replace.")
        for key, value in attributes.items():
            if value is None:
                node.pop(key, None)
            else:
                node[key] = copy.deepcopy(value)
        node.pop(SHORT_KEY, None)

    def _collection_of(self, node: Any, parts: tuple, op: dict, module: str) -> tuple[Any, str]:
        """La collection où insérer, et sa nature : menu, panels, fields, columns ou raw."""
        name = op.get("collection")
        if isinstance(node, list):
            return node, ("menu" if not parts else "raw")
        if name == "columns":
            config = node.get("listConfig")
            if _only_removed_columns(op.get("insert")) and (not isinstance(config, dict) or config.get("columns") is None):
                # Retirer une colonne (`hidden: true`) ne fait pas des colonnes une liste blanche
                # (GenericList.vue, ColumnConfig.hidden) : la liste garde toutes les autres.
                return node.setdefault("listConfig", {}).setdefault("columns", {}), "columns"
            if not isinstance(config, dict) or not isinstance(config.get("columns"), dict):
                raise ModuleError(f"Module « {module} » : la liste visée ne décrit pas ses colonnes ; y ajouter une colonne masquerait toutes les autres.")
            return config["columns"], "columns"
        if name == "panels":
            return node.setdefault("panels", []), "panels"
        if name == "tiles":
            return node.setdefault("tiles", []), "tiles"
        if name == "fields" or (name is None and isinstance(node.get("formConfig"), dict)):
            return self._form_fields(node, module, op.get("panel", "?")), "fields"
        if name in (None, "children"):
            return node.setdefault("children", []), ("menu" if MODULE_KEY in node else "raw")
        return node.setdefault(name, []), "raw"

    def _apply_on_element(self, parts: tuple, op: dict, module: str, action: str) -> None:
        node = _get(self.root, parts)
        if action == "insert" and isinstance(node, list) and parts and parts[-1] == "columns" and op.get("collection") is None:
            # Colonnes d'un widget relationnel visées par un chemin (`…widgetParams.columns`, liste
            # de `{"key": …}`, utils/relationColumns.ts) : insertion à la place de l'ancre
            # `before` / `after` (sa `key`), en fin de liste sans ancre. Seules les listes nommées
            # `columns` : les autres (écrans, champs, menus) passent par _collection_of, qui
            # prépare chaque élément inséré.
            items = op["insert"] if isinstance(op["insert"], list) else [op["insert"]]
            position = self._position(node, op, module)
            node[position:position] = copy.deepcopy(items)
            return
        if action == "insert" and isinstance(node, dict) and op.get("collection") is None and isinstance(op["insert"], dict) \
                and "formConfig" not in node and "panels" not in node and "children" not in node:
            # Collection d'objets visée directement par un chemin (ex. les colonnes d'une liste
            # intégrée à un champ : `…widgetParams.listConfig.columns`).
            self._insert_into_dict(node, op, module)
            return
        if action == "insert":
            collection, kind = self._collection_of(node, parts, op, module)
            if kind == "columns":
                self._insert_into_dict(collection, op, module)
                return
            items = op["insert"] if isinstance(op["insert"], list) else [op["insert"]]
            if kind == "panels":
                items = [_prepare_panel(item, module) for item in items]
            elif kind == "fields":
                items = _normalize_fields(copy.deepcopy(items))
            elif kind == "tiles":
                items = _prepare_tiles(items, module)
            elif kind == "menu":
                items = [_prepare_new(item, module) for item in items]
            else:
                items = copy.deepcopy(items)
            position = self._position(collection, op, module)
            collection[position:position] = items
            return
        if action == "attributes":
            if not isinstance(node, dict):
                raise ModuleError(f"Module « {module} » : attributes vise un objet, pas {type(node).__name__}.")
            self._set_attributes(node, op["attributes"], module)
            return
        if not parts:
            raise ModuleError(f"Module « {module} » : {action} ne s'applique pas à la racine.")
        parent = _get(self.root, parts[:-1])
        key = parts[-1]
        if action == "remove":
            if isinstance(node, dict):
                self._record_removed(node, module)
            del parent[key]
        elif action == "replace":
            new = copy.deepcopy(op["replace"])
            if isinstance(node, dict) and isinstance(new, dict):
                if MODULE_KEY in node:
                    owner = node[MODULE_KEY]
                    new = _prepare_panel(new, owner) if parts[-2:-1] == ("panels",) else _prepare_new(new, owner)
                    new[MODULE_KEY] = owner
                if "id" in node:
                    new["id"] = node["id"]
            parent[key] = new
        elif action == "move":
            self._move(parts, op["move"], module)

    def _record_removed(self, node: dict, module: str) -> None:
        if MODULE_KEY in node and "id" in node:
            self.removed[(node[MODULE_KEY], node["id"])] = module
        for child in node.get("children", []) or []:
            if isinstance(child, dict):
                self._record_removed(child, module)
        for panel in node.get("panels", []) or []:
            if isinstance(panel, dict):
                self._record_removed(panel, module)  # un conteneur descend dans ses panneaux

    @staticmethod
    def _position(collection: list, op: dict, module: str) -> int:
        anchor_key = "before" if "before" in op else "after" if "after" in op else None
        if anchor_key is None:
            return len(collection)
        anchor = op[anchor_key]
        # Une liste d'ancres = repli : la première présente (l'élément d'un module facultatif peut
        # manquer) ; si aucune ne l'est, en fin (after) ou en tête (before) de la collection.
        candidates = anchor if isinstance(anchor, list) else [anchor]
        for candidate in candidates:
            for index, item in enumerate(collection):
                if isinstance(item, dict) and (item.get("id") == candidate or item.get("key") == candidate):
                    return index if anchor_key == "before" else index + 1
        if isinstance(anchor, list):
            return len(collection) if anchor_key == "after" else 0
        raise ModuleError(f"Module « {module} » : élément « {anchor} » introuvable pour placer l'insertion ({anchor_key}).")

    @staticmethod
    def _insert_into_dict(collection: dict, op: dict, module: str) -> None:
        new_items = op["insert"]
        if not isinstance(new_items, dict):
            raise ModuleError(f"Module « {module} » : insert dans une collection d'objets (columns) attend un objet.")
        duplicates = set(new_items) & set(collection)
        if duplicates:
            raise ModuleError(f"Module « {module} » : colonne(s) déjà présente(s) : {', '.join(sorted(duplicates))}.")
        items = list(collection.items())
        anchor_key = "before" if "before" in op else "after" if "after" in op else None
        if anchor_key is None:
            position = len(items)
        else:
            keys = [k for k, _ in items]
            if op[anchor_key] not in keys:
                raise ModuleError(f"Module « {module} » : colonne « {op[anchor_key]} » introuvable ({anchor_key}).")
            position = keys.index(op[anchor_key]) + (0 if anchor_key == "before" else 1)
        items[position:position] = [(k, copy.deepcopy(v)) for k, v in new_items.items()]
        collection.clear()
        collection.update(items)

    def _move(self, parts: tuple, spec: dict, module: str) -> None:
        parent = _get(self.root, parts[:-1])
        if not isinstance(parent, list):
            raise ModuleError(f"Module « {module} » : move vise un élément de liste.")
        node = parent[parts[-1]]
        if "into" in spec:
            (target_parts,) = self._resolve({"menu": spec["into"]}, module)
            target_node = _get(self.root, target_parts)
            target = target_node.setdefault("children", [])
        else:
            target = parent
        del parent[parts[-1]]
        position = self._position(target, spec, module)
        target.insert(position, node)

    @staticmethod
    def _sort_by_sequence(items: list, kind: str, where: str) -> None:
        """Range `items` par `sequence` si tous en portent une ; aucun : ordre inchangé ; mélange : erreur."""
        elements = [item for item in items if isinstance(item, dict)]
        sequenced = [item for item in elements if "sequence" in item]
        if not sequenced:
            return
        missing = [item for item in elements if "sequence" not in item]
        if missing:
            names = ", ".join(f"« {item.get('id')} » ({item.get(MODULE_KEY)})" for item in missing)
            raise ModuleError(
                f"ui.json : {where}, les {kind} portent une « sequence », sauf {names} : "
                "soit tous en ont une, soit aucun."
            )
        for item in sequenced:
            value = item["sequence"]
            if not isinstance(value, int) or isinstance(value, bool):
                raise ModuleError(
                    f"ui.json : la « sequence » de « {item.get('id')} » ({item.get(MODULE_KEY)}) "
                    f"est un entier, pas {value!r}."
                )
        items.sort(key=lambda item: item["sequence"])

    def order(self) -> None:
        """Range par `sequence` les menus voisins et les tuiles d'un tableau de bord (voir la docstring du module)."""
        def walk(nodes: list, parent_label: Optional[str]) -> None:
            self._sort_by_sequence(nodes, "menus voisins", f"sous « {parent_label} »")
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                if isinstance(node.get("children"), list):
                    walk(node["children"], node.get("id"))
                for panel in iter_panels(node.get("panels")):
                    if isinstance(panel.get("tiles"), list):
                        self._sort_by_sequence(panel["tiles"], "tuiles", f"dans le panneau « {panel.get('id')} »")
        walk(self.root, "racine")

    def validate(self) -> None:
        # Un menu sans `id` est possible (il n'est alors visé par aucune extension) : `None` en clé.
        def walk(nodes: list, parent_label: Optional[str]) -> None:
            seen: dict[Optional[str], Optional[str]] = {}
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                ident = node.get("id")
                if ident in seen:
                    raise ModuleError(
                        f"ui.json : deux menus voisins portent l'id « {ident} » sous « {parent_label} » "
                        f"(modules « {seen[ident]} » et « {node.get(MODULE_KEY)} »)."
                    )
                seen[ident] = node.get(MODULE_KEY)
                if isinstance(node.get("children"), list):
                    walk(node["children"], ident)
                for panel in iter_panels(node.get("panels")):
                    if isinstance(panel.get("tiles"), list):
                        check_tiles(panel)

        def check_tiles(panel: dict) -> None:
            seen: dict[str, str] = {}
            for tile in panel["tiles"]:
                ident = tile.get("id")
                if ident in seen:
                    raise ModuleError(
                        f"ui.json : deux tuiles du panneau « {panel.get('id')} » portent l'id « {ident} » "
                        f"(modules « {seen[ident]} » et « {tile.get(MODULE_KEY)} »)."
                    )
                seen[ident] = tile.get(MODULE_KEY)
        walk(self.root, "racine")
        self.validate_schema()

    def validate_schema(self) -> None:
        """Schéma des écrans (audit GEN-4, ui_schema.py) : toute clé inconnue, faute de frappe ou
        valeur du mauvais type de l'arbre assemblé empêche le démarrage, avec le chemin de
        l'élément, le module qui l'a déclaré et les clés permises."""
        from backend.app.core.modules.ui_schema import validate_ui_tree

        errors = validate_ui_tree(self.root)
        if errors:
            more = f"\n(et {len(errors) - 10} autres erreurs)" if len(errors) > 10 else ""
            raise UiSchemaError("\n".join(errors[:10]) + more)


def assemble(modules: list[tuple[str, list]]) -> list:
    """`modules` : [(nom du module, opérations de son ui.json)], dans l'ordre des dépendances."""
    from backend.app.core.modules.ui_schema import validate_operation

    assembler = UiAssembler()
    for module, operations in modules:
        if not isinstance(operations, list):
            raise ModuleError(f"Module « {module} » : ui.json doit être une liste d'opérations.")
        for op in operations:
            if not isinstance(op, dict):
                raise ModuleError(f"Module « {module} » : opération invalide dans ui.json : {op!r}.")
            errors = validate_operation(op, module)
            if errors:
                raise ModuleError("\n".join(errors))
            assembler.apply(op, module)
    assembler.order()
    try:
        assembler.validate()
    except UiSchemaError as error:
        raise UiSchemaError(f"{error}{_culprit(modules)}") from None
    return assembler.root


def _culprit(modules: list[tuple[str, list]]) -> str:
    """Module dont les opérations ont introduit l'erreur de schéma : le chemin d'une erreur nomme le
    module qui a créé le menu ou le panneau, pas forcément celui qui y a ajouté la clé fautive.
    Réassemble module par module (seulement en cas d'échec) jusqu'à la première erreur."""
    from backend.app.core.modules.ui_schema import validate_ui_tree

    assembler = UiAssembler()
    for module, operations in modules:
        for op in operations:
            assembler.apply(op, module)
        if validate_ui_tree(assembler.root):
            return f"\n(erreur introduite par le ui.json du module « {module} »)"
    return ""


_ASSEMBLED: dict = {}


def assembled_ui(inactive: frozenset = frozenset()) -> list:
    """
    Arbre des écrans, assemblé une fois par ensemble de modules désactivés (texte français, jamais
    modifié ensuite). Un module désactivé dans une base (lot 10, voir activation.py) n'y applique
    aucune opération : ni ses menus, ni ses écrans, ni ce qu'il ajoute aux écrans des autres.
    """
    tree = _ASSEMBLED.get(inactive)
    if tree is None:
        from backend.app.core.modules import loaded_modules

        modules = []
        for manifest in loaded_modules():
            if manifest.name in inactive:
                continue
            path = manifest.path / "ui.json"
            if path.is_file():
                try:
                    operations = json.loads(path.read_text(encoding="utf-8"))
                except ValueError as error:
                    raise ModuleError(f"Module « {manifest.name} » : ui.json illisible ({error}).") from error
                modules.append((manifest.name, operations))
        tree = _ASSEMBLED[inactive] = assemble(modules)
    return tree


def menus_for_output(tree: list) -> list:
    return clean_for_output(tree)
