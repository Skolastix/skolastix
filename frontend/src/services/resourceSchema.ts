// Lecture du schéma publié des ressources (audit d'architecture GEN-2, architecture.md § 15.AS) :
// un seul service, typé, à la place du motif recopié dans chaque composant
// (`schemas[`${resource}_CreatePayload`]` puis `anyOf.find(o => o.resource)`) et de l'injection non
// typée `inject<any>('openApiSpec')`.
//
// Le schéma lui-même est chargé une fois par page (services/uiSchema.ts, audit FRONT-6 point 2) ;
// App.vue le pose ici (`provideResourceSchema`), les composants le lisent par `useResourceSchema()`,
// le code hors composant (outils de l'assistant) par les fonctions pures exportées.
//
// Le contrat du serveur (core/api/generic.py) est interprété ICI seulement :
// - un champ facultatif est publié par Pydantic en `anyOf: [{…}, {type: 'null'}]` : son type, son
//   format et sa ressource liée sont dans la branche non nulle ;
// - `resource` nomme la ressource liée d'une relation ; `options`, les valeurs d'une liste fixe ;
//   `ui_type`, le type d'interface quand il diffère du type JSON (durée, couleur, texte riche…).
import { computed, inject, provide, shallowRef, watch, type InjectionKey, type Ref } from 'vue';

/** Valeur d'une liste fixe publiée (`options` d'un champ). */
export interface SchemaOption {
  value: string | number;
  label: string;
  [key: string]: unknown;
}

/** Propriété d'un schéma publié (sous-ensemble lu par l'interface ; le reste est libre). */
export interface SchemaProperty {
  type?: string;
  format?: string;
  title?: string;
  resource?: string;
  ui_type?: string;
  widget?: string;
  list_width?: number;
  options?: SchemaOption[];
  anyOf?: SchemaProperty[];
  hidden?: boolean;
  default?: unknown;
  [key: string]: unknown;
}

/** Schéma d'objet publié (`<ressource>_CreatePayload`, `_ReadPayload`…). */
export interface ObjectSchema {
  properties?: Record<string, SchemaProperty>;
  required?: string[];
  /** false : la ressource ne se duplique pas (architecture.md § 15.AM). */
  copyable?: boolean;
  [key: string]: unknown;
}

/** Schéma de l'interface (`/api/ui/schema`), au format OpenAPI. */
export interface OpenApiSpec {
  components?: { schemas?: Record<string, ObjectSchema> };
  paths?: Record<string, unknown>;
  [key: string]: unknown;
}

/** Les quatre schémas publiés par ressource (core/api/generic.py). */
export type SchemaKind = 'CreatePayload' | 'ReadPayload' | 'UpdatePayload' | 'ListRow';

/** Schéma `<ressource>_<kind>`, ou undefined. */
export function schemaOf(spec: OpenApiSpec | null | undefined, resource: string | null | undefined, kind: SchemaKind = 'CreatePayload'): ObjectSchema | undefined {
  if (!resource) return undefined;
  return spec?.components?.schemas?.[`${resource}_${kind}`];
}

/** Branche non nulle d'un champ facultatif (`anyOf`), ou le champ lui-même. */
export function nonNullBranch(prop: SchemaProperty | null | undefined): SchemaProperty | undefined {
  if (!prop) return undefined;
  if (!prop.anyOf) return prop;
  return prop.anyOf.find((branch) => branch.type && branch.type !== 'null') || prop.anyOf.find((branch) => branch.type !== 'null') || prop.anyOf[0];
}

/** Ressource liée d'une relation (à la racine ou dans une branche `anyOf`), sinon undefined. */
export function relationTarget(prop: SchemaProperty | null | undefined): string | undefined {
  if (!prop) return undefined;
  return prop.resource || prop.anyOf?.find((branch) => branch.resource)?.resource;
}

/** Type et format JSON d'un champ, déballés d'un `anyOf` (un `date` facultatif garde son format). */
export function jsonTypeOf(prop: SchemaProperty | null | undefined): { type?: string; format?: string } {
  if (!prop) return {};
  if (prop.type) return { type: prop.type, format: prop.format };
  const branch = prop.anyOf?.find((o) => o.type && o.type !== 'null');
  return { type: branch?.type, format: prop.format || branch?.format };
}

/**
 * Type d'interface d'un champ (celui de `FormField.type`) : `text`, `number`, `boolean`, `date`,
 * `select` (liste fixe ou relation simple), `multiselect` (relation multiple, ou choix multiple
 * déclaré), ou le `ui_type` publié (durée, couleur, temps…). `resource` : la ressource liée.
 */
export function interfaceTypeOf(prop: SchemaProperty): { type: string; resource?: string; format?: string } {
  const { type: baseType, format } = jsonTypeOf(prop);
  const resource = relationTarget(prop);
  let type = prop.ui_type || baseType || 'text';
  if (type === 'string') type = 'text';
  else if (type === 'integer' || type === 'number') type = 'number';
  if (type === 'text' && format === 'date') type = 'date';
  if (resource) type = type === 'array' || type === 'multiselect' ? 'multiselect' : 'select';
  else if (prop.options && type !== 'multiselect' && type !== 'time') type = 'select';
  return { type, resource, format };
}

