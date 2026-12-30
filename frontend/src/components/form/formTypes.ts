// Types de la fiche générique (GenericForm.vue et ses composants, architecture.md § 15.AX). Champ
// reçu de l'écran ou d'un assistant (FormField), nœud de mise en page déjà analysé (LayoutElement),
// réglages de la fiche (FormConfig). Les types partagés avec la liste (GEN-4) restent à unifier.
import type { UiCondition } from '../../utils/fieldExpressions';

// Enregistrement tel que la fiche le manipule (brouillon, valeurs chargées, ligne d'une édition
// groupée) : ses champs dépendent du modèle, d'où des valeurs non typées.
export type FormRecord = Record<string, any>;

// Filtrage dynamique des options d'un champ FK par un champ frère du même formulaire (ex.
// address_city_id filtré par address_zipcode, voir architecture.md § 15.R) — à la Odoo (attribut
// `domain`) : traduit en `dynamicSource` sur SearchableSelect / SearchableMultiSelect, qui refont une
// requête serveur filtrée à chaque changement du champ source plutôt que de précharger toute la
// ressource. sourceField : champ dont on lit la valeur courante dans le modèle ; filterQueryParam :
// paramètre de requête à passer à l'endpoint liste générique (déjà filtrable par n'importe quelle
// colonne, voir generic.py::_apply_domain). recordIdQueryParam (optionnel) : ajoute un second
// paramètre de requête statique portant l'id de l'enregistrement en cours d'édition
// (widgetParams.recordId, injecté par GenericWizard.vue pour tout champ d'étape) — nécessaire quand
// la ressource filtrée dépend à la fois d'un champ frère ET de l'enregistrement lui-même (ex.
// composition_mode_options, qui a besoin du mapping ET du cours en cours de décomposition).
export interface DynamicOptionsFilter {
  sourceField: string;
  filterQueryParam: string;
  recordIdQueryParam?: string;
}

export interface FormField {
  key: string;
  label: string;
  // info={"label": None} côté modèle (voir generic.py::_apply_label), ou `label: null` sur un
  // champ d'étape de wizard : le champ ne porte AUCUN libellé dans la fiche, et son widget occupe
  // la colonne du label en plus de la sienne. À distinguer d'un libellé vide (`""` ou `" "`), qui
  // réserve la place sans rien écrire — un formulaire garde ainsi le moyen d'aligner un champ sous
  // les autres sans le nommer.
  labelHidden?: boolean;
  type: 'text' | 'number' | 'boolean' | 'date' | 'select' | 'color' | 'duration' | 'multiselect' | 'html' | 'richtext' | 'json' | 'binary';
  required?: boolean;
  // Conditions déclaratives (booléen ou domaine, utils/fieldExpressions.ts) ; une chaîne est une
  // ancienne expression JavaScript, plus évaluée.
  requiredExpr?: UiCondition;
  readOnly?: boolean;
  readOnlyExpr?: UiCondition;
  invisibleExpr?: UiCondition;
  widget?: string;
  widgetParams?: any;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: string;
  // Champ `number` (`unitLabel`) : unité affichée dans le champ, à droite de la valeur (« min », « s »…), au
  // lieu d'être écrite dans le libellé. `unitFactor` : la valeur est stockée dans une unité plus
  // fine que celle affichée — ex. des secondes saisies en minutes, unitFactor 60. Saisie, min et max
  // sont convertis ; le modèle et le serveur ne voient que l'unité stockée (NumberField.vue).
  unitLabel?: string;
  unitFactor?: number;
  // Texte long (colonne `Text`, generic.py) : zone de saisie sur plusieurs lignes.
  multiline?: boolean;
  // Booléen : la case AVANT son libellé, sur toute la largeur, et l'aide en clair dessous plutôt
  // que derrière « ? ». Pour une case qui est une décision à lire, pas un réglage parmi d'autres.
  labelInline?: boolean;
  fullWidth?: boolean;
  options?: Array<{ value: any; label: string }>;
  help?: string;
  resource?: string;
  // Relation 1-à-N "possédée" (voir generic.py::parentField) — présent seulement sur un champ
  // resource dont les enregistrements ciblés n'existent pas indépendamment du record courant.
  parentField?: string;
  // Reflète Column.nullable côté backend (voir generic.py) — utilisé pour la validation requise.
  nullable?: boolean;
  // Pour un champ type: "duration" dont 0 minute est une valeur valide ("modalité non utilisée") —
  // voir DurationInput.vue::getDurationOptions.
  durationIncludeZero?: boolean;
  // info={"hidden": True} côté backend (voir architecture.md, section E) : un champ calculé qui
  // n'existe que pour nourrir le readOnlyExpr d'un AUTRE champ ne doit jamais devenir son propre
  // champ de formulaire — respecté ici même si l'appelant ne l'a pas déjà filtré en amont.
  hidden?: boolean;
  // Champ technique (audit, `technical` : composables/screenFields.ts) : montré seulement si la mise
  // en page le nomme.
  technical?: boolean;
  // Valeur d'un nouvel enregistrement (useFormState.ts::initializeModel).
  default?: unknown;
  // Voir LayoutElement.dynamicOptionsFilter — déclaré ici aussi car un champ de wizard (voir
  // GenericWizard.vue) le porte directement sur le FormField, jamais sur un LayoutElement explicite
  // (les wizards ne passent pas de formConfig.fields).
  dynamicOptionsFilter?: DynamicOptionsFilter;
}

