// Registre partagé des widgets de champ "complexes" (déclarés via `widget`/`widgetParams` dans
// ui.json ou dans le dict `info` d'un modèle backend) — utilisé par GenericForm.vue (FormLayoutGrid)
// pour le rendu des champs de formulaire, et par GenericWizard.vue pour le rendu des champs
// d'étape. Un seul point d'enregistrement plutôt que des `if (elem.widget === '...')` codés en dur
// répétés à chaque nouveau widget (voir architecture.md, section wizard générique).
//
// Contrat commun à tout widget de ce registre (voir Many2ManyOrderedList.vue pour un exemple) :
// props { modelValue, field, widgetParams?, disabled?, parentRecord? }, emit('update:modelValue').
// `modelValue` peut être ABSENT (undefined), pas seulement null : dans un enregistrement en cours
// de création, un champ sans valeur par défaut n'a tout simplement pas de clé (ex. la photo d'un
// nouvel enseignant). Le déclarer optionnel (`modelValue?:`) et traiter undefined comme null —
// sinon Vue avertit « Invalid prop: type check failed » à chaque ouverture du formulaire.
//
// `contexts` : dans quelle(s) vue(s) le widget est autorisé à se substituer au rendu par défaut.
// `widget` est déclaré au niveau du MODÈLE (dict `info`), donc valable pour toute vue qui affiche
// ce champ — un widget conçu pour l'espace généreux d'un formulaire (ex: many2many,
// une mini-table éditable complète) n'est pas forcément adapté à une cellule de tableau compacte.
// Défaut : ['form'] uniquement — un widget doit explicitement demander le support liste, plutôt
// que de s'y retrouver par accident (régression réelle rencontrée : "Effectifs par MEF"
// (Division.mef_links, many2many) s'affichait en pleine mini-table dans la colonne
// de la liste "Classes" avant ce correctif).
import Many2ManyOrderedList from './Many2ManyOrderedList.vue';
import SecretField from './SecretField.vue';
import ImageField from './ImageField.vue';
import RelationBrowserField from './RelationBrowserField.vue';
import ListPreviewField from './ListPreviewField.vue';
import TimeslotPickerField from './TimeslotPickerField.vue';
import ClockTimeField from './ClockTimeField.vue';
import RadioGroupField from './RadioGroupField.vue';
import OwnedRelationField from './OwnedRelationField.vue';
import SearchableSelect from '../SearchableSelect.vue';
import SearchableMultiSelect from '../SearchableMultiSelect.vue';
import Many2ManyCheckboxes from './Many2ManyCheckboxes.vue';
import { getModuleWidget } from '../../modules/registry';
import { contextDefaults, filterOptionsByDomain, resolveDomain } from '../../utils/fieldExpressions';
import { relationNamesOf } from '../../utils/relationNames';
import { h, type Component, type FunctionalComponent } from 'vue';

export type WidgetContext = 'list' | 'form';

// Nature d'un champ, pour le choix de son widget (archive/proposition_widgets_relationnels.md, § 3.3) :
// les trois natures relationnelles se lisent dans le schéma (`resource`, `parentField`), les autres
// sont le type du champ (`select`, `binary`…).
export type FieldKind = 'many2one' | 'many2many' | 'one2many' | string;

export function fieldKind(field: any): FieldKind {
  if (field?.resource && field.parentField) return 'one2many';
  if (field?.resource && field.type === 'multiselect') return 'many2many';
  if (field?.resource) return 'many2one';
  return field?.type;
}

// Widget par défaut de chaque nature relationnelle, par contexte (comme Odoo : le widget du type
// sauf `widget` explicite). Un one2many s'affiche en liste dans une fiche, en étiquettes dans une
// cellule de liste.
const RELATIONAL_DEFAULTS: Record<string, Record<WidgetContext, string>> = {
  many2one: { form: 'many2one', list: 'many2one' },
  many2many: { form: 'many2many_tags', list: 'many2many_tags' },
  one2many: { form: 'one2many', list: 'one2many_tags' },
};

