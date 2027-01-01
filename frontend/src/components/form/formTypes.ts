// Types de la fiche générique (GenericForm.vue et ses composants, architecture.md § 15.AX) : nœud de
// mise en page déjà analysé (LayoutElement) et enregistrement manipulé. Le champ (`FieldDef`) et les
// réglages de la fiche (`FormConfig`) ont une seule définition, partagée avec la liste : types/ui.ts
// (audit d'architecture GEN-4).
import type { UiCondition } from '../../utils/fieldExpressions';
import type { DynamicOptionsFilter, FieldDef, PanelElement, WidgetParams } from '../../types/ui';

export type { FieldDef, FormConfig, DynamicOptionsFilter } from '../../types/ui';

// Enregistrement tel que la fiche le manipule (brouillon, valeurs chargées, ligne d'une édition
// groupée) : ses champs dépendent du modèle, d'où des valeurs non typées.
export type FormRecord = Record<string, unknown>;

export interface LayoutElement {
  type: 'field' | 'group' | 'separator' | 'newline' | 'notebook' | 'page' | 'panel' | 'alert';
  // Nœud 'alert' : bandeau d'avertissement sur toute la largeur (le texte est `label`), masqué quand
  // sa condition `invisibleExpr` est vraie — le `<div class="alert" invisible="…">` d'Odoo.
  severity?: 'info' | 'warning' | 'danger';
  // Nœud 'panel' : définition du panneau fourni par un module (component, gridConfig…, comme un
  // panneau d'écran de ui.json), affiché dans le formulaire — voir formLayout.ts::parseLayoutElement.
  panel?: PanelElement;
  // Groupe ou onglet : met en évidence ses champs « actifs » (valeur non neutre, voir
  // isActiveValue) et estompe les autres ; un onglet affiche en plus leur nombre. Hérité par les
  // groupes imbriqués.
  highlightActive?: boolean;
  // Groupe repliable (architecture.md, « Groupe repliable ») : une ligne-bouton portant le titre
  // du groupe (`label`) remplace le titre, et ses champs n'apparaissent qu'une fois déplié.
  // Replié à chaque ouverture du formulaire, sauf `folded: false`. `summary` : phrase affichée sur
  // la ligne repliée, où `{clé}` est remplacé par la valeur courante du champ, telle qu'il
  // l'affiche (unité comprise). `foldId` : identifiant généré, clé de FormContext.foldOpen.
  foldable?: boolean;
  folded?: boolean;
  summary?: string;
  foldId?: string;
  // Booléen, voir FieldDef.labelInline (déclarable aussi sur la référence de champ du layout).
  labelInline?: boolean;
  // Champ sur toute la largeur de la fiche (voir FormFieldCells.vue::inputStyle) : déclaré sur la
  // référence de champ du layout (ui.json), sinon par le modèle (info={"fullWidth": True}).
  fullWidth?: boolean;
  key?: string;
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
  // Réglages du widget (ui.json) ; un champ d'étape d'assistant y reçoit en plus l'enregistrement
  // de l'assistant (`recordId`, posé par widgets/GenericWizard.vue, lu par un dynamicOptionsFilter).
  widgetParams?: WidgetParams & { recordId?: number };
  // Libellé : celui d'un champ (surcharge de l'écran, sinon celui du modèle ; `null` : aucun
  // libellé, le widget prend la place, voir formLayout.ts::resolveLabel), ou le titre d'un groupe,
  // d'un onglet, d'un séparateur — la clé `label` du ui.json (GEN-4).
  label?: string | null;
  disabled?: boolean;
  originalField?: FieldDef;
  help?: string;
  // Voir DynamicOptionsFilter.
  dynamicOptionsFilter?: DynamicOptionsFilter;
}
