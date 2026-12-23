// Application installable (PWA) et notifications — architecture.md § 32.D et § 32.E,
// specs/archive/plan_pwa_mobile.md lots 2 et 3.
//
// - registerServiceWorker : enregistre public/sw.js (il ne garde que l'interface, voir son en-tête).
//   L'identifiant de compilation passé dans l'adresse fait installer un nouveau service worker à
//   chaque version, qui vide les caches de la précédente.
// - abonnement de CET appareil aux notifications : la permission n'est demandée que sur un geste de
//   l'utilisateur (page « Notifications »), jamais à l'ouverture.
// - notifyLocally : calcul dans le navigateur (mode client) — le serveur n'en sait rien, c'est
//   l'onglet qui prévient, avec les mêmes préférences que les notifications envoyées par le serveur.
// Sans prise en charge (navigateur ancien, page non sécurisée hors localhost), tout est sans effet.
import { ref } from 'vue';
import { apiFetch } from './api';
import { getSelectedDatabase, setSelectedDatabase } from './dbSession';
import { $gettext } from '../i18n';

export interface PushEventType { code: string; label: string; default: boolean }
export interface PushConfig { enabled: boolean; public_key: string | null; events: PushEventType[] }
export interface PushDevice {
  id: number; endpoint: string; label: string | null; disabled_events: string[];
  created_at: string; last_success_at: string | null;
}

// -- Installation depuis le menu du compte -------------------------------------------------------
// Chrome, Edge et Android proposent l'installation par l'événement `beforeinstallprompt`, que l'on
// garde pour la déclencher au clic. Les autres (Safari, iPhone, Firefox) ne laissent pas un site la
// déclencher : on donne alors la marche à suivre.
interface InstallPromptEvent extends Event { prompt(): Promise<void>; userChoice: Promise<{ outcome: string }> }
const installPrompt = ref<InstallPromptEvent | null>(null);

export function isInstalled(): boolean {
  return typeof window !== 'undefined' && (window.matchMedia?.('(display-mode: standalone)').matches
    || (navigator as Navigator & { standalone?: boolean }).standalone === true);
}

/** Lance l'installation si le navigateur la propose ; sinon rend la marche à suivre pour ce navigateur. */
export async function installApp(): Promise<string | null> {
  const event = installPrompt.value;
  if (event) {
    installPrompt.value = null; // un événement ne sert qu'une fois
    await event.prompt();
    return null;
  }
  const ua = navigator.userAgent;
  if (/iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) {
    return $gettext('Dans Safari : bouton Partager, puis « Sur l\'écran d\'accueil ».');
  }
  if (/Firefox\//.test(ua)) {
    return $gettext('Firefox ne sait pas installer d\'application web : ouvrez Skolastix dans Chrome, Edge ou Safari.');
  }
  if (/Safari\//.test(ua) && !/Chrome\/|Edg\//.test(ua)) {
    return $gettext('Dans Safari : menu Fichier, puis « Ajouter au Dock ».');
  }
  return $gettext('Dans le menu du navigateur, choisissez « Installer l\'application » (ou l\'icône d\'installation de la barre d\'adresse). Si rien n\'est proposé, Skolastix est peut-être déjà installé, ou l\'adresse n\'est pas sécurisée (HTTPS).');
}

export function registerServiceWorker(buildId: string): void {
  if (typeof window !== 'undefined') {
    window.addEventListener('beforeinstallprompt', (event) => {
      event.preventDefault(); // pas de bannière du navigateur : l'entrée du menu suffit
      installPrompt.value = event as InstallPromptEvent;
    });
    window.addEventListener('appinstalled', () => { installPrompt.value = null; });
  }
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  const register = () => {
    navigator.serviceWorker.register(`/sw.js?build=${encodeURIComponent(buildId)}`, { scope: '/' }).catch((error) => {
      console.warn('Service worker non enregistré', error);
    });
  };
  if (document.readyState === 'complete') register();
  else window.addEventListener('load', register, { once: true });
}

