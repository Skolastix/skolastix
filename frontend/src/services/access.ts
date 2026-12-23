import { apiFetch } from './api';

// Droits de l'utilisateur connecté sur une ressource (GET /api/ui/access, voir architecture.md
// § 31.E). Lus par les widgets de relation pour masquer d'office ce que l'utilisateur ne pourrait
// pas faire (« Créer « xxx » », « Créer et modifier… », ouverture de la fiche liée). Simple
// affichage : le moteur de droits du serveur reste seul juge à l'écriture.
export interface ResourceAccess {
  read: boolean;
  write: boolean;
  create: boolean;
  unlink: boolean;
}

// Tout permis : ce que l'on suppose tant que la réponse n'est pas arrivée ou si l'appel échoue
// (l'écriture refusée par le serveur reste signalée par sa notification d'erreur habituelle).
export const FULL_ACCESS: ResourceAccess = Object.freeze({ read: true, write: true, create: true, unlink: true });

// Un appel par ressource et par session de page : les droits ne changent pas sans reconnexion.
const cache = new Map<string, Promise<ResourceAccess>>();

export function fetchResourceAccess(resource: string): Promise<ResourceAccess> {
  let pending = cache.get(resource);
  if (!pending) {
    pending = apiFetch(`/api/ui/access?resources=${encodeURIComponent(resource)}`)
      .then(r => (r.ok ? r.json() : {}))
      .then((data: Record<string, ResourceAccess>) => data[resource] ?? FULL_ACCESS)
      .catch(() => FULL_ACCESS);
    cache.set(resource, pending);
  }
  return pending;
}

export function resetResourceAccessForTests(): void {
  cache.clear();
}
