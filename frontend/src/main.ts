import { createApp, h } from 'vue'
import { createPinia } from 'pinia'
import { VueQueryPlugin } from '@tanstack/vue-query'
import { createRouter, createWebHistory, RouterView } from 'vue-router'
import App from './App.vue'
import SelectDatabase from './pages/SelectDatabase.vue'
import Login from './pages/Login.vue'
import MasterLogin from './pages/MasterLogin.vue'
import AdminConsole from './pages/AdminConsole.vue'
import PasswordResetRequest from './pages/PasswordResetRequest.vue'
import PasswordResetConfirm from './pages/PasswordResetConfirm.vue'
import PasswordChange from './pages/PasswordChange.vue'
import NotificationSettings from './pages/NotificationSettings.vue'
import DemoBanner from './components/DemoBanner.vue'
import './assets/main.css'
import { gettext, initI18n } from './i18n'
import { applyDatabaseFromUrl, registerServiceWorker } from './services/pwa'
import { installTouchDragBridge } from './utils/touchDragBridge'
import { applyStoredTheme } from './composables/useTheme'

// Clic sur une notification (architecture.md § 32.E) : l'adresse peut désigner la base de l'écran.
applyDatabaseFromUrl()
// Thème choisi sur cet appareil (menu du compte), appliqué avant le premier rendu.
applyStoredTheme()

// Routeur limité aux pages "hors application" (sélection de base, authentification, console
// d'administration — voir architecture.md, "Architecture de routage HTTP") : App.vue garde sa
// propre navigation interne (urlState.ts, NotebooksTree.vue), inchangée, montée derrière une route
// générique qui capture tout le reste.
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/select-database', component: SelectDatabase },
    { path: '/login', component: Login },
    { path: '/login/master', component: MasterLogin },
    { path: '/password-reset/request', component: PasswordResetRequest },
    { path: '/password-reset/confirm', component: PasswordResetConfirm },
    { path: '/password-change', component: PasswordChange },
    { path: '/notifications', component: NotificationSettings },
    { path: '/admin', component: AdminConsole },
    { path: '/:pathMatch(.*)*', component: App },
  ],
})

// Racine : le bandeau d'instance de démonstration (vide ailleurs, voir DemoBanner.vue), puis
// RouterView. Fonction de rendu plutôt que gabarit : ce build de Vue est "runtime-only", sans
// compilation de gabarit à l'exécution (voir vite.config.ts, alias par défaut de @vitejs/plugin-vue).
const app = createApp({ render: () => [h(DemoBanner), h(RouterView)] })
app.use(router)
app.use(createPinia())
app.use(VueQueryPlugin, {
  queryClientConfig: {
    defaultOptions: {
      queries: {
        staleTime: 60 * 1000, // 1 minute
        refetchOnWindowFocus: false,
      },
    },
  },
})
// Traductions : `$gettext` & co. dans les gabarits (vue3-gettext, voir i18n.ts).
app.use(gettext)
// Langue de l'interface (voir i18n.ts) : connue avant le montage, les composants rendent
// directement dans la bonne langue.
initI18n().finally(() => app.mount('#app'))
// Application installable (architecture.md § 32.D) : service worker, après le chargement de la page.
registerServiceWorker(__SKOLASTIX_BUILD_ID__)
// Glisser-déposer au doigt (architecture.md § 32.F) : appui long, puis les événements HTML5 habituels.
installTouchDragBridge()
