// Service worker de Skolastix (architecture.md § 32.D, specs/archive/plan_pwa_mobile.md lot 2).
//
// Il ne garde QUE l'interface, jamais une donnée de l'établissement :
//   - /assets/* (noms à empreinte produits par Vite, binaire WASM compris) : en cache au premier
//     usage, puis servis depuis le cache — un fichier à empreinte ne change jamais ;
//   - navigation (index.html et routes de l'application) : TOUJOURS le réseau, la page de repli
//     /offline.html seulement s'il ne répond pas. Une nouvelle version déployée est donc prise dès
//     le chargement suivant : jamais d'ancienne interface face à un nouveau serveur ;
//   - /api/* et tout le reste : non interceptés (le navigateur fait comme sans service worker).
//
// Écrit à la main, sans outil de génération : il n'a rien à précharger que la page de repli et ses
// icônes. La version des caches est l'identifiant de compilation passé dans l'adresse du script
// (`/sw.js?build=…`, services/pwa.ts) : une nouvelle version vide les caches de la précédente.
const CACHE_VERSION = new URL(self.location.href).searchParams.get('build') || 'dev';
const SHELL_CACHE = `skolastix-shell-${CACHE_VERSION}`;
const ASSETS_CACHE = `skolastix-assets-${CACHE_VERSION}`;
const OFFLINE_URL = '/offline.html';
const SHELL_FILES = [OFFLINE_URL, '/favicon.svg', '/icons/icon-192.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_FILES)));
  // Rien à garder de la version précédente (la navigation ne passe jamais par le cache) : la
  // nouvelle prend la main tout de suite.
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = new Set([SHELL_CACHE, ASSETS_CACHE]);
    for (const name of await caches.keys()) {
      if (name.startsWith('skolastix-') && !keep.has(name)) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(async () => (await caches.match(OFFLINE_URL)) || Response.error()));
    return;
  }

  if (url.pathname.startsWith('/assets/')) {
    event.respondWith((async () => {
      const cache = await caches.open(ASSETS_CACHE);
      const cached = await cache.match(request);
      if (cached) return cached;
      const response = await fetch(request);
      if (response.ok) cache.put(request, response.clone());
      return response;
    })());
  }
});

// -- Notifications Web Push (architecture.md § 32.E, specs/archive/plan_pwa_mobile.md lot 3) -------------------
// Le message est chiffré de bout en bout : le service de notification n'en voit que la taille.
// Contenu : { title, body, path, db, event }. Rien n'est affiché si une fenêtre de Skolastix est au
// premier plan : l'écran dit déjà ce qui vient de se passer (calcul terminé…).

self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : '' };
  }
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    if (windows.some((client) => client.focused && client.visibilityState === 'visible')) return;
    await self.registration.showNotification(data.title || 'Skolastix', {
      body: data.body || '',
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      tag: data.event || undefined,
      lang: 'fr',
      data: { url: notificationUrl(data) },
    });
  })());
});

// Ouvre l'écran de la notification, dans sa base (paramètre `skolastix_db`, lu par services/pwa.ts) ;
// réutilise une fenêtre de Skolastix déjà ouverte.
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL((event.notification.data && event.notification.data.url) || '/', self.location.origin).href;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    const existing = windows.find((client) => new URL(client.url).origin === self.location.origin);
    if (existing) {
      await existing.focus();
      return existing.navigate(url);
    }
    return self.clients.openWindow(url);
  })());
});

function notificationUrl(data) {
  const path = typeof data.path === 'string' && data.path.startsWith('/') ? data.path : '/';
  if (!data.db) return path;
  const url = new URL(path, self.location.origin);
  url.searchParams.set('skolastix_db', data.db);
  return url.pathname + url.search;
}
