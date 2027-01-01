import { createApp, h } from 'vue'
import { createPinia } from 'pinia'
import { VueQueryPlugin } from '@tanstack/vue-query'
import { createRouter, createWebHistory, RouterView } from 'vue-router'
import { routes } from './routes'
import DemoBanner from './components/DemoBanner.vue'
import './assets/main.css'
import { gettext, initI18n } from './i18n'
import { applyDatabaseFromUrl, registerServiceWorker } from './services/pwa'
import { installTouchDragBridge } from './utils/touchDragBridge'
import { applyStoredTheme } from './composables/useTheme'
import { QUERY_CLIENT_CONFIG } from './services/queryClientConfig'

// Clic sur une notification (architecture.md § 32.E) : l'adresse peut désigner la base de l'écran.
applyDatabaseFromUrl()
// Thème choisi sur cet appareil (menu du compte), appliqué avant le premier rendu.
applyStoredTheme()

// Routeur limité aux pages "hors application" (sélection de base, authentification, console
// d'administration — voir architecture.md, "Architecture de routage HTTP") : App.vue garde sa
// propre navigation interne (urlState.ts, NotebooksTree.vue), inchangée, montée derrière une route
// générique qui capture tout le reste.
//
// Chaque page, App.vue comprise, est chargée à la demande (audit FRONT-6 point 3) : la page de
// connexion ne télécharge plus toute l'application, ni l'application la console d'instance. Le
// fichier d'entrée ne garde que Vue, le routeur, Pinia, TanStack Query, l'internationalisation et le
// thème (routes.ts, testé).
const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Racine : le bandeau d'instance de démonstration (vide ailleurs, voir DemoBanner.vue), puis
// RouterView. Fonction de rendu plutôt que gabarit : ce build de Vue est "runtime-only", sans
// compilation de gabarit à l'exécution (voir vite.config.ts, alias par défaut de @vitejs/plugin-vue).
const app = createApp({ render: () => [h(DemoBanner), h(RouterView)] })
app.use(router)
app.use(createPinia())
// Cache TanStack Query : données périmées dès leur lecture, métadonnées gardées pour la session
// (services/queryClientConfig.ts, décision n° 19 du suivi de l'audit).
app.use(VueQueryPlugin, { queryClientConfig: QUERY_CLIENT_CONFIG })
// Traductions : `$gettext` & co. dans les gabarits (vue3-gettext, voir i18n.ts).
app.use(gettext)
// Langue de l'interface (voir i18n.ts) : connue avant le montage, les composants rendent
// directement dans la bonne langue.
initI18n().finally(() => app.mount('#app'))
// Application installable (architecture.md § 32.D) : service worker, après le chargement de la page.
registerServiceWorker(__SKOLASTIX_BUILD_ID__)
// Glisser-déposer au doigt (architecture.md § 32.F) : appui long, puis les événements HTML5 habituels.
installTouchDragBridge()
