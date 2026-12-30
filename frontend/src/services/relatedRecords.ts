// Options et enregistrements liés d'une relation, lus à la demande (audit d'architecture FRONT-1,
// SEP-5 temps 1 ; architecture.md § 15.AS).
//
// Avant : chaque écran téléchargeait en entier toutes les ressources liées à ses relations (écran
// Cours › Liste : 30 requêtes, 7,1 Mo), pour remplir les listes de choix. Désormais :
// - **les choix** d'une relation viennent de `name_search` (`GET /api/generic/{ressource}/name_search`,
//   `[[id, nom]]`), page par page, à l'ouverture de la liste et à la frappe ;
// - **le nom** d'une valeur enregistrée vient de la ligne elle-même (`relation_names`, § 18.D) ;
// - **ce que le nom ne dit pas** (couleur d'une étiquette, empreinte d'une vignette, colonnes d'une
//   liste many2many, nom d'une valeur que la ligne ne nomme pas : brouillon d'assistant, valeur par
//   défaut…) se lit par identifiants (`?ids=…&fields=…`), seulement pour les valeurs affichées,
//   en lot : toutes les demandes d'un même tour (une page de liste) partent en une requête par
//   ressource. Un cache par ressource les garde ; une modification de la ressource
//   (`resource:mutated`) le vide.
import { shallowRef } from 'vue';
import { apiFetch, fetchGenericList } from './api';
import { $gettext } from '../i18n';
import type { DomainNode } from '../utils/domain';

/** Choix d'une relation : `[id, nom]` (le `name_search` d'Odoo). */
export type NamePair = [number, string];

/**
 * Recherche par nom (`GET /api/generic/{ressource}/name_search`) : les enregistrements lisibles dont
 * le nom contient chaque mot de `query`, dans l'ordre du modèle, `limit` au plus, restreints par
 * `domain` (domaine Odoo, déjà résolu).
 */
export async function nameSearch(
  resource: string,
  options: { query?: string; limit?: number; domain?: DomainNode | null; signal?: AbortSignal } = {},
): Promise<NamePair[]> {
  const params = new URLSearchParams({ q: options.query ?? '', limit: String(options.limit ?? 8) });
  if (options.domain && options.domain.length) params.set('domain', JSON.stringify(options.domain));
  const response = await apiFetch(`/api/generic/${resource}/name_search?${params.toString()}`, { signal: options.signal });
  if (!response.ok) {
    throw new Error($gettext('Erreur lors du chargement de la ressource %{name}', { name: resource }));
  }
  return response.json();
}

// --- Enregistrements liés, lus par identifiants ---

/** Enregistrement lié lu par identifiant : les champs demandés, son nom et les noms de ses liens. */
export interface RelatedRecordData {
  id?: unknown;
  display_name?: string;
  relation_names?: Record<string, unknown>;
  [key: string]: unknown;
}

type RecordById = Map<string, RelatedRecordData>;

/** Identifiants demandés en une requête au plus (longueur de l'adresse). */
const BATCH_SIZE = 200;

// Enregistrements partiels déjà lus, par ressource puis par identifiant, avec les champs lus.
const records = new Map<string, RecordById>();
const loadedFields = new Map<string, Map<string, Set<string>>>();
// Demandes du tour en cours, par ressource : identifiants et champs.
const pending = new Map<string, { ids: Set<string>; fields: Set<string> }>();
// En vol, par ressource et identifiant : évite de redemander ce qui arrive.
const inFlight = new Map<string, Map<string, Set<string>>>();
let flushScheduled = false;

/** Change à chaque arrivée : les lecteurs (`relatedRecord`) en dépendent, et se recalculent. */
export const relatedRecordsVersion = shallowRef(0);

function isLoaded(resource: string, id: string, field: string): boolean {
  return !!loadedFields.get(resource)?.get(id)?.has(field) || !!inFlight.get(resource)?.get(id)?.has(field);
}

/**
 * Demande les champs `fields` des enregistrements `ids` de `resource` : ceux qui ne sont ni lus ni
 * en cours de lecture partent au prochain tour, en une requête par ressource (en lot). Sans effet
 * sur ce qui est déjà là. `display_name` et `relation_names` arrivent toujours avec.
 */
