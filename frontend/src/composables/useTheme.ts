import { ref } from 'vue';

// Thème de l'interface (tokens.css : clair par défaut, `[data-theme="dark"]`, `[data-theme="strict"]`
// à fort contraste), choisi dans le menu du compte (AccountMenu.vue) et mémorisé sur l'appareil :
// c'est un réglage d'affichage de ce poste, comme la largeur du menu, pas une donnée du compte.

export const THEMES = ['light', 'dark', 'strict'] as const;
export type Theme = typeof THEMES[number];

const STORAGE_KEY = 'skolastix.theme';
const theme = ref<Theme>('light');

function readStoredTheme(): Theme {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return (THEMES as readonly string[]).includes(stored ?? '') ? stored as Theme : 'light';
  } catch {
    return 'light'; // stockage refusé (navigation privée stricte)
  }
}

function applyTheme(value: Theme) {
  if (value === 'light') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', value);
}

/** Au démarrage (main.ts) : le thème mémorisé, avant le premier rendu. */
export function applyStoredTheme(): void {
  theme.value = readStoredTheme();
  applyTheme(theme.value);
}

export function setTheme(value: Theme): void {
  theme.value = value;
  applyTheme(value);
  try {
    localStorage.setItem(STORAGE_KEY, value);
  } catch {
    // Non mémorisé : le thème reste appliqué jusqu'au prochain chargement.
  }
}

export function useTheme() {
  return { theme, setTheme };
}
