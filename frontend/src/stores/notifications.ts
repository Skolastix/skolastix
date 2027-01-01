import { defineStore } from 'pinia';
import { ref } from 'vue';
import { errorMessage } from '../services/apiError';
import { runErrorBehavior } from '../services/errorBehaviors';

// Store partagé pour le système de notifications (boîte rouge/verte en bas à droite, rendue par
// App.vue) — auparavant un état local à App.vue, donc inatteignable depuis un composant qui n'a
// pas App.vue comme parent direct (ex: GenericListModal.vue, monté depuis GenericList.vue).
export interface NotificationAction {
  label: string;
  handler: () => void;
}

export interface Notification {
  id: number;
  type: 'success' | 'error' | 'info';
  message: string;
  // Bouton d'action (« Annuler » d'un retrait, voir architecture.md § 31.E) : un clic l'exécute
  // puis ferme la notification.
  action?: NotificationAction;
}

// Durée d'affichage d'une notification de succès ou d'information ; plus longue quand elle porte
// une action, pour laisser le temps de l'atteindre au clavier (RGAA 13.1).
const DURATION_MS = 4500;
const DURATION_WITH_ACTION_MS = 10000;

export const useNotificationStore = defineStore('notifications', () => {
  const notifications = ref<Notification[]>([]);
  let nextId = 0;

  function removeNotification(id: number) {
    notifications.value = notifications.value.filter(n => n.id !== id);
  }

  function showNotification(type: Notification['type'], message: string, options: { action?: NotificationAction } = {}): number {
    const id = ++nextId;
    notifications.value.push({ id, type, message, ...(options.action ? { action: options.action } : {}) });
    if (type !== 'error') {
      setTimeout(() => removeNotification(id), options.action ? DURATION_WITH_ACTION_MS : DURATION_MS);
    }
    return id;
  }

  /** Erreur d'une action (audit SEP-6 point 4) : le comportement enregistré pour son code s'il y en
   *  a un (fenêtre de conflit, rechargement… — services/errorBehaviors.ts), sinon son message. Rend
   *  l'identifiant de la notification, ou `null` si l'erreur a été prise en charge autrement. */
  function showError(error: unknown, fallback: string): number | null {
    if (runErrorBehavior(error)) return null;
    return showNotification('error', errorMessage(error, fallback));
  }

  function runAction(id: number) {
    const notification = notifications.value.find(n => n.id === id);
    removeNotification(id);
    notification?.action?.handler();
  }

  return { notifications, showNotification, showError, removeNotification, runAction };
});
