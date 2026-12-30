import { reactive, shallowReactive } from 'vue';

/**
 * Garde des modifications non enregistrées (voir architecture.md § 15.AI).
 *
 * Un formulaire qui sait s'enregistrer lui-même (GenericForm.vue avec `saveHandler`) s'inscrit ici
 * comme « source » : il dit s'il porte une saisie non enregistrée, sait l'enregistrer et sait
 * l'abandonner. Chaque point de navigation de l'application (menu, sélection d'une autre ligne,
 * bouton Retour du navigateur, lien d'un module…) appelle `confirmLeave()` AVANT d'agir :
 * - aucune source modifiée → `true` tout de suite, sans rien afficher ;
 * - sinon la boîte UnsavedChangesDialog.vue propose Enregistrer / Abandonner / Rester. « Enregistrer »
 *   passe par la validation normale du formulaire : si elle échoue (champ obligatoire vide, refus
 *   du serveur), on reste sur la page, les erreurs affichées.
 *
 * Quitter le navigateur (rafraîchissement, fermeture de l'onglet, autre adresse) ne passe par aucun
 * de ces points : seul l'évènement `beforeunload` le permet, et le navigateur y affiche sa propre
 * boîte, au texte imposé, sans bouton « Enregistrer » (voir installBeforeUnloadGuard).
 *
 * Une source « page seule » (`pageOnly`) ne compte que pour la fermeture de la page, jamais pour la
 * navigation dans l'application : c'est le cas d'un calcul fait dans le navigateur (audit
 * d'architecture SEP-1 point 6, useClientSolve.ts), qui survit à un changement d'écran mais meurt avec
 * l'onglet. Rien à enregistrer ni à abandonner : seule la boîte du navigateur s'affiche.
 *
 * État au niveau du module (pas un store Pinia) : un seul registre pour toute l'application, sans
 * dépendance à l'instance Vue — NotebooksTree, GenericList et App.vue l'importent directement.
 */
export interface UnsavedChangesSource {
  isDirty: () => boolean;
  /** Enregistre ; `false` si l'enregistrement n'a pas abouti (validation, erreur serveur). */
  save: () => Promise<boolean>;
  discard: () => void;
  /** Ne compte que pour la fermeture de la page (`beforeunload`), pas pour `confirmLeave()`. */
  pageOnly?: boolean;
}

export type LeaveChoice = 'save' | 'discard' | 'stay';

const sources = shallowReactive(new Set<UnsavedChangesSource>());

/** État de la boîte de confirmation, lu par UnsavedChangesDialog.vue. */
export const unsavedDialogState = reactive<{ open: boolean; saving: boolean }>({ open: false, saving: false });

let resolveChoice: ((choice: LeaveChoice) => void) | null = null;
// Une seule question à la fois : un clic sur une autre ligne déclenche à la fois `row-click` et
// `selection-change` (voir GenericList.vue), qui demandent tous deux confirmation — le second
// appel reçoit la réponse du premier au lieu d'ouvrir une seconde boîte.
let pendingLeave: Promise<boolean> | null = null;

export function registerUnsavedChanges(source: UnsavedChangesSource): () => void {
  sources.add(source);
  return () => { sources.delete(source); };
}

function dirtySources(): UnsavedChangesSource[] {
  return [...sources].filter(source => !source.pageOnly && source.isDirty());
}

export function hasUnsavedChanges(): boolean {
  return dirtySources().length > 0;
}

/** Abandonne toute saisie en cours sans rien demander (ex. : l'enregistrement vient d'être supprimé). */
export function discardUnsavedChanges(): void {
  for (const source of dirtySources()) source.discard();
}

/** Réponse de l'utilisateur dans UnsavedChangesDialog.vue. */
export function answerLeave(choice: LeaveChoice): void {
  resolveChoice?.(choice);
}

async function askAndApply(): Promise<boolean> {
  unsavedDialogState.open = true;
  try {
    const choice = await new Promise<LeaveChoice>(resolve => { resolveChoice = resolve; });
    if (choice === 'stay') return false;
    if (choice === 'discard') {
      discardUnsavedChanges();
      return true;
    }
    unsavedDialogState.saving = true;
    try {
      for (const source of dirtySources()) {
        // Enregistrement refusé : on reste, la boîte se ferme pour laisser voir l'erreur et corriger.
        if (!(await source.save())) return false;
      }
    } finally {
      unsavedDialogState.saving = false;
    }
    return true;
  } finally {
    resolveChoice = null;
    unsavedDialogState.open = false;
  }
}

/** `true` si l'on peut quitter l'écran courant (rien à perdre, ou l'utilisateur a choisi). */
export function confirmLeave(): Promise<boolean> {
  if (pendingLeave) return pendingLeave;
  if (!hasUnsavedChanges()) return Promise.resolve(true);
  pendingLeave = askAndApply().finally(() => { pendingLeave = null; });
  return pendingLeave;
}

/** Quitter la page ferait-il perdre quelque chose (saisie non enregistrée, calcul en cours) ? */
export function hasUnsavedChangesOnPage(): boolean {
  return [...sources].some(source => source.isDirty());
}

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (!hasUnsavedChangesOnPage()) return;
  // Les deux sont nécessaires selon les navigateurs ; le texte affiché reste celui du navigateur.
  event.preventDefault();
  event.returnValue = '';
}

let beforeUnloadInstalled = false;

/** À appeler une fois au démarrage (App.vue) : protège rafraîchissement, fermeture et changement d'adresse. */
export function installBeforeUnloadGuard(): void {
  if (beforeUnloadInstalled) return;
  beforeUnloadInstalled = true;
  window.addEventListener('beforeunload', onBeforeUnload);
}

/** Réservé aux tests : remet le registre à zéro. */
export function resetUnsavedChangesForTests(): void {
  sources.clear();
  pendingLeave = null;
  resolveChoice = null;
  unsavedDialogState.open = false;
  unsavedDialogState.saving = false;
}
