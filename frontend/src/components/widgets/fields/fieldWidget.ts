// Contrat des éditeurs de types simples (audit d'architecture GEN-3, architecture.md § 15.AW) : texte,
// nombre, date, booléen, liste de choix, choix multiple, couleur, durée, JSON, HTML, fichier, texte mis
// en forme. Un seul composant par type, pour la fiche (FormLayoutGrid) ET la cellule de liste
// (GenericListRow, `inline`) ; le registre (widgets/registry.ts) le choisit d'après le type du champ,
// comme il choisit le widget d'une relation.
//
// Contrat commun à tout widget du registre (modelValue, field, widgetParams, disabled, parentRecord,
// parentResource, emit `update:modelValue`), plus l'« état de saisie » que reçoivent les widgets
// inscrits avec `fieldState` (registre) :
// - `inline` : cellule de liste — rendu compact, valeur envoyée à la validation (`change`) et non à
//   chaque frappe ;
// - `required`, `placeholder` ;
// - édition groupée (fiche seulement) : `divergent` (les enregistrements n'ont pas la même valeur, et
//   l'utilisateur n'y a pas touché), `modified` (valeur changée par l'utilisateur) ;
// - `dynamicSource` : choix filtrés par un champ frère (LayoutElement.dynamicOptionsFilter) ;
// - `recordLabel` : nom de la ligne (vignette d'une photo en cellule) ;
// - accessibilité (RGAA 11.1, 11.10, 11.11, architecture.md § 31) : `inputId` / `labelId` /
//   `describedBy` / `invalid` posés par la fiche, `ariaLabel` quand aucun <label> ne nomme le champ
//   (cellule de liste, champ sans libellé).

import type { FieldDef } from '../../../types/ui';
import type { RelationOption } from '../../../composables/useRelationAutocomplete';
import type { RelationWidgetParams } from '../../../utils/relationColumns';

export interface DynamicSource {
  resource: string;
  filterQueryParam: string;
  filterValue: unknown;
  recordIdQueryParam?: string;
  recordId?: unknown;
}

/** Choix d'un champ (liste fixe ou relation) : valeur, libellé, et l'enregistrement lié lu avec lui. */
export type WidgetOption = RelationOption;

/**
 * Champ reçu par un widget : la description commune (`FieldDef`, types/ui.ts), parfois partielle
 * (écran qui pose le widget lui-même, colonne d'une liste en mémoire), et ce qu'une colonne de liste
 * intégrée y ajoute (domaine, contexte, fiche parente, utils/relationColumns.ts::ListPreviewColumn).
 */
export type WidgetField = Omit<Partial<FieldDef>, 'options'> & {
  options?: WidgetOption[];
  // Domaine et contexte d'Odoo déclarés sur la colonne (`widgetParams` les remplace).
  domain?: unknown;
  context?: unknown;
  // Fiche qui contient la liste : le `parent` du domaine d'une cellule.
  relationParent?: Record<string, unknown>;
  // Choix multiple : un sous-mode par valeur choisie (SearchableMultiSelect.vue, champ d'assistant).
  itemModeOptions?: { value: string; label: string }[];
};

export interface FieldWidgetProps {
  // Valeur du champ, de type propre à chaque widget (qui la redéclare plus précise au besoin).
  modelValue?: unknown;
  field?: WidgetField;
  widgetParams?: RelationWidgetParams;
  disabled?: boolean;
  parentRecord?: Record<string, unknown>;
  parentResource?: string;
  inline?: boolean;
  required?: boolean;
  placeholder?: string;
  divergent?: boolean;
  modified?: boolean;
  dynamicSource?: DynamicSource;
  recordLabel?: string;
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}

/** Attributs d'accessibilité d'un contrôle natif (<input>, <select>, <textarea>) d'après le contrat. */
export function nativeControlAttrs(props: FieldWidgetProps, describedBy = props.describedBy): Record<string, string | undefined> {
  return {
    id: props.inputId,
    'aria-required': props.required ? 'true' : undefined,
    'aria-invalid': props.invalid ? 'true' : undefined,
    'aria-describedby': describedBy || undefined,
    'aria-label': props.ariaLabel,
  };
}

/** Classes d'état de l'édition groupée d'un champ natif de la fiche (main.css). */
export function multiEditClasses(props: FieldWidgetProps, kind: 'input' | 'select' = 'input'): string[] {
  return [
    props.divergent ? `form-${kind}-divergent` : '',
    props.modified ? `form-${kind}-modified` : '',
  ].filter(Boolean);
}