// Widgets « many2one » et « many2many_tags » : la liste déroulante avec recherche et les
// étiquettes, enveloppes de SearchableSelect / SearchableMultiSelect au contrat commun du registre
// (modelValue, field, widgetParams, disabled, parentRecord). Le reste (options filtrées,
// dynamicSource, placeholder, required, inline, ariaLabel, commit…) est passé tel quel par
// l'appelant (FormLayoutGrid, GenericListRow). La relation (« Rechercher plus… », création,
// ouverture de la fiche liée) vient du champ, sauf si l'appelant en donne une.
function relationSelectWidget(multiple: boolean, avatar = false): FunctionalComponent {
  const widget: FunctionalComponent = (_props, { attrs }) => {
    const {
      field, widgetParams, parentRecord, parentResource: _parentResource,
      modelValue, options, relation, nullable, excludeValues, ...rest
    } = attrs as Record<string, any>;
    const value = multiple
      ? (Array.isArray(modelValue) ? modelValue : (modelValue !== undefined && modelValue !== null ? [modelValue] : []))
      : (modelValue !== undefined ? modelValue : null);
    // `domain` et `context` (comme Odoo, utils/fieldExpressions.ts) : évalués sur la fiche ou la
    // ligne qui porte le champ (`model`) et, pour une ligne de liste intégrée, sur la fiche qui la
    // contient (`parent`, posé sur la colonne par OwnedRelationField).
    const params = widgetParams ?? field?.widgetParams;
    const scope = { model: parentRecord, parent: field?.relationParent };
    const domain = resolveDomain(params?.domain ?? field?.domain, scope);
    const defaults = contextDefaults(params?.context ?? field?.context, scope);
    const allOptions: any[] = options ?? field?.options ?? [];
    const baseRelation = relation !== undefined
      ? relation
      : (field?.resource ? { resource: field.resource, params, label: field.label } : undefined);
    // Relation sans liste d'options fournie : les choix sont cherchés au serveur (`name_search`,
    // audit FRONT-1, architecture.md § 15.AS), restreints par le domaine du champ et, pour un champ
    // qui désigne sa propre ressource, sans la fiche elle-même (`excludeValues`). Avec une liste
    // fournie (valeurs d'un module, d'un assistant), le domaine la filtre sur place, comme avant.
    const remote = !!baseRelation && allOptions.length === 0;
    const excluded: unknown[] = ((excludeValues || []) as unknown[]).filter((id) => id !== null && id !== undefined);
    const remoteDomain = remote && (domain || excluded.length)
      ? [...(domain || []), ...(excluded.length ? [['id', 'not in', excluded]] : [])]
      : domain;
    // Hors domaine, la valeur déjà choisie reste parmi les options : son libellé reste affiché.
    const current = new Set((multiple ? value : [value]).map(String));
    const shownOptions = domain && !remote
      ? allOptions.filter((o: any) => current.has(String(o.value)) || filterOptionsByDomain([o], domain).length > 0)
      : allOptions;
    // Nom des valeurs enregistrées, lu dans la fiche ou la ligne (`relation_names`, voir
    // utils/relationNames.ts) : le libellé d'une valeur absente des options.
    const labels = relationNamesOf(parentRecord, field?.key);
    const hasLabels = Object.keys(labels).length > 0;
    const fullRelation = baseRelation && (domain || remote || Object.keys(defaults).length || hasLabels)
      ? {
        ...baseRelation,
        ...(remote ? { remote: true, domain: remoteDomain } : {}),
        ...(Object.keys(defaults).length ? { defaults: { ...(baseRelation.defaults || {}), ...defaults } } : {}),
        ...(domain && !remote ? { allowedIds: filterOptionsByDomain(allOptions, domain).map((o) => o.value) } : {}),
        ...(hasLabels ? { labels: { ...labels, ...(baseRelation.labels || {}) } } : {}),
      }
      : baseRelation;
    return h((multiple ? SearchableMultiSelect : SearchableSelect) as Component, {
      ...rest,
      modelValue: value,
      options: shownOptions,
      relation: fullRelation,
      ...(multiple ? {} : { nullable: nullable ?? field?.nullable }),
      ...(avatar ? { avatarField: params?.avatarField || 'photo' } : {}),
    });
  };
  widget.inheritAttrs = false;
  return widget;
}

