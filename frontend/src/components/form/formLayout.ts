// Mise en page de la fiche générique (architecture.md § 15.AX) : analyse de `formConfig.fields` (ou de
// la liste des champs, à défaut) en arbre de LayoutElement, et fonctions pures sur cet arbre
// (champs requis, réglages actifs, champs modifiés, résumé d'un groupe replié). Sans état ni
// composant : GenericForm.vue, useFormState.ts et FormLayoutGrid.vue s'en servent.
import { conditionOf, evaluateCondition } from '../../utils/fieldExpressions';
import { formatFieldValue } from '../widgets/fieldDisplay';
import type { FieldDef, FormRecord, LayoutElement } from './formTypes';
import type { FieldRef, FormElement, LayoutNode, PanelElement } from '../../types/ui';

/**
 * Libellé effectif d'un champ : la surcharge du layout si elle est déclarée, sinon celui du modèle.
 *
 * `undefined` (clé absente) et `null` (surcharge explicite) sont deux choses différentes, d'où le
 * test sur `undefined` plutôt qu'un `||` : `label: null` doit GAGNER contre le libellé du
 * modèle, là où `||` retomberait dessus. `null` en sortie signifie « aucun libellé » et fait
 * disparaître la colonne du label au profit du widget (voir FormFieldCells).
 */
export function resolveLabel(override: unknown, inherited: string | null | undefined): string | null | undefined {
  return override !== undefined ? override as string | null : inherited;
}

/** Libellé du modèle, `null` si le backend l'a explicitement supprimé (info={"label": None}). */
export function fieldLabel(field: FieldDef | undefined): string | null | undefined {
  if (!field) return undefined;
  return field.labelHidden ? null : field.label;
}

/**
 * Types de `type` qui désignent une STRUCTURE de layout, et non un widget de saisie.
 *
 * Le piège que cet ensemble ferme : `type` porte deux vocabulaires distincts selon l'endroit où on
 * l'écrit. Sur un élément de layout c'est la nature du nœud (`group`, `separator`…), sur un champ
 * d'étape de wizard c'est le type du widget (`boolean`, `text`, `html`…). Un
 * `{key, label, type: "boolean"}` posé dans les enfants d'un groupe est donc bien une référence de
 * champ — le tester par `!elem.type` le rejetait en silence, et le champ disparaissait du
 * formulaire sans le moindre message.
 */
const LAYOUT_NODE_TYPES = new Set<string | undefined>(['field', 'group', 'separator', 'newline', 'notebook', 'page', 'panel', 'alert']);

/**
 * Élément de `formConfig.fields` lu par l'analyse : toutes les clés des trois formes (référence de
 * champ, nœud de structure, panneau), facultatives — `type` porte les deux vocabulaires (voir
 * LAYOUT_NODE_TYPES), d'où une chaîne.
 */
type LayoutInput = Partial<FieldRef> & Partial<Omit<LayoutNode, 'type' | 'label'>> & Partial<Omit<PanelElement, 'type'>>;

/** Panneau de module complet (il nomme son composant). */
function isPanelElement(elem: FormElement): elem is PanelElement {
  return typeof elem !== 'string' && elem.type === 'panel' && 'component' in elem && !!elem.component;
}

/** Élément d'un champ tel que le modèle le déclare (référence par son seul nom, ou fiche sans mise en page). */
function plainFieldElement(field: FieldDef): LayoutElement {
  return {
    type: 'field',
    key: field.key,
    label: fieldLabel(field),
    required: field.required === true,
    requiredExpr: field.requiredExpr,
    // readOnly statique du champ (info={"readOnly": True}, ex. les champs d'audit de
    // models/base.py) : une fiche sans mise en page déclarée laissait jusqu'ici modifiables ses
    // champs calculés.
    disabled: field.readOnly === true,
    readOnlyExpr: field.readOnlyExpr,
    invisibleExpr: field.invisibleExpr,
    widget: field.widget,
    widgetParams: field.widgetParams,
    originalField: field,
    help: field.help,
    fullWidth: field.fullWidth === true,
  };
}

/**
 * Arbre de mise en page de la fiche : `layout` (formConfig.fields) analysé, ou, à défaut, tous les
 * champs dans un layout plat. Les identifiants générés (onglets, groupes repliables) repartent de
 * zéro à chaque appel : stables pour une même mise en page.
 */
