// ESLint du frontend (audit d'architecture du 2026-12-29, TRANS-2 point 1 ; specs/architecture.md
// § 9.M). Règles recommandées de JavaScript, de TypeScript (typescript-eslint) et de Vue
// (eslint-plugin-vue, jeu « essential » : les erreurs, sans les conventions de présentation), avec
// `any` explicite en avertissement.
//
// La CI ne bloque que les NOUVELLES erreurs et les NOUVEAUX avertissements (le nombre de `any` ne
// doit plus augmenter) : tools/quality/ratchet.py compare le résultat aux compteurs versionnés de
// tools/quality/baselines/eslint.json. Lancer à la main : `npm run lint`.
import js from '@eslint/js'
import globals from 'globals'
import pluginVue from 'eslint-plugin-vue'
import tseslint from 'typescript-eslint'

export default tseslint.config(
  {
    ignores: [
      'dist/**',
      'node_modules/**',
      'test-results/**',
      'playwright-report/**',
      // Binaire WASM du moteur, produit par wasm-bindgen (build_solverforge.sh --wasm).
      'src/modules/timetable_solver/wasm-solver/pkg/**',
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/essential'],
  {
    files: ['**/*.vue'],
    languageOptions: {
      parserOptions: { parser: tseslint.parser },
    },
  },
  {
    // Noms indéfinis : déjà vérifiés par vue-tsc (`npm run typecheck`), qui connaît les types du
    // DOM (`NotificationPermission`…) ; recommandation de typescript-eslint.
    files: ['**/*.ts', '**/*.vue'],
    rules: { 'no-undef': 'off' },
  },
  {
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: { ...globals.browser },
    },
    rules: {
      '@typescript-eslint/no-explicit-any': 'warn',
    },
  },
  {
    // Outils de construction, scripts et tests de bout en bout : exécutés par Node.
    files: ['*.{js,ts,mjs}', 'scripts/**', 'e2e/**'],
    languageOptions: { globals: { ...globals.node } },
  },
  {
    files: ['src/**/workers/**'],
    languageOptions: { globals: { ...globals.worker } },
  },
  {
    // Page de connexion (route `/login`) : un seul mot, qui n'est le nom d'aucun élément HTML ; la
    // documentation la cite par ce nom (architecture.md § 17), un renommage n'apporterait rien.
    // Volet des cours à placer de la grille (Sidebar.vue) : même cas, cité par ce nom dans le code,
    // la feuille de style et les tests (composant remplacé par son nom, `Sidebar: true`).
    files: ['src/pages/Login.vue', 'src/modules/timetable_base/components/Sidebar.vue'],
    rules: { 'vue/multi-word-component-names': 'off' },
  },
)