// Widgets « one2many » et « one2many_tags » (archive/proposition_widgets_relationnels.md, § 3.1) : une
// relation 1-N possédée, rendue par OwnedRelationField en liste générique éditable dans la fiche
// (`one2many`, prop `embedded`) ou en étiquettes + crayon ouvrant la liste en fenêtre
// (`one2many_tags`). Même composant, même brouillon, même format remonté au formulaire : seul le
// rendu change. La liste est aussi le défaut d'une relation possédée dans une fiche
// (GenericForm.vue) : déclarer `one2many` ne sert qu'à le rendre explicite. Réservés à une relation
// possédée (le schéma porte `parentField`) : ailleurs, OwnedRelationField n'aurait pas de clé
// parent à poser.
//
// Composants enveloppes, et non OwnedRelationField directement dans REGISTRY : ce fichier est
// importé par GenericForm.vue, qu'OwnedRelationField importe lui-même (popin → formulaire) ; à
// l'évaluation de REGISTRY, l'import circulaire n'est pas encore résolu. L'enveloppe ne lit
// OwnedRelationField qu'au rendu.
function ownedRelationWidget(name: string, embedded: boolean): FunctionalComponent {
  const widget: FunctionalComponent = (_props, { attrs }) => {
    const { parentResource: _parentResource, ...rest } = attrs as Record<string, any>;
    if (!(rest.field as any)?.parentField) {
      console.warn(`Widget « ${name} » sur « ${(rest.field as any)?.key ?? '?'} » : ce n'est pas une relation possédée (pas de parentField).`);
    }
    return h(OwnedRelationField as Component, { ...rest, embedded });
  };
  widget.inheritAttrs = false;
  return widget;
}

interface WidgetRegistryEntry {
  component: any;
  contexts?: WidgetContext[];
  // Natures de champ acceptées (voir fieldKind) ; absent, aucune vérification. Un widget demandé
  // sur une nature qu'il n'accepte pas cède la place au défaut, avec un avertissement en console.
  types?: FieldKind[];
  // Widget sur plusieurs lignes dont la première porte le sens (ex. : une liste de boutons radio) :
  // en formulaire, son libellé s'aligne sur cette première ligne au lieu d'être centré verticalement.
  labelAlignTop?: boolean;
}

const REGISTRY: Record<string, WidgetRegistryEntry> = {
  // Défauts des natures relationnelles (RELATIONAL_DEFAULTS).
  many2one: { component: relationSelectWidget(false), contexts: ['form', 'list'], types: ['many2one'] },
  many2many_tags: { component: relationSelectWidget(true), contexts: ['form', 'list'], types: ['many2many'] },
  // Many2one avec la photo de l'enregistrement lié (ou ses initiales) devant son nom, dans le champ
  // et dans la liste des choix (RecordAvatar.vue) ; `widgetParams.avatarField` nomme le champ image
  // du modèle lié, `photo` par défaut (enseignants, élèves, personnels).
  many2one_avatar: { component: relationSelectWidget(false, true), contexts: ['form', 'list'], types: ['many2one'] },
  // Étiquettes many2many précédées de la photo de chaque enregistrement lié (ou de ses initiales),
  // dans le champ et dans la liste des choix : professeurs d'un cours, élèves détachés…
  many2many_tags_avatar: { component: relationSelectWidget(true, true), contexts: ['form', 'list'], types: ['many2many'] },
  // Une case par choix, pour un petit ensemble (Many2ManyCheckboxes.vue). 'form' uniquement : en
  // cellule de liste, les étiquettes restent plus compactes.
  many2many_checkboxes: { component: Many2ManyCheckboxes, contexts: ['form'], types: ['many2many'], labelAlignTop: true },
  // Many2many en liste intégrée : colonnes, ajout par la recherche commune, retrait annulable,
  // poignée si une colonne porte `widget: "handle"` (voir Many2ManyOrderedList.vue). 'form'
  // uniquement : une mini-table ne tient pas dans une cellule (régression réelle rencontrée :
  // « Effectifs par MEF » s'affichait en pleine mini-table dans la colonne de la liste « Classes »).
  many2many: { component: Many2ManyOrderedList, contexts: ['form'], types: ['many2many'] },
  // 'form' uniquement : en cellule de liste, une relation possédée garde ses étiquettes (branche
  // parentField de GenericListRow.vue), une liste dans une cellule n'aurait pas de sens.
  one2many: { component: ownedRelationWidget('one2many', true), contexts: ['form'], types: ['one2many'] },
  // Étiquettes + crayon ouvrant la liste en fenêtre : le rendu compact d'une relation possédée,
  // pour les petites relations empilées (volumes horaires annexes d'un enseignant), et le défaut
  // en cellule de liste (où GenericListRow le monte en `liveSync` : la popin enregistre aussitôt).
  one2many_tags: { component: ownedRelationWidget('one2many_tags', false), contexts: ['form', 'list'], types: ['one2many'] },
  // Saisie masquée d'une valeur que le serveur ne renvoie jamais en clair (paramètre secret de la
  // page de réglages, voir SecretField.vue). 'form' uniquement : un secret ne se lit pas en liste.
  secret: { component: SecretField, contexts: ['form'] },
  // 'list' volontairement absent : en cellule de liste, une photo (widget="image") n'est qu'une
  // vignette ronde (RecordAvatar.vue) et tout autre champ binaire un badge de présence, sans
  // aperçu ni boutons — voir GenericListRow.vue, branches type === 'binary'.
  image: { component: ImageField, contexts: ['form'] },
  // Bouton "parcourir/gérer une relation" (one2many ou many2many, jamais many2one) — voir
  // RelationBrowserField.vue. Utilisable en liste ET en formulaire : contrairement au
  // widget many2many, ce n'est qu'un bouton compact ouvrant une popin, adapté à une cellule
  // de tableau comme à un champ de formulaire.
  relation_browser: { component: RelationBrowserField, contexts: ['list', 'form'], types: ['one2many', 'many2many'] },
  // Aperçu de liste transitoire (lignes déjà en mémoire, jamais fetchées) — voir
  // ListPreviewField.vue. 'form' uniquement : utilisé comme champ d'étape de wizard
  // (GenericWizard.vue délègue déjà à GenericForm, même contrat que tout autre widget de champ).
  list_preview: { component: ListPreviewField, contexts: ['form'] },
  // Voir wizard_grid_settings.py — 'list' pour les colonnes de day_rows/display_rows (cellules
  // éditées inline dans un list_preview), 'form' pour les champs de récréation du wizard lui-même.
  timeslot_picker: { component: TimeslotPickerField, contexts: ['list', 'form'] },
  clock_time: { component: ClockTimeField, contexts: ['list', 'form'] },
  // Champ à options (select) affiché en boutons radio, toutes les options visibles — voir
  // RadioGroupField.vue. 'form' uniquement : une cellule de liste garde la liste déroulante.
  radio: { component: RadioGroupField, contexts: ['form'], labelAlignTop: true },
};