export function buildLayoutTree(fields: FieldDef[], layout: FormElement[] | undefined): LayoutElement[] {
  let notebookIdCounter = 0;
  let foldIdCounter = 0;
  const findField = (key: string) => {
    const original = fields.find(f => f.key === key);
    return original && !original.hidden ? original : undefined;
  };
  const parseChildren = (children: FormElement[] | undefined): LayoutElement[] => (Array.isArray(children)
    ? children.map(parse).filter((child): child is LayoutElement => !!child)
    : []);

  function parse(item: FormElement | null | undefined): LayoutElement | null {
    if (!item) return null;

    if (typeof item === 'string') {
      const original = findField(item);
      return original ? plainFieldElement(original) : null;
    }
    const elem: LayoutInput = item;

    // Objet portant une `key` sans désigner une structure de layout : c'est une référence de champ.
    // Son `type` éventuel est alors un type de widget (voir LAYOUT_NODE_TYPES), pas un nœud.
    if (elem.key && (elem.type === 'field' || !LAYOUT_NODE_TYPES.has(elem.type))) {
      const original = findField(elem.key);
      if (!original) return null;
      return {
        type: 'field',
        key: elem.key,
        label: resolveLabel(elem.label, fieldLabel(original)),
        required: elem.required === true || original.required === true,
        requiredExpr: conditionOf(elem.required) ?? conditionOf(elem.requiredExpr) ?? original.requiredExpr,
        // `original.readOnly` : readOnly STATIQUE déclaré côté backend (info={"readOnly": True},
        // ex. les champs d'audit de models/base.py) — la liste, elle, retombe aussi sur celui du
        // champ (voir list/useListColumns.ts::isColumnReadOnly) : les deux vues se comportent pareil.
        disabled: elem.readOnly === true || original.readOnly === true,
        readOnlyExpr: conditionOf(elem.readOnly) ?? conditionOf(elem.readOnlyExpr) ?? original.readOnlyExpr,
        invisibleExpr: elem.invisible ?? conditionOf(elem.invisibleExpr) ?? original.invisibleExpr,
        widget: elem.widget || original.widget,
        widgetParams: elem.widgetParams || original.widgetParams,
        originalField: original,
        help: elem.help || original.help,
        labelInline: elem.labelInline ?? original.labelInline,
        fullWidth: (elem.fullWidth ?? original.fullWidth) === true,
        dynamicOptionsFilter: elem.dynamicOptionsFilter,
      };
    }

    if (elem.type === 'group') {
      return {
        type: 'group',
        label: elem.label,
        col: elem.col || 2,
        span: elem.span,
        highlightActive: elem.highlightActive === true,
        ...(elem.foldable === true ? {
          foldable: true,
          folded: elem.folded !== false,
          summary: typeof elem.summary === 'string' ? elem.summary : undefined,
          foldId: `fold-${foldIdCounter++}`,
        } : {}),
        children: parseChildren(elem.children),
      };
    }

    if (elem.type === 'separator') return { type: 'separator', label: elem.label };
    // Bandeau conditionnel (2026-12-31) : texte `label`, gravité `severity` (info, warning par
    // défaut, danger), masqué tant que `invisible` est vrai sur l'enregistrement.
    if (elem.type === 'alert') {
      return {
        type: 'alert',
        label: elem.label,
        severity: elem.severity === 'info' || elem.severity === 'danger' ? elem.severity : 'warning',
        invisibleExpr: conditionOf(elem.invisible),
      };
    }
    if (elem.type === 'newline') return { type: 'newline' };

    // Layout à onglets façon Odoo (voir architecture.md) : un 'notebook' contient une liste de
    // 'page', chacune pouvant elle-même contenir n'importe quel autre élément de layout (field,
    // group, notebook imbriqué...) — même récursion que 'group', donc l'imbrication (un groupe dans
    // un onglet, un onglet dans un groupe) fonctionne sans code supplémentaire.
    if (elem.type === 'notebook') {
      return { type: 'notebook', notebookId: `nb-${notebookIdCounter++}`, children: parseChildren(elem.children) };
    }

    // Panneau fourni par un module (ex. la grille de vœux de timetable_base), affiché DANS le
    // formulaire, typiquement seul dans un onglet : il n'est adossé à aucun champ, il suit
    // l'enregistrement ouvert (FormContext.currentRecordIds). Même définition qu'un panneau d'écran
    // de ui.json (`component`, `gridConfig`…), plus un `placeholderText` facultatif, affiché tant
    // qu'il n'y a pas d'enregistrement à suivre.
    if (elem.type === 'panel') {
      return isPanelElement(item) ? { type: 'panel', panel: item } : null;
    }

    if (elem.type === 'page') {
      return {
        type: 'page',
        label: elem.label,
        highlightActive: elem.highlightActive === true,
        children: parseChildren(elem.children),
      };
    }

    return null;
  }

  if (layout && layout.length > 0) return parseChildren(layout);

  // Fallback par défaut : tous les champs dans un layout plat — hidden exclu, symétrique avec
  // GenericList.vue/screenFields.ts/GenericListModal.vue (voir architecture.md, section E) : un champ
  // calculé qui n'existe que pour nourrir le readOnlyExpr d'un AUTRE champ ne doit jamais devenir
  // son propre champ de formulaire, qu'il ait été filtré en amont par l'appelant ou non. Les champs
  // techniques (audit, `technical` : composables/screenFields.ts) sont des champs du modèle, pas des
  // saisies : une fiche ne les montre que si sa mise en page les nomme.
  return fields.filter(f => !f.hidden && !f.technical).map(f => ({
    ...plainFieldElement(f),
    // Un champ FK à dynamicOptionsFilter déclaré directement sur le field (cas de tout wizard, voir
    // GenericWizard.vue qui ne passe jamais de formConfig.fields explicite).
    dynamicOptionsFilter: f.dynamicOptionsFilter,
  }));
}

