// Noms des lignes d'une relation possédée (one2many, ex. `repartition_ids` d'un service) : le serveur ne
// les met pas dans `relation_names` (backend/app/core/api/relation_names.py — elles se lisent depuis la
// ressource enfant). Un affichage qui ne montre que leurs noms (cellule « liste » d'un tableau croisé)
// les lit sur la ressource enfant, en une requête pour tous les identifiants (2026-12-31).
import * as api from '../services/api';

export async function readChildRecordNames(
  resource: string,
  ids: Iterable<string | number>,
  signal?: AbortSignal,
): Promise<Record<string, string>> {
  const wanted = [...new Set([...ids].map(Number).filter(Number.isFinite))];
  if (wanted.length === 0) return {};
  const { items } = await api.searchAllGenericList(resource, {
    fields: ['id', 'display_name'],
    domain: [['id', 'in', wanted]],
    signal,
  });
  return Object.fromEntries(items.map((item) => [String(item.id), String(item.display_name ?? item.id)]));
}
