import { reactive } from 'vue';

// Confirmation à l'enregistrement (architecture.md, « Confirmation à l'enregistrement ») : un modèle
// qui déclare `save_confirmations(db, vals)` côté serveur fait répondre 409 à l'appel générique de
// modification, avec les effets à confirmer (`confirmation_required`). services/api.ts
// (updateGenericItem) ouvre alors cette boîte, montée une fois dans App.vue
// (SaveConfirmationDialog.vue), puis rejoue l'enregistrement avec les choix faits — toute
// modification générique en profite (formulaire, liste, widgets), sans code propre à un écran.

export interface SaveConfirmationChoice {
  value: string;
  label: string;
}

export interface SaveConfirmationItem {
  key: string;
  label: string;
  detail?: string;
  choices: SaveConfirmationChoice[];
  default: string;
}

export interface SaveConfirmationSpec {
  title?: string;
  message?: string;
  items: SaveConfirmationItem[];
}

export const saveConfirmationState = reactive<{
  open: boolean;
  spec: SaveConfirmationSpec | null;
  answers: Record<string, string>;
}>({ open: false, spec: null, answers: {} });

let pendingResolve: ((answers: Record<string, string> | null) => void) | null = null;

/** Ouvre la boîte ; résout avec les choix, ou null si l'utilisateur annule. */
export function askSaveConfirmation(spec: SaveConfirmationSpec): Promise<Record<string, string> | null> {
  if (pendingResolve) pendingResolve(null);
  saveConfirmationState.spec = spec;
  saveConfirmationState.answers = Object.fromEntries(spec.items.map(item => [item.key, item.default]));
  saveConfirmationState.open = true;
  return new Promise(resolve => {
    pendingResolve = resolve;
  });
}

export function answerSaveConfirmation(confirmed: boolean) {
  const resolve = pendingResolve;
  pendingResolve = null;
  const answers = { ...saveConfirmationState.answers };
  saveConfirmationState.open = false;
  saveConfirmationState.spec = null;
  if (resolve) resolve(confirmed ? answers : null);
}