// Mise en évidence des réglages actifs (option `highlightActive` d'un groupe ou d'un onglet) : un
// champ est « actif » si sa valeur n'est pas neutre — vide, null, false, liste vide, ou l'une des
// formConfig.neutralValues. Évalué sur le modèle en cours d'édition : suit la saisie en direct.
export function isActiveValue(value: unknown, neutralValues: readonly unknown[] = []): boolean {
  if (value === null || value === undefined || value === '' || value === false) return false;
  if (Array.isArray(value)) return value.length > 0;
  return !neutralValues.some((neutral) => neutral === value);
}

/** Nombre de champs actifs dans les groupes mis en évidence de ces éléments (badge d'un onglet). */
export function countActiveFields(elements: LayoutElement[], model: FormRecord, neutralValues: readonly unknown[], highlighted = false): number {
  return elements.reduce((count, elem) => {
    if (elem.type === 'field' && elem.key) return count + (highlighted && isActiveValue(model[elem.key], neutralValues) ? 1 : 0);
    if (elem.children) return count + countActiveFields(elem.children, model, neutralValues, highlighted || !!elem.highlightActive);
    return count;
  }, 0);
}

/** Champ dont la valeur diffère de celle chargée (comparaison de valeur : objets JSON, listes). */
export function isFieldModified(model: FormRecord, initial: FormRecord, key: string): boolean {
  const normalize = (value: unknown) => JSON.stringify(value === undefined ? null : value);
  return normalize(model?.[key]) !== normalize(initial?.[key]);
}

/** Clés des champs sous ces éléments de mise en page (groupes, onglets traversés). */
export function layoutFieldKeys(elements: LayoutElement[] | undefined, into: string[] = []): string[] {
  for (const elem of elements || []) {
    if (elem.type === 'field' && elem.key) into.push(elem.key);
    if (elem.children) layoutFieldKeys(elem.children, into);
  }
  return into;
}

export function isValueEmpty(value: unknown): boolean {
  if (Array.isArray(value)) return value.length === 0;
  return value === null || value === undefined || value === '';
}

/** Conteneur à ouvrir pour montrer un champ : un onglet de notebook, ou un groupe repliable. */
export type LayoutPathStep = { notebookId: string; pageIndex: number } | { foldId: string };

/**
 * Premier champ de la mise en page qui vérifie `predicate`, avec le chemin des onglets et groupes
 * repliables ancêtres, à ouvrir pour le montrer. Parcourt TOUTES les pages de TOUS les notebooks (pas
 * seulement l'onglet actif) : le champ cherché peut être sur un onglet non consulté.
 */
