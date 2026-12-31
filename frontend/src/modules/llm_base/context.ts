// Contexte d'exécution des outils de l'assistant (spec §6.D) : lecture des données par le cache
// partagé de l'interface (mêmes clés que les écrans, rechargé seulement s'il est périmé), schéma
// publié, budget de taille.
import { getAppHost, type LlmToolContext } from '../registry';
import { genericCacheKey } from '../../composables/useGenericCache';
import { fetchAllGenericItems, type GenericRecord } from '../../services/api';
import type { OpenApiSpec } from '../../services/resourceSchema';
import { isRecord } from '../../utils/records';
import { assistant } from './state';

/** Jetons → caractères (français, JSON) : estimation prudente. */
const CHARS_PER_TOKEN = 3;
/** Part de la fenêtre de contexte accordée à un résultat d'outil (spec §6.D). */
const RESULT_SHARE = 0.2;
const DEFAULT_WINDOW = 32_768;

export function contextWindow(): number {
  return assistant.status?.context_window || DEFAULT_WINDOW;
}

export function resultBudget(): number {
  return Math.floor(contextWindow() * RESULT_SHARE * CHARS_PER_TOKEN);
}

/** Taille maximale de l'historique envoyé (caractères), le reste étant laissé à la réponse. */
export function historyBudget(): number {
  return Math.floor(contextWindow() * 0.6 * CHARS_PER_TOKEN);
}

/** Une ressource lue par l'assistant reste fraîche une minute : un tour de conversation enchaîne les
 *  outils (et `displayName` relit la ressource à chaque nom), qui reliraient sinon chacun la ressource
 *  entière (cours : plusieurs Mo). Exception aux données périmées dès leur lecture
 *  (services/queryClientConfig.ts, décision n° 19) : rien n'est affiché depuis ce cache, et une
 *  écriture l'invalide toujours. */
const ASSISTANT_READ_STALE_TIME = 60_000;

export async function readAll(resource: string): Promise<GenericRecord[]> {
  const { queryClient } = getAppHost();
  const data = await queryClient.fetchQuery({
    queryKey: genericCacheKey(resource),
    queryFn: ({ signal }) => fetchAllGenericItems(resource, undefined, undefined, { signal }),
    staleTime: ASSISTANT_READ_STALE_TIME,
  });
  return data?.items || [];
}

/** Nom lisible d'un enregistrement, à partir des champs usuels. */
export function labelOf(item: unknown): string | null {
  if (!item || !isRecord(item)) return null;
  const full = [item.first_name, item.last_name].filter(Boolean).join(' ');
  const candidates = [item.name, item.label, item.title, full, item.code, item.display_name];
  const label = candidates.find((value): value is string => typeof value === 'string' && !!value.trim() && !/^\d+$/.test(value.trim()));
  return label ?? (item.id != null ? `#${item.id}` : null);
}

export async function displayName(resource: string, id: number | null | undefined): Promise<string | null> {
  if (id === null || id === undefined) return null;
  try {
    const item = (await readAll(resource)).find((candidate) => candidate.id === id);
    return item ? labelOf(item) : `#${id}`;
  } catch {
    return `#${id}`;
  }
}

/** Schéma publié (traduit dans la langue de l'utilisateur) : celui que l'application a déjà chargé,
 *  partagé par l'hôte (audit FRONT-6 point 2 : plus de second téléchargement pour l'assistant). */
export async function loadSchema(): Promise<OpenApiSpec> {
  return getAppHost().loadUiSchema();
}

export function toolContext(): LlmToolContext {
  return { host: getAppHost(), readAll, displayName, budget: resultBudget() };
}
