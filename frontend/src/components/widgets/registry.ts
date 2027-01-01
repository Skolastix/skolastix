// Registre partagé des widgets de champ (déclarés via `widget`/`widgetParams` dans ui.json ou dans le
// dict `info` d'un modèle backend) — utilisé par la fiche (form/FormFieldCells.vue), la cellule de
// liste (GenericListRow.vue) et GenericWizard.vue (par la fiche). Un seul point d'enregistrement
// plutôt que des `if (elem.widget === '...')` codés en dur répétés à chaque nouveau widget (voir
// architecture.md, section wizard générique, et § 15.AW).
//
// Depuis l'audit d'architecture GEN-3, le registre porte AUSSI les types simples (texte, nombre, date,
// booléen, liste de choix, choix multiple, couleur, durée, JSON, HTML, fichier, texte mis en forme) :
// un champ sans widget déclaré prend le widget de sa nature relationnelle, sinon celui de son type
// (TYPE_DEFAULTS). Un seul éditeur par type, pour la fiche ET la cellule de liste : plus aucun
// `if/else` par type dans la fiche ni dans la ligne de liste.
//
// Contrat commun à tout widget de ce registre (voir Many2ManyOrderedList.vue pour un exemple) :
// props { modelValue, field, widgetParams?, disabled?, parentRecord?, parentResource? },
// emit('update:modelValue'). Les widgets inscrits avec `fieldState` reçoivent en plus l'état de
// saisie (inline, required, placeholder, édition groupée, source filtrée, nom de la ligne : voir
// fields/fieldWidget.ts). `modelValue` peut être ABSENT (undefined), pas seulement null : dans un
// enregistrement en cours de création, un champ sans valeur par défaut n'a tout simplement pas de clé
// (ex. la photo d'un nouvel enseignant). Le déclarer optionnel (`modelValue?:`) et traiter undefined
// comme null — sinon Vue avertit « Invalid prop: type check failed » à chaque ouverture du formulaire.
//
// `contexts` : dans quelle(s) vue(s) le widget est autorisé à se substituer au rendu par défaut.
// `widget` est déclaré au niveau du MODÈLE (dict `info`), donc valable pour toute vue qui affiche
// ce champ — un widget conçu pour l'espace généreux d'un formulaire (ex: many2many,
// une mini-table éditable complète) n'est pas forcément adapté à une cellule de tableau compacte.
// Défaut : ['form'] uniquement — un widget doit explicitement demander le support liste, plutôt
// que de s'y retrouver par accident (régression réelle rencontrée : "Effectifs par MEF"
// (Division.mef_links, many2many) s'affichait en pleine mini-table dans la colonne
// de la liste "Classes" avant ce correctif). `cell` : variante de cellule, quand la cellule
// n'affiche pas le même contrôle que la fiche (vignette d'une photo, badge d'un fichier, texte brut
// d'un texte mis en forme — comme les `list.<widget>` d'Odoo) ; un widget qui en a une vaut en liste.
import Many2ManyOrderedList from './Many2ManyOrderedList.vue';
import SecretField from './SecretField.vue';
import ImageField from './ImageField.vue';
import RelationBrowserField from './RelationBrowserField.vue';
import ListPreviewField from './ListPreviewField.vue';
import ClockTimeField from './ClockTimeField.vue';
import RadioGroupField from './RadioGroupField.vue';
import BadgeField from './BadgeField.vue';
import PeriodBarField from './PeriodBarField.vue';
import OwnedRelationField from './OwnedRelationField.vue';
import SearchableSelect from '../SearchableSelect.vue';
import SearchableMultiSelect from '../SearchableMultiSelect.vue';
import Many2ManyCheckboxes from './Many2ManyCheckboxes.vue';
import BinaryFileField from './BinaryFileField.vue';
import TextField from './fields/TextField.vue';
import NumberField from './fields/NumberField.vue';
import DateField from './fields/DateField.vue';
import BooleanField from './fields/BooleanField.vue';
import SelectField from './fields/SelectField.vue';
import MultiSelectField from './fields/MultiSelectField.vue';
import ColorField from './fields/ColorField.vue';
import DurationField from './fields/DurationField.vue';
import JsonField from './fields/JsonField.vue';
import HtmlField from './fields/HtmlField.vue';
import BinaryBadge from './fields/BinaryBadge.vue';
import ImageThumbnail from './fields/ImageThumbnail.vue';
import RichTextCell from './fields/RichTextCell.vue';
import { getModuleWidget } from '../../modules/registry';
import type { WidgetField, WidgetOption } from './fields/fieldWidget';
import type { RelationConfig } from '../../composables/useRelationAutocomplete';
import type { RelationWidgetParams } from '../../utils/relationColumns';
import { contextDefaults, filterOptionsByDomain, resolveDomain } from '../../utils/fieldExpressions';
import { relationNamesOf } from '../../utils/relationNames';
import { $gettext } from '../../i18n';
import { defineAsyncComponent, h, type Component, type FunctionalComponent } from 'vue';