export function findLayoutFieldPath(
  elements: LayoutElement[],
  predicate: (elem: LayoutElement & { key: string }) => boolean,
  path: LayoutPathStep[] = [],
): { key: string; label: string; path: LayoutPathStep[] } | null {
  for (const elem of elements) {
    if (elem.type === 'field' && elem.key) {
      if (predicate(elem as LayoutElement & { key: string })) return { key: elem.key, label: elem.label || elem.key, path };
    } else if (elem.type === 'group' && elem.children) {
      const groupPath = elem.foldId ? [...path, { foldId: elem.foldId }] : path;
      const found = findLayoutFieldPath(elem.children, predicate, groupPath);
      if (found) return found;
    } else if (elem.type === 'notebook' && elem.children) {
      for (let pageIndex = 0; pageIndex < elem.children.length; pageIndex++) {
        const page = elem.children[pageIndex];
        const found = findLayoutFieldPath(page.children || [], predicate, [...path, { notebookId: elem.notebookId || '', pageIndex }]);
        if (found) return found;
      }
    }
  }
  return null;
}

/** Premier champ requis (required ou requiredExpr) resté vide, avec le chemin qui le montre. */
export function findFirstInvalidRequiredField(
  elements: LayoutElement[],
  model: FormRecord,
): { key: string; label: string; path: LayoutPathStep[] } | null {
  return findLayoutFieldPath(elements, (elem) => {
    const required = elem.required || evaluateCondition(elem.requiredExpr, { model });
    return !!required && isValueEmpty(model[elem.key]);
  });
}

/**
 * Clés des champs que la fiche affiche : présents dans la mise en page (onglets et groupes repliés
 * compris, puisqu'on sait les ouvrir) et non masqués par leur condition `invisibleExpr`.
 */
export function displayedFieldKeys(elements: LayoutElement[], model: FormRecord, into = new Set<string>()): Set<string> {
  for (const elem of elements) {
    if (elem.type === 'field' && elem.key) {
      if (!evaluateCondition(elem.invisibleExpr, { model })) into.add(elem.key);
    } else if (elem.children) {
      displayedFieldKeys(elem.children, model, into);
    }
  }
  return into;
}

/** La mise en page porte-t-elle au moins un champ obligatoire ? (légende de l'astérisque) */
export function containsRequired(elements: LayoutElement[]): boolean {
  return elements.some((e) => (e.type === 'field' && (e.required || !!e.requiredExpr))
    || ((e.type === 'group' || e.type === 'notebook' || e.type === 'page') && containsRequired(e.children || [])));
}

/** Au moins un champ visible sous ces éléments ? (un pli sans champ visible n'est pas rendu) */
export function hasVisibleField(elements: LayoutElement[], model: FormRecord): boolean {
  return elements.some((e) => {
    // Une condition invalide laisse l'élément visible.
    if (e.type === 'field') return !evaluateCondition(e.invisibleExpr, { model });
    return !!e.children && hasVisibleField(e.children, model);
  });
}

/** Champ `field` de ces éléments, groupes traversés (pour le résumé d'un pli). */
function findLayoutField(elements: LayoutElement[], key: string): LayoutElement | undefined {
  for (const e of elements) {
    if (e.type === 'field' && e.key === key) return e;
    const found = e.children ? findLayoutField(e.children, key) : undefined;
    if (found) return found;
  }
  return undefined;
}

/**
 * Phrase d'un pli replié : chaque `{clé}` devient la valeur courante du champ, telle qu'il
 * l'affiche (afficheur commun, widgets/fieldDisplay.ts ; « — » pour une valeur vide). Une clé
 * inconnue reste telle quelle, pour se voir au lieu de disparaître.
 */
export function foldSummary(elem: LayoutElement, model: FormRecord): string {
  return (elem.summary || '').replace(/\{(\w+)\}/g, (whole, key: string) => {
    const field = findLayoutField(elem.children || [], key);
    if (!field) return whole;
    const value = model[key];
    if (value === null || value === undefined || value === '') return '—';
    return formatFieldValue(field.originalField, value, model);
  });
}
