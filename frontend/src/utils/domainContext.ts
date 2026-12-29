// Contexte d'évaluation d'un domaine pour une liste multiple (architecture.md § 15.AO) : les
// enregistrements liés d'un champ, lus dans ses options (nom d'usage et `rawData`, l'enregistrement
// complet que fkOptionsCache garde déjà pour l'affichage), et, pour un `any` imbriqué, le contexte
// de la ressource liée, construit à partir de ses propres champs. Rien n'est chargé ici.
import type { DomainContext, RelationLookup } from './domain';

export interface ContextField {
  key: string;
  resource?: string;
  dateTime?: boolean;
  options?: Array<{ value: any; label: string; rawData?: any }>;
}

export type ResolveResourceFields = (resource: string) => ContextField[] | undefined;

// Construit paresseusement : un champ n'est indexé que si un filtre le lit, une seule fois par
// contexte (l'appelant en recrée un à chaque nouveau filtrage, donc jamais de données périmées).
export function buildDomainContext(getFields: () => ContextField[] | undefined, resolveFields?: ResolveResourceFields | null): DomainContext {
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
      if (field?.options) {
        const byId = new Map(field.options.map(o => [o.value, { label: o.label, record: o.rawData }]));
        const resource = field.resource;
        lookup = {
          byId,
          context: resource && resolveFields ? buildDomainContext(() => resolveFields(resource), resolveFields) : undefined,
        };
      }
      lookups.set(key, lookup);
      return lookup;
    },
  };
}