export function requestRelatedRecords(resource: string | null | undefined, ids: Iterable<unknown>, fields: Iterable<string> = []): void {
  if (!resource) return;
  const wanted = new Set(['display_name', ...fields]);
  for (const raw of ids) {
    if (raw === null || raw === undefined || raw === '') continue;
    const id = String(raw);
    const missing = [...wanted].filter((field) => !isLoaded(resource, id, field));
    if (!missing.length) continue;
    let entry = pending.get(resource);
    if (!entry) {
      entry = { ids: new Set(), fields: new Set() };
      pending.set(resource, entry);
    }
    entry.ids.add(id);
    missing.forEach((field) => entry!.fields.add(field));
  }
  if (pending.size && !flushScheduled) {
    flushScheduled = true;
    queueMicrotask(flushPending);
  }
}

function flushPending(): void {
  flushScheduled = false;
  const batches = [...pending.entries()];
  pending.clear();
  for (const [resource, { ids, fields }] of batches) {
    const idList = [...ids];
    for (let start = 0; start < idList.length; start += BATCH_SIZE) {
      void loadBatch(resource, idList.slice(start, start + BATCH_SIZE), [...fields]);
    }
  }
}

async function loadBatch(resource: string, ids: string[], fields: string[]): Promise<void> {
  const flying = inFlight.get(resource) ?? new Map<string, Set<string>>();
  inFlight.set(resource, flying);
  for (const id of ids) flying.set(id, new Set([...(flying.get(id) ?? []), ...fields]));
  const generation = generations.get(resource) ?? 0;
  let items: RelatedRecordData[] = [];
  try {
    const response = await fetchGenericList(resource, 0, ids.length, undefined, { ids: ids.join(','), fields: fields.join(',') });
    items = response.items || [];
  } catch (error) {
    console.error(`Lecture des enregistrements liés de ${resource} impossible`, error);
  } finally {
    for (const id of ids) flying.delete(id);
  }
  // Ressource modifiée pendant la lecture : la réponse est peut-être périmée, on l'ignore.
  if ((generations.get(resource) ?? 0) !== generation) return;
  const byId = records.get(resource) ?? new Map();
  const loaded = loadedFields.get(resource) ?? new Map<string, Set<string>>();
  records.set(resource, byId);
  loadedFields.set(resource, loaded);
  // Un identifiant absent de la réponse (illisible, supprimé) est noté lu : pas de nouvel essai.
  for (const id of ids) loaded.set(id, new Set([...(loaded.get(id) ?? []), ...fields]));
  for (const item of items) {
    const id = String(item.id);
    const previous = byId.get(id) ?? {};
    byId.set(id, {
      ...previous,
      ...item,
      relation_names: { ...(previous.relation_names || {}), ...(item.relation_names || {}) },
    });
  }
  relatedRecordsVersion.value += 1;
}

/** Enregistrement lié déjà lu (champs partiels), ou undefined ; réactif (`relatedRecordsVersion`). */
export function relatedRecord(resource: string | null | undefined, id: unknown): RelatedRecordData | undefined {
  void relatedRecordsVersion.value;
  if (!resource || id === null || id === undefined) return undefined;
  return records.get(resource)?.get(String(id));
}

// Génération par ressource : une lecture partie avant une modification n'écrit pas son résultat.
const generations = new Map<string, number>();

/** Oublie ce qui a été lu de `resource` (elle a été modifiée) ; les lecteurs redemanderont. */
export function invalidateRelatedRecords(resource: string): void {
  generations.set(resource, (generations.get(resource) ?? 0) + 1);
  const had = records.delete(resource);
  loadedFields.delete(resource);
  inFlight.delete(resource);
  if (had) relatedRecordsVersion.value += 1;
}

/** Remet le cache à zéro (tests, changement de base). */
export function resetRelatedRecords(): void {
  records.clear();
  loadedFields.clear();
  pending.clear();
  inFlight.clear();
  generations.clear();
  relatedRecordsVersion.value += 1;
}

if (typeof window !== 'undefined') {
  window.addEventListener('resource:mutated', (event: Event) => {
    const resource = (event as CustomEvent).detail?.resource_name;
    if (resource) invalidateRelatedRecords(resource);
  });
}
