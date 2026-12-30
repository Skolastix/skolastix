// Pages du routeur (voir main.ts) : toutes chargées à la demande, App.vue comprise (audit
// d'architecture FRONT-6 point 3, architecture.md § 15). Un import statique ici ramènerait la page,
// et tout ce qu'elle importe, dans le fichier d'entrée téléchargé par chaque écran.
import type { RouteRecordRaw } from 'vue-router';

export const routes: RouteRecordRaw[] = [
  { path: '/select-database', component: () => import('./pages/SelectDatabase.vue') },
  { path: '/login', component: () => import('./pages/Login.vue') },
  { path: '/login/master', component: () => import('./pages/MasterLogin.vue') },
  { path: '/password-reset/request', component: () => import('./pages/PasswordResetRequest.vue') },
  { path: '/password-reset/confirm', component: () => import('./pages/PasswordResetConfirm.vue') },
  { path: '/password-change', component: () => import('./pages/PasswordChange.vue') },
  { path: '/notifications', component: () => import('./pages/NotificationSettings.vue') },
  { path: '/admin', component: () => import('./pages/AdminConsole.vue') },
  { path: '/:pathMatch(.*)*', component: () => import('./App.vue') },
];