/** Relations d'une ressource : clé du champ et ressource liée. */
export function relationFieldsOf(schema: ObjectSchema | undefined): Array<{ key: string; resource: string }> {
  return Object.entries(schema?.properties || {}).flatMap(([key, prop]) => {
    const resource = relationTarget(prop);
    return resource ? [{ key, resource }] : [];
  });
}

/** Service de lecture du schéma, partagé par l'application (voir `useResourceSchema`). */
export interface ResourceSchema {
  /** Le schéma chargé (null tant qu'il ne l'est pas). */
  readonly spec: Readonly<Ref<OpenApiSpec | null>>;
  /** Le schéma est-il chargé ? */
  readonly loaded: Readonly<Ref<boolean>>;
  schema(resource: string | null | undefined, kind?: SchemaKind): ObjectSchema | undefined;
  properties(resource: string | null | undefined, kind?: SchemaKind): Record<string, SchemaProperty>;
  property(resource: string | null | undefined, key: string, kind?: SchemaKind): SchemaProperty | undefined;
  /** Champs qu'une ligne de la route de liste peut porter (projection `?fields=`) : le schéma de
   *  ligne (`_ListRow`, sans colonne binaire) quand le modèle en a un, sinon celui de lecture. */
  listProperties(resource: string | null | undefined): Record<string, SchemaProperty>;
  /** Ressource liée d'un champ (`kind` : schéma de création par défaut). */
  relationOf(resource: string | null | undefined, key: string, kind?: SchemaKind): string | undefined;
  relationFields(resource: string | null | undefined, kind?: SchemaKind): Array<{ key: string; resource: string }>;
  /** La ressource se duplique-t-elle (pas de `copyable: false` publié) ? */
  isCopyable(resource: string | null | undefined): boolean;
  /** Le serveur cherche-t-il dans la ressource (domaine, ordre, `read_group`) ? Faux pour une
   *  ressource virtuelle (TRMD, lignes de qualité…), qui calcule ses lignes elle-même : ses listes
   *  restent une source « mémoire » (composables/listData.ts). */
  isSearchable(resource: string | null | undefined): boolean;
}

/** La ressource a-t-elle la route `read_group` (publiée pour les seuls modèles réels) ? */
export function isSearchableResource(spec: OpenApiSpec | null | undefined, resource: string | null | undefined): boolean {
  return !!resource && !!spec?.paths?.[`/api/generic/${resource}/read_group`];
}

export function createResourceSchema(spec: Ref<OpenApiSpec | null>): ResourceSchema {
  const schema = (resource: string | null | undefined, kind: SchemaKind = 'CreatePayload') => schemaOf(spec.value, resource, kind);
  return {
    spec,
    loaded: computed(() => !!spec.value),
    schema,
    properties: (resource, kind) => schema(resource, kind)?.properties || {},
    property: (resource, key, kind) => schema(resource, kind)?.properties?.[key],
    listProperties: (resource) => (schema(resource, 'ListRow') ?? schema(resource, 'ReadPayload'))?.properties || {},
    relationOf: (resource, key, kind) => relationTarget(schema(resource, kind)?.properties?.[key]),
    relationFields: (resource, kind) => relationFieldsOf(schema(resource, kind)),
    isCopyable: (resource) => schema(resource)?.copyable !== false,
    isSearchable: (resource) => isSearchableResource(spec.value, resource),
  };
}

/** Clé d'injection typée du service (posée par App.vue). */
export const RESOURCE_SCHEMA_KEY: InjectionKey<ResourceSchema> = Symbol('resourceSchema');

/** Pose le service pour les descendants ; rend le service, pour l'appelant. */
export function provideResourceSchema(spec: Ref<OpenApiSpec | null>): ResourceSchema {
  const service = createResourceSchema(spec);
  provide(RESOURCE_SCHEMA_KEY, service);
  return service;
}

/** Le service de schéma ; hors de l'application (test isolé), un service sans schéma. */
export function useResourceSchema(): ResourceSchema {
  return inject(RESOURCE_SCHEMA_KEY, null) ?? createResourceSchema(shallowRef<OpenApiSpec | null>(null));
}

/**
 * Attente du schéma : un composant qui décide, au montage, entre le serveur et la mémoire
 * (`isSearchable`) attend qu'il soit chargé — sans quoi il prendrait une ressource réelle pour une
 * ressource virtuelle et la téléchargerait entière. Hors de l'application (aucun service posé :
 * tests, aperçus), tout de suite.
 */
export function useSchemaReady(): () => Promise<void> {
  const provided = inject(RESOURCE_SCHEMA_KEY, null);
  return () => {
    if (!provided || provided.loaded.value) return Promise.resolve();
    return new Promise((resolve) => {
      const stop = watch(provided.loaded, (loaded) => {
        if (!loaded) return;
        stop();
        resolve();
      });
    });
  };
}
