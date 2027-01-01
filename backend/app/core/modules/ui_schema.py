"""
Schéma des `ui.json` (audit d'architecture GEN-4, architecture.md § 28.R).

Une seule définition des clés d'un écran : ces modèles Pydantic. Ils servent trois fois :

1. **à l'assemblage** : `UiAssembler.validate()` (ui.py) vérifie l'arbre assemblé de tous les modules
   avec `validate_ui_tree` ; une clé inconnue, une faute de frappe ou une valeur du mauvais type
   empêche le démarrage, avec le module, le chemin de l'élément et la clé en cause (« vouliez-vous
   dire … ? ») ;
2. **pour les éditeurs** : `ui.schema.json`, à côté de ce fichier, est le JSON Schema qu'ils
   produisent (`python -m backend.app.core.modules.ui_schema`, ou `npm run api:types` qui le
   régénère avec les types de l'API) ; un test vérifie qu'il est à jour ;
3. **pour l'interface** : les types TypeScript des écrans (`frontend/src/types/ui.generated.ts`)
   sont générés depuis ce JSON Schema par `openapi-typescript`, et repris sous leurs noms par
   `frontend/src/types/ui.ts` — aucune troisième définition écrite à la main.

Le `ui.json` d'un module est une liste d'**opérations** (`UiOperation`, ui.py) ; ce qu'elles insèrent
ou modifient est vérifié une fois l'arbre assemblé (`UiTree` : les menus de premier niveau), où
chaque fragment a trouvé sa place et donc son type.

**Libellés : un seul nom, `label`** (décision du 2026-12-30). Odoo écrit `string` dans ses vues ; ici
le modèle déclare déjà ses libellés par `info={"label": …}`, le schéma de l'API les publie sous
`label`, les colonnes des widgets relationnels et les tuiles aussi. `label` sert donc partout : titre
d'un groupe, d'un onglet ou d'un séparateur, surcharge du libellé d'un champ (`null` : aucun
libellé), d'une colonne ou d'une dimension d'un tableau croisé. Les anciennes clés `string` et
`overrideLabel` sont refusées avec un message qui donne la nouvelle. `title` reste le titre d'un
menu, d'un panneau ou d'une tuile.
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    RootModel,
    Tag,
    ValidationError,
    WithJsonSchema,
    model_validator,
)
from pydantic.json_schema import GenerateJsonSchema, JsonSchemaValue, models_json_schema
from typing_extensions import Annotated

SCHEMA_PATH = Path(__file__).with_name("ui.schema.json")

# Clés retirées (synonymes supprimés, GEN-4) : la clé qui les remplace, citée par le message d'erreur.
RENAMED_KEYS = {"string": "label", "overrideLabel": "label"}

# Domaine de recherche à la façon d'Odoo (`[["state", "=", "past"]]`, utils/domain.ts) : une liste, en
# notation préfixée, de conditions `[champ, opérateur, valeur]` et de connecteurs `&`, `|`, `!`.
DomainOperator = Literal["=", "!=", ">", "<", ">=", "<=", "in", "not in", "like", "ilike", "any"]
DomainTerm = Union[Literal["&", "|", "!"], Tuple[str, DomainOperator, Any]]


class Domain(RootModel[List[DomainTerm]]):
    """Domaine de recherche (notation préfixée d'Odoo), évalué par utils/domain.ts et par le serveur."""


class Condition(RootModel[Union[bool, Domain]]):
    """Condition d'interface (architecture.md § 5.F) : un booléen, ou un domaine sur l'enregistrement."""


# Surcharge d'un libellé : un texte, ou `null` pour n'afficher aucun libellé (le widget prend la
# place). Seule clé où `null` a un sens : ailleurs, une clé facultative s'omet.
NullableLabel = Annotated[Optional[str], WithJsonSchema({"type": ["string", "null"]})]


class UiModel(BaseModel):
    """Base des éléments d'un `ui.json` : toute clé non déclarée est une erreur."""

    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------------------------------------
# Listes
# ------------------------------------------------------------------------------------------------

class PredefinedFilter(UiModel):
    """Filtre prédéfini du widget « Filtrer » (`listConfig.predefinedFilters`)."""

    name: str
    domain: Domain
    # Groupe, comme les séparateurs de filtres d'Odoo : les filtres cochés d'un même groupe se
    # combinent en OU, les groupes entre eux en ET. Sans groupe : le groupe commun, avec les filtres
    # personnalisés enregistrés (comportement d'avant).
    group: Optional[str] = None


class ColumnConfig(UiModel):
    """Réglage d'une colonne d'une liste (`listConfig.columns.<champ>`, GenericList)."""

    visibleByDefault: Optional[bool] = None
    # Retire la colonne de ce panneau, sélecteur compris, sans faire des colonnes une liste blanche.
    hidden: Optional[bool] = None
    label: Optional[str] = Field(None, description="Libellé de la colonne, à la place de celui du modèle.")
    readOnly: Optional[Condition] = None
    required: Optional[bool] = None
    help: Optional[str] = None
    width: Optional[float] = Field(None, description="Largeur en pixels.")
    hideTotal: Optional[bool] = None
    aggregator: Optional[Literal["sum", "avg"]] = None
    sortable: Optional[bool] = None
    filterable: Optional[bool] = None
    # Relation possédée : réglages de la fenêtre de liste ouverte sur les lignes enfants.
    listConfig: Optional["ListConfig"] = None


class RowAction(UiModel):
    """Bouton sur chaque ligne d'une liste (`listConfig.rowActions`) : appelle la méthode `method`
    du modèle, **ou** ouvre l'enregistrement de la ligne (`open` : `new` en fenêtre, `current` sur
    l'écran de la ressource, comme `open_form_view` et le `target` des actions d'Odoo ; architecture.md
    § « Actions par ligne des listes ») ; `domain` : la ligne doit le satisfaire ; `confirm` :
    question posée avant l'appel."""

    id: str
    label: str
    method: Optional[str] = None
    open: Optional[Literal["new", "current"]] = None
    icon: Optional[str] = None
    domain: Optional[Domain] = None
    confirm: Optional[str] = None

    @model_validator(mode="after")
    def _method_or_open(self) -> RowAction:
        if (self.method is None) == (self.open is None):
            raise ValueError("une action par ligne porte soit « method », soit « open », jamais les deux ni aucun")
        return self


class ListConfig(UiModel):
    """Réglages d'une liste générique (panneau `GenericList`, liste intégrée, fenêtre de liste)."""

    columns: Optional[Dict[str, ColumnConfig]] = None
    editableInline: Optional[bool] = None
    allowMultiSelect: Optional[bool] = None
    disableAdd: Optional[bool] = None
    disableDelete: Optional[bool] = None
    disableEditModal: Optional[bool] = None
    disableDuplicate: Optional[bool] = None
    addLabel: Optional[str] = Field(None, description="Texte du bouton d'ajout.")
    defaultOrder: Optional[str] = Field(None, description="Ordre des lignes, comme `default_order` d'Odoo.")
    decorations: Optional[Dict[str, Condition]] = Field(
        None, description="Décorations de ligne (`decoration-*` d'Odoo) : classe (muted, danger…) → condition sur la ligne.")
    selectAllLine: Optional[bool] = Field(None, description="Toutes les lignes sélectionnées au premier chargement.")
    autoSelectSingle: Optional[bool] = Field(
        None, description="false : ne pas sélectionner d'office l'unique ligne d'une liste principale qui pilote un détail ou une fiche (architecture.md § 15.E).")
    showColumnTotals: Optional[bool] = Field(None, description="Ligne de total en pied de tableau.")
    columnGroups: Optional[Dict[str, List[str]]] = Field(
        None, description="Sur-en-têtes : par colonne, ses libellés du plus englobant au plus précis.")
    frozenColumns: Optional[int] = Field(None, description="Nombre de premières colonnes figées à gauche.")
    groupBy: Optional[List[str]] = Field(None, description="Regroupement initial : `champ` ou `champ:granularité`.")
    autoExpandLevel: Optional[int] = Field(None, description="Profondeur de regroupement dépliée au chargement.")
    autoExpandMaxGroups: Optional[int] = Field(
        None, ge=0, description="Garde-fou de `autoExpandLevel` : au-delà de ce nombre de groupes affichés ensemble "
        "(la page de groupes, ou les sous-groupes d'un groupe), aucun n'est déplié d'office (50 par défaut).")
    showGroupByWidget: Optional[bool] = None
    showFilterWidget: Optional[bool] = None
    predefinedFilters: Optional[List[PredefinedFilter]] = None
    rowActions: Optional[List[RowAction]] = None
    disablePagination: Optional[bool] = Field(
        None, description="`true` : toutes les lignes, sans barre de pagination (une liste servie par le serveur lit toutes les pages).")
    immediateInlineUpdate: Optional[bool] = Field(
        None, description="Annonce chaque changement de cellule aussitôt (liste en mémoire), sans attendre la sortie de la ligne.")
    treeBy: Optional[str] = Field(None, description="Champ many2one auto-référent de la vue arbre.")
    # Liste détail (`role: "detail"`) : champ du maître qui la filtre, et champ de la liste détail
    # qui reçoit l'identifiant du maître (composables/useListFormScreen.ts).
    filterFromMasterField: Optional[str] = None
    filterByField: Optional[str] = None
    filters: Optional[Dict[str, Any]] = Field(None, description="Filtres d'égalité de la route de liste (`{champ: valeur}`).")


# ------------------------------------------------------------------------------------------------
# Champs et mise en page d'une fiche
# ------------------------------------------------------------------------------------------------

class DynamicOptionsFilter(UiModel):
    """Choix d'une relation filtrés par un champ frère (architecture.md § 15.R)."""

    sourceField: str
    filterQueryParam: str
    recordIdQueryParam: Optional[str] = None


class RelationColumn(UiModel):
    """Colonne d'un widget relationnel (`widgetParams.columns`, utils/relationColumns.ts)."""

    key: str
    label: Optional[str] = None
    optional: Optional[Literal["show", "hide"]] = None
    width: Optional[float] = None
    readOnly: Optional[Condition] = None
    widget: Optional[str] = None
    aggregator: Optional[Literal["sum", "avg"]] = None
    domain: Optional[Domain] = None
    context: Optional[Dict[str, Any]] = None
    invisibleExpr: Optional[Condition] = None
    # Propriétés du champ surchargées par la colonne (OwnedRelationField.vue, Many2ManyOrderedList.vue).
    type: Optional[str] = None
    resource: Optional[str] = None
    emptyText: Optional[str] = Field(None, description="Ce qu'une valeur vide veut dire (« Toutes »).")


class WidgetParams(UiModel):
    """Options d'un widget (`widgetParams`) ; chaque widget lit celles qui le concernent."""

    columns: Optional[List[RelationColumn]] = None
    listConfig: Optional[ListConfig] = None
    domain: Optional[Domain] = None
    context: Optional[Dict[str, Any]] = None
    decorations: Optional[Dict[str, Condition]] = None
    defaultOrder: Optional[str] = None
    createText: Optional[str] = None
    create: Optional[Condition] = None
    edit: Optional[Condition] = None
    delete: Optional[Condition] = None
    openScreen: Optional[str] = Field(None, description="Écran (id d'une feuille du menu) ouvert par le widget.")
    openTarget: Optional[str] = None
    avatarField: Optional[str] = None
    photoWidth: Optional[float] = None
    photoRatio: Optional[float] = None
    minField: Optional[str] = None
    maxField: Optional[str] = None
    includeEmpty: Optional[bool] = None
    countLabel: Optional[str] = None
    crossRowExclusiveColumn: Optional[str] = None
    crossRowMaxRowsByMode: Optional[Dict[str, int]] = None
    emptyText: Optional[str] = Field(None, description="Texte affiché quand le widget n'a aucun choix à proposer (boutons radio).")
    optionColumns: Optional[int] = Field(None, description="Nombre de colonnes des choix (boutons radio en cartes).")


# Nature d'un nœud de mise en page ; tout autre `type` posé sur un objet qui porte une `key` est le
# type du widget d'un champ (formLayout.ts::LAYOUT_NODE_TYPES).
LAYOUT_TYPES = ("group", "page", "notebook", "separator", "newline", "alert")


class FieldRef(UiModel):
    """Champ placé dans une fiche (`{"key": …}`, ou son nom seul) et ce que l'écran en surcharge."""

    key: str
    type: Optional[str] = Field(None, description="`field`, ou le type du widget (champ d'assistant).")
    label: NullableLabel = Field(None, description="Libellé à la place de celui du modèle ; `null` : aucun libellé.")
    help: Optional[str] = None
    readOnly: Optional[Condition] = None
    required: Optional[Condition] = None
    invisible: Optional[Condition] = None
    # Formes anciennes de `readOnly` / `required` / `invisible` (une condition), encore lues.
    readOnlyExpr: Optional[Condition] = None
    requiredExpr: Optional[Condition] = None
    invisibleExpr: Optional[Condition] = None
    widget: Optional[str] = None
    widgetParams: Optional[WidgetParams] = None
    labelInline: Optional[bool] = None
    fullWidth: Optional[bool] = None
    dynamicOptionsFilter: Optional[DynamicOptionsFilter] = None


class LayoutNode(UiModel):
    """Groupe, onglet, carnet d'onglets, séparateur ou saut de ligne d'une fiche (comme Odoo)."""

    type: Literal["group", "page", "notebook", "separator", "newline", "alert"]
    id: Optional[str] = Field(None, description="Identifiant visé par les autres modules (`into`), retiré à la sortie.")
    label: Optional[str] = Field(None, description="Titre du groupe, de l'onglet ou du séparateur.")
    col: Optional[int] = None
    span: Optional[int] = None
    highlightActive: Optional[bool] = None
    foldable: Optional[bool] = None
    folded: Optional[bool] = None
    summary: Optional[str] = None
    children: Optional[List["FormElement"]] = None
    # Bandeau (`"type": "alert"`) : texte `label`, gravité, masqué tant que `invisible` est vrai.
    severity: Optional[Literal["info", "warning", "danger"]] = None
    invisible: Optional[Condition] = None


class GridConfig(UiModel):
    """Réglages d'une grille d'emploi du temps affichée dans un panneau."""

    hideSelectors: Optional[bool] = None
    hideWeekSelector: Optional[bool] = None
    hidePeriodSelector: Optional[bool] = None


class PanelElement(UiModel):
    """Panneau fourni par un module, affiché dans une fiche (`"type": "panel"`)."""

    type: Literal["panel"]
    id: Optional[str] = None
    component: str
    resourceKey: Optional[str] = None
    gridConfig: Optional[GridConfig] = None
    placeholderText: Optional[str] = None


def _form_element_tag(value: Any) -> str:
    if isinstance(value, str):
        return "short"
    if isinstance(value, dict):
        node_type = value.get("type")
        if node_type == "panel":
            return "panel"
        if node_type in LAYOUT_TYPES:
            return "layout"
    return "field"


FormElement = Annotated[
    Union[
        Annotated[str, Tag("short")],
        Annotated[FieldRef, Tag("field")],
        Annotated[LayoutNode, Tag("layout")],
        Annotated[PanelElement, Tag("panel")],
    ],
    Discriminator(_form_element_tag),
]


class FormConfig(UiModel):
    """Réglages d'une fiche générique (panneau `GenericForm`)."""

    fields: Optional[List[FormElement]] = Field(None, description="Mise en page : champs, groupes, onglets.")
    editableForm: Optional[bool] = None
    deletable: Optional[bool] = None
    duplicable: Optional[bool] = None
    autoOpenActionId: Optional[str] = None
    fixedFields: Optional[Dict[str, Any]] = Field(None, description="Valeurs imposées à un nouvel enregistrement de l'écran.")
    neutralValues: Optional[List[Any]] = None
    outline: Optional[bool] = None
    showModifiedBadges: Optional[bool] = None


# ------------------------------------------------------------------------------------------------
# Tableau croisé et tableau de bord
# ------------------------------------------------------------------------------------------------

class PivotDimension(UiModel):
    field: str
    explode: Optional[bool] = None
    label: Optional[str] = None


class PivotColumn(UiModel):
    key: str
    field: str
    agg: str
    label: Optional[str] = None


class PivotCell(UiModel):
    type: Literal["aggregate", "list"]
    field: str
    agg: Optional[str] = None
    detail: Optional[ListConfig] = Field(
        None, description="Cellule « liste » : fenêtre ouverte par le crayon, réglée comme une liste (colonnes, "
        "actions par ligne…). Titrée « ligne — colonne », sans ajout, suppression, barre de regroupement ni de "
        "filtre ; une case d'un seul enregistrement ouvre directement sa fiche (fenêtre large). Sans ce réglage, "
        "la fenêtre liste le champ de la cellule, modifiable.")


class PivotMatrix(UiModel):
    field: str
    cell: PivotCell
    groupBy: Optional[str] = Field(
        None, description="Champ de la ressource qui range les colonnes sous un en-tête commun (ex. le niveau "
        "d'un MEF), avec un sous-total par groupe ; chaque groupe se plie et se déplie.")
    groupsFolded: Optional[bool] = Field(None, description="Groupes de colonnes pliés au chargement (sous-total seul).")
    groupByChoices: Optional[List[str]] = Field(
        None, description="Regroupements proposés par le bouton « Regrouper les colonnes » (champs de la ressource), "
        "en plus d'« Aucun regroupement » ; `groupBy` est celui du chargement. Sans cette clé, pas de bouton.")
    orderBy: Optional[List[str]] = Field(
        None, description="Champs de la ressource qui ordonnent les colonnes, avant leur libellé ; un lien suit "
        "l'ordre déclaré de sa cible (ex. le niveau : 6EME avant TERMINALE).")


class PivotConfig(UiModel):
    """Réglages d'un tableau croisé (panneau `GenericPivot`)."""

    row: Union[PivotDimension, List[PivotDimension]]
    columns: Optional[List[PivotColumn]] = None
    matrix: PivotMatrix
    colorField: Optional[str] = None
    allowSelection: Optional[bool] = None
    selectionLabel: Optional[str] = None
    frozenColumns: Optional[int] = Field(
        None, ge=0, description="Nombre de premières colonnes figées à gauche (en-têtes de ligne puis mesures fixes).")
    showColumnTotals: Optional[bool] = Field(None, description="Ligne de total en pied de tableau.")
    domain: Optional[Domain] = Field(None, description="Filtre fixe, appliqué à toute lecture du tableau.")
    predefinedFilters: Optional[List[PredefinedFilter]] = Field(
        None, description="Filtres prédéfinis du bouton « Filtrer » (comme `listConfig.predefinedFilters`).")
    showFilterWidget: Optional[bool] = Field(
        None, description="false : pas de bouton « Filtrer » (ni filtres prédéfinis, ni filtres personnalisés).")
    showColumnPicker: Optional[bool] = Field(
        None, description="false : pas de bouton « Colonnes » (masquer des colonnes, colonnes et lignes vides).")
    hideEmptyColumns: Optional[bool] = Field(None, description="Colonnes vides masquées au chargement.")
    hideEmptyRows: Optional[bool] = Field(None, description="Lignes vides masquées au chargement.")


TileUnit = Literal["minutes", "hours", "count"]


class TileDetail(UiModel):
    label: str
    domain: Optional[Domain] = None
    totalDomain: Optional[Domain] = None


class TileSegment(UiModel):
    field: str
    label: str
    tone: Optional[str] = None


class TileOutside(UiModel):
    field: str
    label: str


class TileCenter(UiModel):
    label: Optional[str] = None


class TileCompare(UiModel):
    field: str
    label: str
    unit: Optional[TileUnit] = None
    resourceKey: str
    allowedField: str
    allowedUnit: Optional[TileUnit] = None
    allowedLabel: Optional[str] = None


class TileCategory(UiModel):
    value: Any
    label: str


class TileConfig(UiModel):
    """Tuile d'un tableau de bord (panneau `GenericDashboard`, architecture.md § 28.Q)."""

    id: str
    type: str = Field(..., description="`step`, `counter`, `donut` ou `stats`.")
    title: Optional[str] = None
    sequence: Optional[int] = None
    groups: Optional[List[str]] = Field(None, description="Balise de droits : groupes qui voient la tuile.")
    resourceKey: Optional[str] = None
    screen: Optional[str] = None
    badge: Optional[bool] = Field(
        None, description="false : le point à traiter ne compte pas dans le compteur du menu de son écran (il reste au tableau de bord, avec son lien).")
    domain: Optional[Domain] = None
    deferred: Optional[bool] = None
    step: Optional[str] = None
    severity: Optional[Literal["blocking", "error", "warning"]] = None
    startedDomain: Optional[Domain] = None
    detail: Optional[TileDetail] = None
    segments: Optional[List[TileSegment]] = None
    outside: Optional[TileOutside] = None
    center: Optional[TileCenter] = None
    unit: Optional[TileUnit] = None
    compare: Optional[TileCompare] = None
    field: Optional[str] = None
    weightField: Optional[str] = None
    groupBy: Optional[str] = None
    categories: Optional[List[TileCategory]] = None
    overDomain: Optional[Domain] = None
    populationLabel: Optional[str] = None
    singleRecordAction: Optional[str] = Field(
        None, description="Action du modèle ouverte directement sur la ligne, au clic, quand la tuile n'en compte qu'une.")


# ------------------------------------------------------------------------------------------------
# Panneaux et menus
# ------------------------------------------------------------------------------------------------

class PanelConfig(UiModel):
    """
    Panneau d'un écran : un composant du socle (liste, fiche…) ou d'un module — ou un **conteneur**
    (architecture.md § 15, « Panneaux imbriqués ») : sans composant, il porte sa propre disposition
    (`layout`) et ses propres panneaux (`panels`), pour poser par exemple une liste et une fiche côte
    à côte au-dessus d'un tableau. Les rôles (liste principale, détail, fiche) ne dépendent pas de
    la place d'un panneau : l'écran lit ses panneaux à plat.
    """

    id: str
    component: Optional[str] = None
    layout: Optional[Literal["VERTICAL", "HORIZONTAL"]] = None
    panels: Optional[List[PanelConfig]] = None
    resourceKey: Optional[str] = None
    width: Optional[str] = None
    height: Optional[str] = None
    title: Optional[str] = None
    role: Optional[Literal["detail"]] = None
    placeholderText: Optional[str] = None
    bare: Optional[bool] = None
    listConfig: Optional[ListConfig] = None
    formConfig: Optional[FormConfig] = None
    pivotConfig: Optional[PivotConfig] = None
    gridConfig: Optional[GridConfig] = None
    tiles: Optional[List[TileConfig]] = None
    # Fiche d'un enregistrement unique (`SingleRecordForm`) : son identifiant, et les ressources à
    # relire après l'enregistrement.
    recordId: Optional[int] = None
    invalidates: Optional[List[str]] = None

    @model_validator(mode="after")
    def _component_or_panels(self) -> PanelConfig:
        if (self.component is None) == (self.panels is None):
            raise ValueError("un panneau porte soit un « component », soit des « panels » (conteneur), jamais les deux ni aucun")
        if self.panels is not None and (self.resourceKey or self.listConfig or self.formConfig or self.role):
            raise ValueError("un conteneur (« panels ») ne porte ni ressource ni configuration de liste ou de fiche")
        if self.layout is not None and self.panels is None:
            raise ValueError("« layout » ne vaut que pour un conteneur (« panels »)")
        return self


class MenuAction(UiModel):
    """Feuille « action » : un clic ouvre l'assistant `actionId` de `resourceKey`."""

    resourceKey: str
    actionId: str
    autoOpenWhenEmpty: Optional[str] = Field(None, description="Ressource : tant qu'elle est vide, l'action s'ouvre d'elle-même.")


class MenuNode(UiModel):
    """Entrée du menu : une rubrique (`children`), un écran (`panels`) ou une action."""

    id: str
    title: str
    icon: Optional[str] = None
    backgroundColor: Optional[str] = None
    borderColor: Optional[Literal["teal", "slate", "violet", "raspberry"]] = Field(
        None, description="Teinte du module, sur une racine du menu : un nom de la palette contrôlée (tokens.css).")
    sequence: Optional[int] = None
    groups: Optional[List[str]] = Field(None, description="Balise de droits : groupes qui voient l'entrée.")
    guide: Optional[str] = Field(None, description="Page du guide en ligne (et ancre) qui traite cet écran.")
    guided: Optional[bool] = Field(None, description="Rubrique guidée : pastilles d'état et compteurs de ses étapes.")
    step: Optional[str] = Field(None, description="Étape du tableau de bord que suit ce sous-groupe d'une rubrique guidée.")
    wideScreenOnly: Optional[bool] = Field(None, description="Entrée masquée sur les écrans de moins de 640 px.")
    layout: Optional[Literal["VERTICAL", "HORIZONTAL"]] = Field(None, description="Panneaux côte à côte, ou empilés.")
    defaultFor: Optional[List[str]] = Field(
        None, description="Écran de référence de ces ressources (resourceKey) : celui qu'ouvrent « Ouvrir dans "
        "l'écran », le lien vers un enregistrement lié, une tuile ou l'assistant, et dont la fiche en fenêtre reprend "
        "la mise en page — l'action par défaut d'un modèle dans Odoo. Un seul écran par ressource.")
    children: Optional[List["MenuNode"]] = None
    panels: Optional[List[PanelConfig]] = None
    action: Optional[MenuAction] = Field(None, description="Feuille « action » : un clic ouvre un assistant, sans changer d'écran.")


class UiTree(BaseModel):
    """Arbre assemblé de tous les modules : les entrées de premier niveau du menu."""

    root: List[MenuNode]


# ------------------------------------------------------------------------------------------------
# Opérations d'un ui.json (ui.py)
# ------------------------------------------------------------------------------------------------

Anchor = Union[str, List[str]]


class UiMove(UiModel):
    into: Optional[str] = None
    before: Optional[Anchor] = None
    after: Optional[Anchor] = None
    before_field: Optional[str] = None
    after_field: Optional[str] = None


class UiOperation(UiModel):
    """Une opération d'un `ui.json` : où agir (`menu`, `panel`, `path`) et quoi faire (une action)."""

    menu: Optional[str] = None
    panel: Optional[str] = None
    path: Optional[str] = Field(None, description="JSONPath (RFC 9535).")
    multiple: Optional[bool] = None
    collection: Optional[Literal["children", "panels", "fields", "columns", "tiles"]] = None
    field: Optional[str] = None
    into: Optional[str] = None
    before: Optional[Anchor] = None
    after: Optional[Anchor] = None
    before_field: Optional[str] = None
    after_field: Optional[str] = None
    # L'action : le contenu est vérifié une fois l'arbre assemblé (`UiTree`).
    insert: Optional[Any] = None
    attributes: Optional[Dict[str, Any]] = None
    replace: Optional[Any] = None
    move: Optional[UiMove] = None
    remove: Optional[bool] = None


# Étiquettes de `FormElement` (chemins des erreurs de Pydantic, voir _model_at).
_TAGS: dict[str, type[BaseModel]] = {}

ListConfig.model_rebuild()
ColumnConfig.model_rebuild()
_TAGS.update(field=FieldRef, layout=LayoutNode, panel=PanelElement)
WidgetParams.model_rebuild()
LayoutNode.model_rebuild()
PanelConfig.model_rebuild()
MenuNode.model_rebuild()
UiTree.model_rebuild()

# Types publiés dans le JSON Schema (et donc dans les types TypeScript), sous ces noms.
PUBLISHED_MODELS = (
    UiOperation, MenuNode, MenuAction, PanelConfig, ListConfig, ColumnConfig, PredefinedFilter, FormConfig,
    FieldRef, LayoutNode, PanelElement, WidgetParams, RelationColumn, DynamicOptionsFilter, GridConfig, RowAction,
    PivotConfig, TileConfig, Condition,
)


# ------------------------------------------------------------------------------------------------
# Validation et messages
# ------------------------------------------------------------------------------------------------

def _strip(annotation: Any) -> Any:
    """Retire `Annotated` et `Optional` pour atteindre le type utile."""
    import typing

    while True:
        origin = typing.get_origin(annotation)
        if origin is Annotated:
            annotation = typing.get_args(annotation)[0]
            continue
        if origin is Union:
            args = [a for a in typing.get_args(annotation) if a is not type(None)]
            if len(args) == 1:
                annotation = args[0]
                continue
        return annotation


def _model_at(loc: tuple) -> Optional[type[BaseModel]]:
    """Modèle de l'objet désigné par `loc` (chemin d'une erreur de Pydantic, sans la clé fautive),
    pour lister les clés permises. Suit le chemin depuis la racine en lisant les annotations ; dans
    une union, Pydantic nomme la branche (étiquette de `FormElement`, nom du modèle ou `list[…]`)."""
    import typing

    current: Any = List[MenuNode]
    for part in loc:
        current = _strip(current)
        origin = typing.get_origin(current)
        if isinstance(current, type) and issubclass(current, BaseModel):
            field = current.model_fields.get(part) if isinstance(part, str) else None
            if field is None:
                return None
            current = field.annotation
        elif origin is list:
            current = typing.get_args(current)[0]
        elif origin is dict:
            current = typing.get_args(current)[1]
        elif origin is Union and isinstance(part, str):
            if part in _TAGS:
                current = _TAGS[part]
                continue
            members = typing.get_args(current)
            chosen = next((m for m in members if getattr(_strip(m), "__name__", None) == part
                           or (part.startswith("list[") and typing.get_origin(_strip(m)) is list)), None)
            if chosen is None:
                return None
            current = chosen
        else:
            return None
    current = _strip(current)
    return current if isinstance(current, type) and issubclass(current, BaseModel) else None


def _describe_path(tree: Any, loc: tuple) -> tuple[str, Optional[str]]:
    """Chemin lisible (ids des menus, panneaux, clés) et module de l'élément le plus proche."""
    from backend.app.core.modules.ui import MODULE_KEY

    parts: list[str] = []
    module = None
    node = tree
    for part in loc:
        if isinstance(part, str) and not (isinstance(node, dict) and part in node):
            continue  # branche d'une union nommée par Pydantic (`field`, `Domain`, `bool`…), pas un niveau du document
        try:
            node = node[part]
        except (KeyError, IndexError, TypeError):
            parts.append(str(part))
            continue
        if isinstance(node, dict):
            label = node.get("id") or node.get("key")
            module = node.get(MODULE_KEY, module)
            parts.append(f"{part}" if label is None else f"{part} « {label} »" if isinstance(part, str) else f"« {label} »")
        else:
            parts.append(f"[{part}]" if isinstance(part, int) else str(part))
    return " › ".join(parts), module


def ui_errors(error: ValidationError, tree: Any) -> list[str]:
    """Messages en français, un par élément fautif : où, quelle clé, et ce qui était attendu (les
    branches d'une union — booléen ou domaine… — sont réunies en un seul message)."""
    messages: list[str] = []
    expected: dict[str, list[str]] = {}
    for item in error.errors():
        loc = tuple(item["loc"])
        if loc and loc[0] == "root":
            loc = loc[1:]
        where, module = _describe_path(tree, loc[:-1] if item["type"] == "extra_forbidden" else loc)
        prefix = f"ui.json{f' (module « {module} »)' if module else ''}, {where or 'racine'} : "
        if item["type"] == "extra_forbidden":
            key = str(loc[-1])
            if key in RENAMED_KEYS:
                messages.append(f"{prefix}la clé « {key} » n'existe plus, écrire « {RENAMED_KEYS[key]} ».")
                continue
            model = _model_at(loc[:-1])
            allowed = sorted(model.model_fields) if model else []
            close = difflib.get_close_matches(key, allowed, n=1)
            hint = f" Vouliez-vous dire « {close[0]} » ?" if close else ""
            listing = f" Clés permises : {', '.join(allowed)}." if allowed else ""
            messages.append(f"{prefix}clé inconnue « {key} ».{hint}{listing}")
        else:
            value = item.get("input")
            shown = json.dumps(value, ensure_ascii=False)[:80] if not isinstance(value, (dict, list)) else type(value).__name__
            if prefix not in expected:
                expected[prefix] = []
                messages.append(prefix)
            expected[prefix].append(f"{item['msg']} (valeur : {shown})")
    return [f"{message}{' ; ou '.join(expected[message])}." if message in expected else message for message in messages]


def _without_internal_keys(node: Any) -> Any:
    """L'arbre tel que les modules l'ont écrit : sans les clés internes de l'assemblage
    (`__module__`, …), un champ resté en forme courte redevenu son nom."""
    from backend.app.core.modules.ui import SHORT_KEY

    if isinstance(node, list):
        return [_without_internal_keys(item) for item in node]
    if not isinstance(node, dict):
        return node
    if node.get(SHORT_KEY) and set(node) == {"key", SHORT_KEY}:
        return node["key"]
    return {key: _without_internal_keys(value) for key, value in node.items() if not (key.startswith("__") and key.endswith("__"))}


def validate_ui_tree(tree: list) -> list[str]:
    """Erreurs de l'arbre assemblé (liste vide : conforme)."""
    try:
        UiTree.model_validate({"root": _without_internal_keys(tree)})
    except ValidationError as error:
        return ui_errors(error, tree)
    return []


def validate_operation(operation: dict, module: str) -> list[str]:
    """Erreurs de l'enveloppe d'une opération (ses clés), avant de l'appliquer."""
    try:
        UiOperation.model_validate(operation)
    except ValidationError as error:
        messages = []
        for item in error.errors():
            key = str(item["loc"][0]) if item["loc"] else ""
            if item["type"] == "extra_forbidden":
                close = difflib.get_close_matches(key, sorted(UiOperation.model_fields), n=1)
                hint = f" Vouliez-vous dire « {close[0]} » ?" if close else ""
                messages.append(f"Module « {module} » : clé d'opération inconnue « {key} » dans ui.json.{hint}")
            else:
                messages.append(f"Module « {module} » : opération de ui.json, « {key} » : {item['msg']}.")
        return messages
    return []


# ------------------------------------------------------------------------------------------------
# JSON Schema publié
# ------------------------------------------------------------------------------------------------

class _UiJsonSchema(GenerateJsonSchema):
    """JSON Schema d'un document écrit à la main : une clé facultative s'omet (`null` n'y est pas
    proposé, sauf là où il a un sens : `NullableLabel`), et ni titre ni défaut générés."""

    def nullable_schema(self, schema: Any) -> JsonSchemaValue:
        return self.generate_inner(schema["schema"])

    def field_title_should_be_set(self, schema: Any) -> bool:
        return False

    def default_schema(self, schema: Any) -> JsonSchemaValue:
        result = super().default_schema(schema)
        if result.get("default") is None:
            result.pop("default", None)
        return result


def json_schema() -> dict:
    """JSON Schema des `ui.json` : un fichier est une liste d'opérations ; `$defs` décrit chaque
    élément de l'arbre assemblé (menus, panneaux, listes, fiches…), sous le nom de son modèle."""
    _, definitions = models_json_schema(
        [(model, "validation") for model in PUBLISHED_MODELS], ref_template="#/$defs/{model}",
        schema_generator=_UiJsonSchema,
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://skolastix.app/schemas/ui.schema.json",
        "title": "ui.json d'un module Skolastix",
        "description": (
            "Liste d'opérations (UiOperation). Ce qu'elles insèrent est vérifié dans l'arbre assemblé : "
            "MenuNode, PanelConfig, ListConfig, FormConfig… (backend/app/core/modules/ui_schema.py)."
        ),
        "type": "array",
        "items": {"$ref": "#/$defs/UiOperation"},
        "$defs": definitions["$defs"],
    }


def render_json_schema() -> str:
    return json.dumps(json_schema(), ensure_ascii=False, indent=2, sort_keys=False) + "\n"


if __name__ == "__main__":
    SCHEMA_PATH.write_text(render_json_schema(), encoding="utf-8")
    print(f"Écrit : {SCHEMA_PATH}")
