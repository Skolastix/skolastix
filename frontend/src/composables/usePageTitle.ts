import { reactive, watchEffect } from 'vue';

/**
 * Titre de l'onglet du navigateur (RGAA 8.6) : « enregistrement — écran — Skolastix », par exemple
 * « 6A — Classes — Skolastix ». La coquille (NotebooksTree.vue) pose l'écran, le formulaire en
 * panneau (GenericForm.vue) l'enregistrement ouvert, les pages hors coquille (connexion…) leur
 * propre nom. Voir architecture.md § 31.
 */
const parts = reactive<{ screen: string; record: string }>({ screen: '', record: '' });
const APP_NAME = 'Skolastix';

let started = false;
function start() {
  if (started || typeof document === 'undefined') return;
  started = true;
  watchEffect(() => {
    document.title = [parts.record, parts.screen, APP_NAME].filter(Boolean).join(' — ');
  });
}

export function setPageScreen(screen: string) {
  start();
  parts.screen = screen;
}

export function setPageRecord(record: string) {
  start();
  parts.record = record;
}