// Éditeur de texte mis en forme : TipTap n'est téléchargé que par une fiche qui en a besoin.
const RichTextField = defineAsyncComponent(() => import('./RichTextField.vue'));

export type WidgetContext = 'list' | 'form';

// Nature d'un champ, pour le choix de son widget (archive/proposition_widgets_relationnels.md, § 3.3) :
// les trois natures relationnelles se lisent dans le schéma (`resource`, `parentField`), les autres
// sont le type du champ (`select`, `binary`…).
export type FieldKind = 'many2one' | 'many2many' | 'one2many' | string;

/** Ce que le registre lit d'un champ pour choisir son widget (un `FieldDef`, une colonne…) ; le
 *  type reste une chaîne : un type inconnu n'a pas de widget en fiche, un texte en cellule. */
export interface WidgetChoiceField {
  key?: string;
  type?: string;
  resource?: string;
  parentField?: string;
}

export function fieldKind(field: WidgetChoiceField | null | undefined): FieldKind | undefined {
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

/** Attributs reçus par une enveloppe du registre (attributs non déclarés de Vue, d'où les clés
 *  facultatives) : le contrat commun des widgets (fields/fieldWidget.ts::FieldWidgetProps) et ce que
 *  l'appelant passe en plus aux listes de choix (options, relation…). */
interface RegistryWidgetAttrs extends Record<string, unknown> {
  field?: WidgetField;
  widgetParams?: RelationWidgetParams;
  parentRecord?: Record<string, unknown>;
  parentResource?: string;
  modelValue?: unknown;
  options?: WidgetOption[];
  relation?: RelationConfig;
  nullable?: boolean;
  excludeValues?: unknown[];
  divergent?: boolean;
  placeholder?: string;
  inline?: boolean;
  ariaLabel?: string;
}

/** Relation transmise à la liste de choix : celle de l'appelant, ou celle du champ, dont les options
 *  sont les `widgetParams` du ui.json (types/ui.ts). */
type PassedRelation = Omit<RelationConfig, 'params'> & { params?: RelationConfig['params'] | WidgetField['widgetParams'] };

/** Attributs reçus, sans ceux que l'enveloppe ne transmet pas au composant qu'elle rend. */
function withoutKeys(attrs: Record<string, unknown>, keys: string[]): RegistryWidgetAttrs {
  const out: RegistryWidgetAttrs = { ...attrs };
  for (const key of keys) delete out[key];
  return out;
}

// Widgets « many2one » et « many2many_tags » : la liste déroulante avec recherche et les
// étiquettes, enveloppes de SearchableSelect / SearchableMultiSelect au contrat commun du registre
// (modelValue, field, widgetParams, disabled, parentRecord, parentResource) et à l'état de saisie
// (`fieldState` : inline, required, placeholder, divergent, dynamicSource… — fields/fieldWidget.ts).
// Le reste (options, ariaLabel, commit…) est passé tel quel par l'appelant (FormFieldCells,
// GenericListRow). La relation (« Rechercher plus… », création, ouverture de la fiche liée) vient du
// champ, titrée par son libellé (celui de la colonne en cellule), sauf si l'appelant en donne une.
function relationSelectWidget(multiple: boolean, avatar = false): FunctionalComponent {
  const widget: FunctionalComponent = (_props, { attrs }) => {
    const {
      field, widgetParams, parentRecord, parentResource,
      modelValue, options, relation, nullable, excludeValues, divergent, placeholder, ...rest
    } = withoutKeys(attrs, ['modified', 'recordLabel']);
    const values: unknown[] = multiple
      ? (Array.isArray(modelValue) ? modelValue : (modelValue !== undefined && modelValue !== null ? [modelValue] : []))
      : [modelValue !== undefined ? modelValue : null];
    const value = multiple ? values : values[0];
    // `domain` et `context` (comme Odoo, utils/fieldExpressions.ts) : évalués sur la fiche ou la
    // ligne qui porte le champ (`model`) et, pour une ligne de liste intégrée, sur la fiche qui la
    // contient (`parent`, posé sur la colonne par OwnedRelationField).
    const params = widgetParams ?? field?.widgetParams;
    const scope = { model: parentRecord, parent: field?.relationParent };
    const domain = resolveDomain(params?.domain ?? field?.domain, scope);
    const defaults = contextDefaults(params?.context ?? field?.context, scope);
    // Un champ qui désigne la ressource de sa propre fiche (ex. Classroom.parent_classroom_id,
    // Course.parent_id) n'a jamais la fiche elle-même parmi ses choix — exclue plutôt que laissée
    // au seul rejet du serveur (@constrains) ; un cycle indirect par un descendant reste rejeté par
    // le serveur seulement. `parentResource` : la ressource de la fiche (jamais posée en cellule).
    const selfId = !multiple && field?.resource && parentResource && field.resource === parentResource
      && parentRecord?.id !== undefined && parentRecord?.id !== null ? parentRecord.id : null;
    const givenOptions: WidgetOption[] = options ?? field?.options ?? [];
    const allOptions = selfId !== null ? givenOptions.filter((o) => String(o.value) !== String(selfId)) : givenOptions;
    const baseRelation: PassedRelation | undefined = relation !== undefined
      ? relation
      : (field?.resource ? { resource: field.resource, params, label: (rest.inline && rest.ariaLabel) || field.label } : undefined);
    // Relation sans liste d'options fournie : les choix sont cherchés au serveur (`name_search`,
    // audit FRONT-1, architecture.md § 15.AS), restreints par le domaine du champ et, pour un champ
    // qui désigne sa propre ressource, sans la fiche elle-même (`excludeValues`). Avec une liste
    // fournie (valeurs d'un module, d'un assistant), le domaine la filtre sur place, comme avant.
    const remote = !!baseRelation && allOptions.length === 0;
    const excluded: unknown[] = ((excludeValues ?? (selfId !== null ? [selfId] : [])) as unknown[])
      .filter((id) => id !== null && id !== undefined);
    const remoteDomain = remote && (domain || excluded.length)
      ? [...(domain || []), ...(excluded.length ? [['id', 'not in', excluded]] : [])]
      : domain;
    // Hors domaine, la valeur déjà choisie reste parmi les options : son libellé reste affiché.
    const current = new Set(values.map(String));
    const shownOptions = domain && !remote
      ? allOptions.filter((o) => current.has(String(o.value)) || filterOptionsByDomain([o], domain).length > 0)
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
      // Édition groupée : les enregistrements n'ont pas la même valeur.
      ...(divergent ? { placeholder: $gettext('Valeurs différentes') } : (placeholder !== undefined ? { placeholder } : {})),
      ...(multiple ? (field?.itemModeOptions ? { itemModeOptions: field.itemModeOptions } : {}) : { nullable: nullable ?? field?.nullable }),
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
    const rest = withoutKeys(attrs, ['parentResource']);
    if (!rest.field?.parentField) {
      console.warn(`Widget « ${name} » sur « ${rest.field?.key ?? '?'} » : ce n'est pas une relation possédée (pas de parentField).`);
    }
    return h(OwnedRelationField as Component, { ...rest, embedded });
  };
  widget.inheritAttrs = false;
  return widget;
}

interface WidgetRegistryEntry {
  component: Component;
  contexts?: WidgetContext[];
  // Variante de cellule de liste (voir l'en-tête) : le widget vaut alors aussi en liste.
  cell?: Component;
  // Reçoit l'état de saisie (fields/fieldWidget.ts) : éditeurs des types simples et listes de choix
  // des relations. Les variantes de cellule le reçoivent toujours.
  fieldState?: boolean;
  // Natures de champ acceptées (voir fieldKind) ; absent, aucune vérification. Un widget demandé
  // sur une nature qu'il n'accepte pas cède la place au défaut, avec un avertissement en console.
  types?: FieldKind[];
  // Widget sur plusieurs lignes dont la première porte le sens (ex. : une liste de boutons radio) :
  // en formulaire, son libellé s'aligne sur cette première ligne au lieu d'être centré verticalement.
  labelAlignTop?: boolean;
}

const REGISTRY: Record<string, WidgetRegistryEntry> = {
  // Défauts des natures relationnelles (RELATIONAL_DEFAULTS).
  many2one: { component: relationSelectWidget(false), contexts: ['form', 'list'], types: ['many2one'], fieldState: true },
  many2many_tags: { component: relationSelectWidget(true), contexts: ['form', 'list'], types: ['many2many'], fieldState: true },
  // Many2one avec la photo de l'enregistrement lié (ou ses initiales) devant son nom, dans le champ
  // et dans la liste des choix (RecordAvatar.vue) ; `widgetParams.avatarField` nomme le champ image
  // du modèle lié, `photo` par défaut (enseignants, élèves, personnels).
  many2one_avatar: { component: relationSelectWidget(false, true), contexts: ['form', 'list'], types: ['many2one'], fieldState: true },
  // Étiquettes many2many précédées de la photo de chaque enregistrement lié (ou de ses initiales),
  // dans le champ et dans la liste des choix : professeurs d'un cours, élèves détachés…
  many2many_tags_avatar: { component: relationSelectWidget(true, true), contexts: ['form', 'list'], types: ['many2many'], fieldState: true },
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
  // En cellule de liste, une photo n'est qu'une vignette ronde (ImageThumbnail.vue, RecordAvatar),
  // sans aperçu ni boutons.
  image: { component: ImageField, contexts: ['form'], cell: ImageThumbnail },
  // Bouton "parcourir/gérer une relation" (one2many ou many2many, jamais many2one) — voir
  // RelationBrowserField.vue. Utilisable en liste ET en formulaire : contrairement au
  // widget many2many, ce n'est qu'un bouton compact ouvrant une popin, adapté à une cellule
  // de tableau comme à un champ de formulaire.
  relation_browser: { component: RelationBrowserField, contexts: ['list', 'form'], types: ['one2many', 'many2many'] },
  // Aperçu de liste transitoire (lignes déjà en mémoire, jamais fetchées) — voir
  // ListPreviewField.vue. 'form' uniquement : utilisé comme champ d'étape de wizard
  // (GenericWizard.vue délègue déjà à GenericForm, même contrat que tout autre widget de champ).
  list_preview: { component: ListPreviewField, contexts: ['form'] },
  // `timeslot_picker` (horaire choisi parmi les créneaux du pas de la grille) est fourni par le module
  // timetable_base (modules/timetable_base/index.ts, `widgets`) : il dépend de la grille horaire.
  clock_time: { component: ClockTimeField, contexts: ['list', 'form'] },
  // Champ à options (select) affiché en boutons radio, toutes les options visibles — voir
  // RadioGroupField.vue. 'form' uniquement : une cellule de liste garde la liste déroulante.
  radio: { component: RadioGroupField, contexts: ['form'], labelAlignTop: true, fieldState: true },
  // Champ à options affiché en pastille colorée par valeur (widgetParams.colors) — BadgeField.vue.
  badge: { component: BadgeField, contexts: ['list', 'form'] },
  // Many2many vers les périodes en barre chronologique, un segment par période (PeriodBarField.vue).
  period_bar: { component: PeriodBarField, contexts: ['form'], types: ['many2many'] },

  // Types simples (audit GEN-3, fields/fieldWidget.ts) : le widget de chaque type de champ, choisi
  // d'office (TYPE_DEFAULTS), en fiche comme en cellule (`inline`). Même nom que le type.
  text: { component: TextField, contexts: ['form', 'list'], types: ['text'], fieldState: true },
  number: { component: NumberField, contexts: ['form', 'list'], types: ['number'], fieldState: true },
  date: { component: DateField, contexts: ['form', 'list'], types: ['date'], fieldState: true },
  boolean: { component: BooleanField, contexts: ['form', 'list'], types: ['boolean'], fieldState: true },
  // Interrupteur, réservé aux réglages à effet immédiat (audit § 3.6) : déclaré par `widget`.
  boolean_toggle: { component: toggleWidget(), contexts: ['form', 'list'], types: ['boolean'], fieldState: true },
  select: { component: SelectField, contexts: ['form', 'list'], types: ['select'], fieldState: true },
  multiselect: { component: MultiSelectField, contexts: ['form', 'list'], types: ['multiselect'], fieldState: true },
  color: { component: ColorField, contexts: ['form', 'list'], types: ['color'], fieldState: true },
  duration: { component: DurationField, contexts: ['form', 'list'], types: ['duration'], fieldState: true },
  json: { component: JsonField, contexts: ['form', 'list'], types: ['json'], fieldState: true },
  // Contenu HTML produit par le serveur (message d'un assistant) : fiche seulement.
  html: { component: HtmlField, contexts: ['form'], types: ['html'], fieldState: true },
  // Tout fichier (BinaryFileField) ; en cellule, un badge de présence (BinaryBadge.vue). Une photo
  // passe par le widget `image`.
  binary: { component: BinaryFileField, contexts: ['form'], types: ['binary'], fieldState: true, cell: BinaryBadge },
  // Texte mis en forme (colonne RichText) : éditeur à barre fixe chargé à la demande ; en cellule,
  // son texte brut, en lecture seule (RichTextCell.vue). Sur plusieurs lignes : libellé en haut.
  richtext: { component: RichTextField, contexts: ['form'], types: ['richtext'], fieldState: true, cell: RichTextCell, labelAlignTop: true },
};

// Widget de chaque type simple, par contexte : son homonyme, sauf le HTML en cellule (affiché comme
// un texte, en lecture seule là où la colonne l'est). Un type inconnu : rien dans la fiche, un texte
// en cellule.
const TYPE_DEFAULTS: Record<WidgetContext, Record<string, string>> = {
  form: {},
  list: { html: 'text' },
};

/**
 * Type d'une cellule de liste : celui du champ, deviné d'après la valeur pour une colonne sans type
 * (ou dont la valeur dit autre chose : un booléen, un nombre) — même ordre que l'ancienne cascade de
 * GenericListRow.vue.
 */
export function listCellType(type: string | undefined, value: unknown): string | undefined {
  if (type === 'boolean' || typeof value === 'boolean') return 'boolean';
  if (type === 'color' || type === 'select' || type === 'multiselect' || type === 'duration') return type;
  if (type === 'number' || typeof value === 'number') return 'number';
  return type;
}

function simpleWidgetName(type: string | undefined, context: WidgetContext): string | null {
  const name = (type && TYPE_DEFAULTS[context][type]) || type;
  if (name && REGISTRY[name]?.types?.includes(name) && isAvailable(REGISTRY[name], context)) return name;
  return context === 'list' ? 'text' : null;
}

// Interrupteur : l'éditeur des booléens, en interrupteur (BooleanField `toggle`).
function toggleWidget(): FunctionalComponent {
  const widget: FunctionalComponent = (_props, { attrs }) => h(BooleanField as Component, { ...attrs, toggle: true });
  widget.inheritAttrs = false;
  return widget;
}

function isAvailable(entry: WidgetRegistryEntry, context: WidgetContext): boolean {
  return (entry.contexts || ['form']).includes(context) || (context === 'list' && !!entry.cell);
}

/** Widget résolu d'un champ : son nom, le composant à rendre dans ce contexte, ce qu'il reçoit. */
export interface ResolvedWidget {
  name: string;
  component: Component;
  // Reçoit l'état de saisie (fields/fieldWidget.ts).
  fieldState: boolean;
  // Libellé aligné en haut dans la fiche (widget sur plusieurs lignes).
  labelAlignTop: boolean;
  // Variante de cellule (`cell`) : reçoit aussi la ressource de la liste et le nom de la ligne.
  cell: boolean;
}

function resolved(name: string, entry: WidgetRegistryEntry, context: WidgetContext): ResolvedWidget {
  const cell = context === 'list' && entry.cell && !(entry.contexts || ['form']).includes('list');
  return {
    name,
    component: cell ? entry.cell! : entry.component,
    fieldState: !!entry.fieldState || !!cell,
    labelAlignTop: !!entry.labelAlignTop,
    cell: !!cell,
  };
}

export function getWidgetForContext(name: string | undefined, context: WidgetContext): Component | null {
  if (!name) return null;
  const entry = REGISTRY[name];
  // Widget inconnu ici : peut-être fourni par un module frontend (voir modules/registry.ts).
  if (!entry) return getModuleWidget(name, context);
  return isAvailable(entry, context) ? resolved(name, entry, context).component : null;
}

const warned = new Set<string>();

/**
 * Widget d'un champ (archive/proposition_widgets_relationnels.md, § 3 ; audit GEN-3) : le widget
 * déclaré (`name`, celui de la vue sinon celui du modèle) s'il existe dans ce contexte et accepte la
 * nature du champ ; sinon le widget par défaut de sa nature relationnelle ; sinon celui de son type
 * (types simples). Un widget déclaré sur une nature qu'il n'accepte pas est signalé en console.
 * `null` : un champ d'un type inconnu dans la fiche (rien à afficher). En cellule de liste, passer
 * la valeur (`value`) : une colonne sans type prend le widget que sa valeur indique (listCellType).
 */
export function resolveWidget(name: string | undefined, field: WidgetChoiceField | null | undefined, context: WidgetContext, value?: unknown): ResolvedWidget | null {
  const kind = fieldKind(field);
  if (name) {
    const entry = REGISTRY[name];
    if (!entry) {
      const moduleWidget = getModuleWidget(name, context);
      if (moduleWidget) return { name, component: moduleWidget, fieldState: false, labelAlignTop: false, cell: false };
    } else if (entry.types && kind && !entry.types.includes(kind)) {
      const key = `${name}:${field?.key ?? '?'}`;
      if (!warned.has(key)) {
        warned.add(key);
        console.warn(`Widget « ${name} » sur « ${field?.key ?? '?'} » : il n'accepte pas un champ ${kind} (${entry.types.join(', ')}) ; widget par défaut à la place.`);
      }
    } else if (isAvailable(entry, context)) {
      return resolved(name, entry, context);
    }
  }
  const relationalDefault = kind ? RELATIONAL_DEFAULTS[kind]?.[context] : undefined;
  if (relationalDefault) return resolved(relationalDefault, REGISTRY[relationalDefault], context);
  const type = context === 'list' ? listCellType(field?.type, value) : field?.type;
  const simpleName = simpleWidgetName(type, context);
  return simpleName ? resolved(simpleName, REGISTRY[simpleName], context) : null;
}
