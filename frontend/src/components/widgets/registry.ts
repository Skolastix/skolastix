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
// ce champ — un widget conçu pour l'espace généreux d'un formulaire (ex: many2many_ordered_list,
// une mini-table éditable complète) n'est pas forcément adapté à une cellule de tableau compacte.
// Défaut : ['form'] uniquement — un widget doit explicitement demander le support liste, plutôt
// que de s'y retrouver par accident (régression réelle rencontrée : "Effectifs par MEF"
// (Division.mef_links, many2many_ordered_list) s'affichait en pleine mini-table dans la colonne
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
import { getModuleWidget } from '../../modules/registry';
import { h, type Component, type FunctionalComponent } from 'vue';

export type WidgetContext = 'list' | 'form';

// Widgets « one2many » et « one2many_tags » (proposition_widgets_relationnels.md, § 3.1) : une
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
  // Widget sur plusieurs lignes dont la première porte le sens (ex. : une liste de boutons radio) :
  // en formulaire, son libellé s'aligne sur cette première ligne au lieu d'être centré verticalement.
  labelAlignTop?: boolean;
}

const REGISTRY: Record<string, WidgetRegistryEntry> = {
  many2many_ordered_list: { component: Many2ManyOrderedList, contexts: ['form'] },
  // 'form' uniquement : en cellule de liste, une relation possédée garde ses étiquettes (branche
  // parentField de GenericListRow.vue), une liste dans une cellule n'aurait pas de sens.
  one2many: { component: ownedRelationWidget('one2many', true), contexts: ['form'] },
  // Étiquettes + crayon ouvrant la liste en fenêtre : le rendu compact d'une relation possédée,
  // pour les petites relations empilées (volumes horaires annexes d'un enseignant). Le défaut
  // d'une relation possédée dans une fiche est la liste intégrée (GenericForm.vue) ; en cellule
  // de liste, c'est déjà ce rendu (branche parentField de GenericListRow.vue).
  one2many_tags: { component: ownedRelationWidget('one2many_tags', false), contexts: ['form'] },
  // Saisie masquée d'une valeur que le serveur ne renvoie jamais en clair (paramètre secret de la
  // page de réglages, voir SecretField.vue). 'form' uniquement : un secret ne se lit pas en liste.
  secret: { component: SecretField, contexts: ['form'] },
  // 'list' volontairement absent : un champ binaire (avec ou sans widget="image") ne doit jamais
  // afficher son contenu dans une cellule de liste, seulement un badge de présence — voir
  // GenericList.vue, branche type === 'binary'.
  image: { component: ImageField, contexts: ['form'] },
  // Bouton "parcourir/gérer une relation" (one2many ou many2many, jamais many2one) — voir
  // RelationBrowserField.vue. Utilisable en liste ET en formulaire : contrairement à
  // many2many_ordered_list, ce n'est qu'un bouton compact ouvrant une popin, adapté à une cellule
  // de tableau comme à un champ de formulaire.
  relation_browser: { component: RelationBrowserField, contexts: ['list', 'form'] },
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

/** Le libellé d'un champ affiché par ce widget s'aligne-t-il en haut ? (voir labelAlignTop) */
export function widgetAlignsLabelTop(name: string | undefined): boolean {
  return !!(name && REGISTRY[name]?.labelAlignTop);
}
