// Types des écrans (audit d'architecture GEN-4, architecture.md § 28.R) — une seule définition.
//
// - Ce qu'un `ui.json` déclare (menus, panneaux, listes, fiches, colonnes, tuiles…) : types GÉNÉRÉS
//   depuis le JSON Schema du serveur (ui.generated.ts ← backend/app/core/modules/ui.schema.json ←
//   ui_schema.py), validé au démarrage ; jamais redéclarés ici. `npm run api:types` les régénère.
// - Ce que l'interface en fait à l'exécution : la description d'un champ reçue par la fiche, la liste
//   et les widgets (`FieldDef`, schéma du modèle + surcharges de l'écran), et ce que le code ajoute
//   à une configuration (`ListConfig.decorationParent`).
//
// Libellés : une seule clé, `label` (`string` et `overrideLabel` n'existent plus) ; `title` reste le
// titre d'un menu, d'un panneau ou d'une tuile.
import type * as Ui from './ui.generated';
import type { UiCondition } from '../utils/fieldExpressions';

export type {
  MenuNode, MenuAction, PanelConfig, ColumnConfig, PredefinedFilter, RowAction, FormConfig, FieldRef, LayoutNode,
  PanelElement, WidgetParams, RelationColumn, DynamicOptionsFilter, GridConfig, PivotConfig, PivotDimension,
  PivotColumn, PivotCell, PivotMatrix, TileConfig, TileDetail, TileSegment, TileCategory, Domain, Condition,
} from './ui.generated';

/** Élément de la mise en page d'une fiche (`formConfig.fields`) : un nom de champ, une référence de
 *  champ, un groupe / onglet / séparateur, ou un panneau de module. */
export type FormElement = NonNullable<Ui.FormConfig['fields']>[number];

/** Réglages d'une liste : ceux du `ui.json`, et la fiche qui porte une liste intégrée (le `parent`
 *  des décorations, posé par le code, utils/relationColumns.ts). */
export type ListConfig = Ui.ListConfig & { decorationParent?: Record<string, unknown> };

/** Types de saisie et d'affichage d'un champ (registre des widgets, widgets/registry.ts). */
export type FieldType = 'text' | 'number' | 'boolean' | 'date' | 'select' | 'color' | 'duration' | 'multiselect'
  | 'html' | 'richtext' | 'json' | 'binary';

/**
 * Champ tel que la fiche (GenericForm), la liste (GenericList) et les widgets le reçoivent : le champ
 * publié par le modèle (schéma OpenAPI, composables/screenFields.ts), ou celui d'un assistant, avec ce
 * que l'écran surcharge. Une seule définition pour la fiche et la liste (anciens `FormField` et
 * `ListField`).
 */
export interface FieldDef {
  key: string;
  label: string;
  // info={"label": None} côté modèle (generic.py::_apply_label), ou `label: null` sur un champ
  // d'étape d'assistant : le champ ne porte AUCUN libellé dans la fiche, et son widget occupe la
  // colonne du label en plus de la sienne. À distinguer d'un libellé vide (`""`), qui réserve la place
  // sans rien écrire.
  labelHidden?: boolean;
  type: FieldType;
  required?: boolean;
  readOnly?: boolean;
  // Conditions déclaratives (booléen ou domaine, utils/fieldExpressions.ts) ; une chaîne est une
  // ancienne expression JavaScript, plus évaluée.
  requiredExpr?: UiCondition;
  readOnlyExpr?: UiCondition;
  invisibleExpr?: UiCondition;
  widget?: string;
  widgetParams?: Ui.WidgetParams;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: string;
  // Nombre : unité affichée à droite de la valeur (`unitLabel`) ; `unitFactor` : la valeur est
  // stockée dans une unité plus fine que celle affichée (secondes saisies en minutes : 60).
  unitLabel?: string;
  unitFactor?: number;
  // Texte long (colonne `Text`, generic.py) : zone sur plusieurs lignes, en fiche comme en cellule.
  multiline?: boolean;
  // Booléen : la case AVANT son libellé, sur toute la largeur, l'aide en clair dessous.
  labelInline?: boolean;
  fullWidth?: boolean;
  options?: Array<{ value: unknown; label: string }>;
  help?: string;
  resource?: string;
  // Relation 1-à-N « possédée » (generic.py::parentField).
  parentField?: string;
  // Column.nullable côté serveur : validation des requis, bouton « effacer ».
  nullable?: boolean;
  // Durée dont 0 minute est une valeur valide (DurationInput.vue).
  durationIncludeZero?: boolean;
  // info={"hidden": True} : champ de support, jamais un champ de fiche ni une colonne.
  hidden?: boolean;
  // Champ technique (audit, composables/screenFields.ts) : montré seulement si la vue le nomme.
  technical?: boolean;
  // Valeur d'un nouvel enregistrement (useFormState.ts::initializeModel).
  default?: unknown;
  // Choix filtrés par un champ frère (architecture.md § 15.R) — porté par un champ d'assistant.
  dynamicOptionsFilter?: Ui.DynamicOptionsFilter;
  // Capacités publiées par le modèle (generic.py::_publish_capabilities) : false seulement si le
  // serveur l'affirme.
  sortable?: boolean;
  filterable?: boolean;
  groupable?: boolean;
  // Agrégat publié (`sum`, `avg`…) : sous-total d'un groupe calculé par le serveur (`read_group`).
  aggregator?: string;
  hideTotal?: boolean;
  // Date-heure affichée comme texte (champs techniques) : regroupée par jour, semaine, mois…
  dateTime?: boolean;
}