export function getWidgetForContext(name: string | undefined, context: WidgetContext): any {
  if (!name) return null;
  const entry = REGISTRY[name];
  // Widget inconnu ici : peut-être fourni par un module frontend (voir modules/registry.ts).
  if (!entry) return getModuleWidget(name, context);
  const contexts = entry.contexts || ['form'];
  return contexts.includes(context) ? entry.component : null;
}

const warned = new Set<string>();

/**
 * Widget d'un champ (archive/proposition_widgets_relationnels.md, § 3) : le widget déclaré (`name`, celui
 * de la vue sinon celui du modèle) s'il existe dans ce contexte et accepte la nature du champ ;
 * sinon le widget par défaut de sa nature relationnelle ; sinon aucun (l'appelant rend le champ
 * d'après son type). Un widget déclaré sur une nature qu'il n'accepte pas est signalé en console.
 */
export function resolveWidget(name: string | undefined, field: any, context: WidgetContext): { name: string; component: any } | null {
  const kind = fieldKind(field);
  if (name) {
    const entry = REGISTRY[name];
    if (!entry) {
      const moduleWidget = getModuleWidget(name, context);
      if (moduleWidget) return { name, component: moduleWidget };
    } else if (entry.types && kind && !entry.types.includes(kind)) {
      const key = `${name}:${field?.key ?? '?'}`;
      if (!warned.has(key)) {
        warned.add(key);
        console.warn(`Widget « ${name} » sur « ${field?.key ?? '?'} » : il n'accepte pas un champ ${kind} (${entry.types.join(', ')}) ; widget par défaut à la place.`);
      }
    } else if ((entry.contexts || ['form']).includes(context)) {
      return { name, component: entry.component };
    }
  }
  const defaultName = RELATIONAL_DEFAULTS[kind]?.[context];
  return defaultName ? { name: defaultName, component: REGISTRY[defaultName].component } : null;
}

/** Le libellé d'un champ affiché par ce widget s'aligne-t-il en haut ? (voir labelAlignTop) */
export function widgetAlignsLabelTop(name: string | undefined): boolean {
  return !!(name && REGISTRY[name]?.labelAlignTop);
}