/** Clic sur une notification (public/sw.js) : `?skolastix_db=` choisit la base de l'écran ouvert. */
export function applyDatabaseFromUrl(): void {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  const slug = url.searchParams.get('skolastix_db');
  if (!slug) return;
  if (slug !== getSelectedDatabase()) setSelectedDatabase(slug);
  url.searchParams.delete('skolastix_db');
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash);
}

export function pushSupported(): boolean {
  return typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

/** iPhone et iPad : les notifications ne marchent que dans l'application installée sur l'écran d'accueil. */
export function needsHomeScreenInstall(): boolean {
  if (typeof window === 'undefined') return false;
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const standalone = window.matchMedia?.('(display-mode: standalone)').matches || (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return ios && !standalone;
}

/** Libellé lisible de cet appareil (« Chrome sur Android »), modifiable plus tard. */
export function deviceLabel(): string {
  const ua = navigator.userAgent;
  const browser = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Navigateur';
  const system = /Android/.test(ua) ? 'Android' : /iPhone|iPad|iPod/.test(ua) ? 'iOS' : /Windows/.test(ua) ? 'Windows'
    : /Mac OS X/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : '';
  return system ? `${browser} — ${system}` : browser;
}

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(detail?.detail || response.statusText);
  }
  return response.json() as Promise<T>;
}

export async function fetchPushConfig(): Promise<PushConfig> {
  return json(await apiFetch('/api/push/config'));
}

export async function fetchPushDevices(): Promise<PushDevice[]> {
  return json(await apiFetch('/api/push/subscriptions'));
}

export async function currentPushEndpoint(): Promise<string | null> {
  if (!pushSupported()) return null;
  const registration = await navigator.serviceWorker.getRegistration();
  const subscription = await registration?.pushManager.getSubscription();
  return subscription?.endpoint ?? null;
}

function keyBytes(base64url: string): ArrayBuffer {
  const base64 = base64url.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (base64url.length % 4)) % 4);
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0)).buffer;
}

/** Abonne cet appareil (demande la permission au besoin) ou met à jour ses événements décochés. */
export async function subscribeThisDevice(config: PushConfig, disabledEvents?: string[]): Promise<PushDevice> {
  if (!config.public_key) throw new Error('Notifications indisponibles');
  if (Notification.permission !== 'granted' && (await Notification.requestPermission()) !== 'granted') {
    throw new Error('permission-denied');
  }
  const registration = await navigator.serviceWorker.ready;
  const subscription = (await registration.pushManager.getSubscription())
    ?? (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(config.public_key) }));
  const keys = subscription.toJSON().keys || {};
  return json(await apiFetch('/api/push/subscriptions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      endpoint: subscription.endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth },
      label: deviceLabel(), disabled_events: disabledEvents,
    }),
  }));
}

/** Retire un appareil ; si c'est celui-ci, le désabonne aussi auprès du navigateur. */
export async function removePushDevice(device: PushDevice): Promise<void> {
  await json(await apiFetch(`/api/push/subscriptions/${device.id}`, { method: 'DELETE' }));
  if (device.endpoint === (await currentPushEndpoint())) {
    const registration = await navigator.serviceWorker.getRegistration();
    await (await registration?.pushManager.getSubscription())?.unsubscribe();
  }
}

export async function sendTestNotification(): Promise<void> {
  await json(await apiFetch('/api/push/test', { method: 'POST' }));
}

/**
 * Notification affichée par l'onglet lui-même (calcul dans le navigateur) : seulement s'il n'est
 * pas au premier plan, que cet appareil est abonné et que l'événement n'y est pas décoché.
 */
export async function notifyLocally(event: string, title: string, body: string): Promise<void> {
  try {
    if (!pushSupported() || document.visibilityState === 'visible' || Notification.permission !== 'granted') return;
    const endpoint = await currentPushEndpoint();
    if (!endpoint) return;
    const device = (await fetchPushDevices()).find((d) => d.endpoint === endpoint);
    if (!device || device.disabled_events.includes(event)) return;
    const registration = await navigator.serviceWorker.ready;
    await registration.showNotification(title, {
      body, icon: '/icons/icon-192.png', badge: '/icons/icon-192.png', tag: event,
      data: { url: window.location.pathname + window.location.search },
    });
  } catch {
    // Une notification manquée ne doit jamais faire échouer le calcul.
  }
}
