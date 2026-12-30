import { ref } from 'vue';

// Nouvelle version de l'application (audit d'architecture SEP-3 point 3, avancé avec SEP-1) : le
// serveur annonce sur chaque réponse d'API l'identifiant de la compilation de l'interface qu'il sert
// (`X-Skolastix-Build`, backend/app/core/build_id.py) ; apiFetch le compare au nôtre
// (`__SKOLASTIX_BUILD_ID__`, frontend/build-constants.ts). Un onglet ouvert avant une mise à jour
// garde son ancien JavaScript et son ancien moteur WASM : l'écart fait afficher le bandeau
// « Recharger » (components/NewVersionBanner.vue), et le calcul dans le navigateur attend le
// rechargement. Le refus du serveur pour un moteur périmé (409 `SOLVER_ENGINE_OUTDATED`) mène au
// même bandeau. Pas d'en-tête (développement sous Vite) : rien à comparer.
export const newVersionAvailable = ref(false);

export const BUILD_HEADER = 'X-Skolastix-Build';

/** Compare l'identifiant de compilation annoncé par le serveur au nôtre. */
export function checkServerBuild(serverBuild: string | null): void {
  if (serverBuild && serverBuild !== __SKOLASTIX_BUILD_ID__) newVersionAvailable.value = true;
}

/** Le serveur a refusé notre moteur de calcul (`SOLVER_ENGINE_OUTDATED`). */
export function markNewVersionAvailable(): void {
  newVersionAvailable.value = true;
}

/** « Recharger » : le service worker purge déjà ses caches à chaque version (services/pwa.ts). */
export function reloadApplication(): void {
  window.location.reload();
}