export interface LayoutElement {
  type: 'field' | 'group' | 'separator' | 'newline' | 'notebook' | 'page' | 'panel';
  // Nœud 'panel' : définition du panneau fourni par un module (component, gridConfig…, comme un
  // panneau d'écran de ui.json), affiché dans le formulaire — voir formLayout.ts::parseLayoutElement.
  panel?: any;
  // Groupe ou onglet : met en évidence ses champs « actifs » (valeur non neutre, voir
  // isActiveValue) et estompe les autres ; un onglet affiche en plus leur nombre. Hérité par les
  // groupes imbriqués.
  highlightActive?: boolean;
  // Groupe repliable (architecture.md, « Groupe repliable ») : une ligne-bouton portant le titre
  // du groupe (`string`) remplace le titre, et ses champs n'apparaissent qu'une fois déplié.
  // Replié à chaque ouverture du formulaire, sauf `folded: false`. `summary` : phrase affichée sur
  // la ligne repliée, où `{clé}` est remplacé par la valeur courante du champ, telle qu'il
  // l'affiche (unité comprise). `foldId` : identifiant généré, clé de FormContext.foldOpen.
  foldable?: boolean;
  folded?: boolean;
  summary?: string;
  foldId?: string;
  // Booléen, voir FormField.labelInline (déclarable aussi sur la référence de champ du layout).
  labelInline?: boolean;
  key?: string;
  string?: string;
  col?: number;
  span?: number;
  children?: LayoutElement[];
  // Identifiant stable d'un noeud 'notebook' (voir FormContext.notebookActiveIndex) — permet de
  // piloter son onglet actif depuis l'extérieur (ex. la validation des champs requis le bascule sur
  // l'onglet contenant un champ requis resté vide, y compris s'il n'est pas actif au moment de la
  // soumission).
  notebookId?: string;
  readOnly?: boolean;
  readOnlyExpr?: UiCondition;
  required?: boolean;
  requiredExpr?: UiCondition;
  invisibleExpr?: UiCondition;
  widget?: string;
  widgetParams?: any;
  // Surcharge du libellé déclaré sur le modèle. Trois états, et `undefined` n'est PAS `null` :
  // clé absente = pas de surcharge (on hérite du modèle) ; chaîne = libellé affiché tel quel,
  // y compris vide ; `null` = surcharge explicite « aucun libellé », qui masque le label et élargit
  // le widget de saisie d'autant. D'où les comparaisons à `undefined` plutôt qu'un `||` dans
  // parseLayoutElement, un `||` traitant `null` et `""` comme « absent ».
  overrideLabel?: string | null;
  label?: string | null;
  disabled?: boolean;
  originalField?: FormField;
  help?: string;
  // Voir DynamicOptionsFilter.
  dynamicOptionsFilter?: DynamicOptionsFilter;
}

export interface FormConfig {
  editableForm?: boolean;
  deletable?: boolean;
  // false : pas de « Dupliquer » sur cet écran, même si le modèle est duplicable (§ 15.AM).
  duplicable?: boolean;
  fields?: any[];
  // Ouvre automatiquement ce wizard (id d'une entrée de __actions__) dès que l'enregistrement et
  // la liste des actions sont chargés — pour une feuille de menu "action" pure (ex: un wizard
  // TransientModel singleton) où l'écran intermédiaire du formulaire n'a pas d'intérêt propre.
  autoOpenActionId?: string;
  // Valeurs « neutres » en plus des valeurs vides (null, '', false, liste vide) : un champ qui en
  // porte une n'est pas « actif » pour la mise en évidence des réglages (voir highlightActive,
  // isActiveValue), ex. ["NONE", 0] pour une liste « Aucun » ou un nombre à zéro.
  neutralValues?: any[];
  // Sommaire des groupes titrés du premier niveau, à gauche de la fiche (page de réglages,
  // architecture.md § 28.I) : un clic fait défiler jusqu'au groupe ; chaque entrée compte les
  // champs modifiés non enregistrés.
  outline?: boolean;
  // Badge « Modifié » sur chaque champ dont la valeur diffère de celle chargée, comme en édition
  // groupée, jusqu'à l'enregistrement.
  showModifiedBadges?: boolean;
}
