// Contexte d'évaluation d'un domaine pour une liste multiple (architecture.md § 15.AO) : les
// enregistrements liés d'un champ — ceux de ses options quand l'appelant en fournit (nom d'usage
// et `rawData`), sinon ceux que `recordsOf` donne pour sa ressource (lus à la demande pour un
// sous-filtre `any`, GenericList.vue ; plus de ressource liée préchargée, audit FRONT-1) — et, pour
// un `any` imbriqué, le contexte de la ressource liée, construit à partir de ses propres champs.
// Rien n'est chargé ici. Le nom d'une valeur, pour `ilike`, est aussi lu dans la ligne
// (`relation_names`, utils/domain.ts).
import type { DomainContext, RelationLookup } from './domain';

export interface ContextField {
  key: string;
  resource?: string;
  dateTime?: boolean;
  options?: Array<{ value: any; label: string; rawData?: any }>;
}

export type ResolveResourceFields = (resource: string) => ContextField[] | undefined;
/** Enregistrements déjà lus d'une ressource (complets), ou undefined. */
export type RecordsOf = (resource: string) => Array<{ id?: unknown; display_name?: unknown }> | undefined;

// Construit paresseusement : un champ n'est indexé que si un filtre le lit, une seule fois par
// contexte (l'appelant en recrée un à chaque nouveau filtrage, donc jamais de données périmées).
export function buildDomainContext(
  getFields: () => ContextField[] | undefined,
  resolveFields?: ResolveResourceFields | null,
  recordsOf?: RecordsOf | null,
): DomainContext {
  const lookups = new Map<string, RelationLookup | undefined>();
  let fields: ContextField[] | undefined;
  let fieldsRead = false;
  const fieldsOnce = () => {
    if (!fieldsRead) {
      fields = getFields();
      fieldsRead = true;
    }
    return fields;
  };
  return {
    isDateTime(key: string) {
      return fieldsOnce()?.find(f => f.key === key)?.dateTime === true;
    },
    relation(key: string) {
      if (lookups.has(key)) return lookups.get(key);
      const field = fieldsOnce()?.find(f => f.key === key);
      let lookup: RelationLookup | undefined;
      const resource = field?.resource;
      const records = !field?.options?.length && resource ? recordsOf?.(resource) : undefined;
      const byId = field?.options?.length
        ? new Map(field.options.map(o => [o.value, { label: o.label, record: o.rawData }]))
        : records
          ? new Map(records.map(record => [record.id, { label: String(record.display_name ?? record.id), record }]))
          : undefined;
      if (byId) {
        lookup = {
          byId,
          context: resource && resolveFields ? buildDomainContext(() => resolveFields(resource), resolveFields, recordsOf) : undefined,
        };
      }
      lookups.set(key, lookup);
      return lookup;
    },
  };
}
