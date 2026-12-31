// Outils génériques de l'assistant (spec §6.E), valables pour tout objet présent ou à venir : ils
// s'appuient sur le schéma publié et sur le cache partagé des données, avec les droits de
// l'utilisateur. Lecture seule.
import type { LlmTool, LlmToolContext } from '../../registry';
import { DOMAIN_OPERATORS, evaluateDomain, type DomainNode } from '../../../utils/domain';
import { labelOf, loadSchema } from '../context';
import { richTextToPlain } from '../../../utils/richText';
import { loadScreens, screenForResource } from '../screens';
import { nonNullBranch, relationTarget, schemaOf } from '../../../services/resourceSchema';
import type { GenericRecord } from '../../../services/api';
import { isRecord } from '../../../utils/records';

/** Objets jamais proposés à l'assistant : comptes, droits, filtres personnels, assistants (spec §6.E). */
const EXCLUDED = new Set(['users', 'res_groups', 'ir_model_access', 'user_identity_providers', 'password_reset_tokens', 'custom_filters']);
const TECHNICAL_FIELDS = new Set(['display_name', 'create_user_id', 'write_user_id', 'create_date', 'write_date']);
const DEFAULT_FIELD_COUNT = 12;
const MAX_RELATED_NAMES = 20;

// Durées (champs publiés avec ui_type "duration", stockés en minutes) : toujours présentées au modèle
// en heures, dans les valeurs lues, les filtres et les agrégats — un TRMD, un service ou un cours se
// lisent en heures, et le modèle n'a pas à convertir (source d'erreurs). Le nom technique d'un tel
// champ peut finir par « _minutes » : `unit` et `durations_in_hours` le signalent.
const HOURS_NOTE = 'Durées en heures (même si le nom du champ finit par _minutes).';

export function minutesToHours(value: unknown): unknown {
  return typeof value === 'number' ? Math.round((value / 60) * 100) / 100 : value;
}

function hoursToMinutes(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(hoursToMinutes);
  return typeof value === 'number' ? Math.round(value * 60) : value;
}

function durationFields(fieldNames: Iterable<string>, fields: Map<string, FieldInfo>): string[] {
  return [...fieldNames].filter((name) => fields.get(name)?.type === 'duration');
}

export interface FieldInfo {
  name: string;
  label: string;
  type: string;
  /** Texte mis en forme : valeur présentée en texte brut (richTextToPlain). */
  richText?: boolean;
  resource?: string;
  values?: unknown[];
  options?: { value: unknown; label: string }[];
  help?: string;
  /** « heures » pour une durée (valeurs converties depuis les minutes stockées). */
  unit?: string;
}


/** Ressources lisibles par l'API générique (hors exclusions). */
export async function genericResources(): Promise<string[]> {
  const schema = await loadSchema();
  const resources = new Set<string>();
  for (const path of Object.keys(schema?.paths || {})) {
    const match = /^\/api\/generic\/([a-z0-9_]+)$/.exec(path);
    const operations = schema.paths?.[path];
    if (match && isRecord(operations) && operations.get && !EXCLUDED.has(match[1]) && !match[1].startsWith('wizard_')) resources.add(match[1]);
  }
  return [...resources].sort();
}

export async function describeFields(resource: string): Promise<FieldInfo[]> {
  if (EXCLUDED.has(resource)) throw new Error(`Ressource non accessible à l'assistant : ${resource}.`);
  const schema = await loadSchema();
  const schemas = schema?.components?.schemas || {};
  const read = schemaOf(schema, resource, 'ReadPayload');
  if (!read?.properties) throw new Error(`Ressource inconnue : ${resource}. Utilisez list_resources.`);
  return Object.entries(read.properties)
    .filter(([name, prop]) => !TECHNICAL_FIELDS.has(name) && prop?.hidden !== true)
    .map(([name, prop]) => {
      const base = nonNullBranch(prop);
      let values: unknown[] | undefined;
      const firstAllOf = Array.isArray(prop.allOf) ? prop.allOf[0] : undefined;
      const ref = base?.$ref || prop?.$ref || (isRecord(firstAllOf) ? firstAllOf.$ref : undefined);
      if (typeof ref === 'string') {
        const refEnum = schemas[ref.split('/').pop() || '']?.enum;
        values = Array.isArray(refEnum) ? refEnum : undefined;
      }
      if (Array.isArray(base?.enum)) values = base.enum;
      const isDuration = (prop.ui_type || base?.ui_type) === 'duration';
      const type = isDuration ? 'duration' : values ? 'enum' : base?.type === 'array' ? 'array' : base?.type || 'string';
      const info: FieldInfo = { name, label: prop.title || name, type };
      if (isDuration) info.unit = 'heures';
      // Texte mis en forme (ui_type « richtext ») : un texte pour les filtres, lu sans balises.
      if ((prop.ui_type || base?.ui_type) === 'richtext') info.richText = true;
      const target = relationTarget(prop);
      if (target) info.resource = target;
      if (values) info.values = values;
      if (typeof prop.help === 'string' && prop.help) info.help = prop.help;
      // Libellés des valeurs d'une liste (« UNPLACED » → « Non placé »), quand le modèle les publie.
      if (Array.isArray(prop.options)) info.options = prop.options.map((option) => ({ value: option.value, label: option.label }));
      return info;
    });
}

function checkDomain(domain: unknown, fields: Map<string, FieldInfo>): DomainNode {
  if (domain === undefined || domain === null) return [];
  if (!Array.isArray(domain)) throw new Error('Le domaine doit être une liste (notation Odoo), par exemple [["status", "=", "UNPLACED"]].');
  for (const token of domain) {
    if (token === '&' || token === '|' || token === '!') continue;
    if (!Array.isArray(token) || token.length !== 3) throw new Error(`Terme de domaine invalide : ${JSON.stringify(token)}. Attendu : [champ, opérateur, valeur].`);
    const [field, op] = token;
    if (field !== 'id' && !fields.has(field)) throw new Error(`Champ inconnu dans le domaine : ${field}. Champs disponibles : ${[...fields.keys()].join(', ')}.`);
    if (!DOMAIN_OPERATORS.includes(op)) throw new Error(`Opérateur inconnu : ${op}. Opérateurs : ${DOMAIN_OPERATORS.join(', ')}.`);
  }
  // Valeurs des durées données en heures par le modèle, comparées aux minutes stockées.
  return domain.map((token) => (Array.isArray(token) && fields.get(token[0])?.type === 'duration'
    ? [token[0], token[1], hoursToMinutes(token[2])]
    : token)) as DomainNode;
}

async function relatedNames(resource: string, ids: number[], context: LlmToolContext): Promise<Map<number, string>> {
  const names = new Map<number, string>();
  if (!ids.length) return names;
  try {
    const items = await context.readAll(resource);
    const wanted = new Set(ids);
    for (const item of items) if (wanted.has(item.id)) names.set(item.id, labelOf(item) || `#${item.id}`);
  } catch {
    // Objet lié illisible pour cet utilisateur : les identifiants restent.
  }
  return names;
}

/** Projette des enregistrements sur les champs demandés, relations remplacées par leurs noms. */
async function project(records: GenericRecord[], fieldNames: string[], fields: Map<string, FieldInfo>, context: LlmToolContext): Promise<Record<string, unknown>[]> {
  const nameMaps = new Map<string, Map<number, string>>();
  for (const name of fieldNames) {
    const info = fields.get(name);
    if (!info?.resource) continue;
    const ids = new Set<number>();
    for (const record of records) {
      const value = record[name];
      if (Array.isArray(value)) value.slice(0, MAX_RELATED_NAMES).forEach((id) => ids.add(id));
      else if (typeof value === 'number') ids.add(value);
    }
    nameMaps.set(name, await relatedNames(info.resource, [...ids], context));
  }
  return records.map((record) => {
    const out: Record<string, unknown> = { id: record.id };
    for (const name of fieldNames) {
      if (name === 'id') continue;
      const value = record[name];
      const names = nameMaps.get(name);
      if (names && Array.isArray(value)) {
        out[name] = value.slice(0, MAX_RELATED_NAMES).map((id) => names.get(id) || `#${id}`);
        if (value.length > MAX_RELATED_NAMES) out[`${name}_count`] = value.length;
      } else if (names && typeof value === 'number') {
        out[name] = { id: value, name: names.get(value) || `#${value}` };
      } else if (fields.get(name)?.type === 'duration') {
        out[name] = minutesToHours(value);
      } else if (fields.get(name)?.richText && typeof value === 'string') {
        // Texte mis en forme : le texte brut, sans balises (utils/richText.ts).
        out[name] = richTextToPlain(value);
      } else {
        out[name] = value;
      }
    }
    return out;
  });
}

// Données personnelles jamais renvoyées par défaut (minimisation, spec §3 ; audit d'architecture,
// SEC-5 point 8) : les résultats des outils partent chez le fournisseur du modèle. Le modèle doit
// les demander explicitement (fields) quand la question l'exige, et chaque résultat lui dit
// lesquelles ont été omises (`omitted_personal_fields`). Vaut pour search_records ET get_record :
// la minimisation ne repose pas sur la seule consigne du prompt (llm_base/prompt.py).
// Liste par préfixe de nom de champ : état civil, coordonnées, photo, compte, responsables légaux,
// projets d'accompagnement (PAP, PPS, PAI : données de santé), sortie et scolarité antérieure.
const PERSONAL_FIELD = /^(birth_|address|phone|mobile|email|photo|gender|user_id|student_|ine\b|nationality|social_|parent|guardian|legal_|accompaniment|exit_|last_year_)|_diffusion_authorized$/;

export function isPersonalField(name: string): boolean {
  return PERSONAL_FIELD.test(name);
}

/** Champs lus par défaut : tous les champs non personnels (au plus `limit`). */
function defaultFields(fieldInfos: FieldInfo[], limit = DEFAULT_FIELD_COUNT): string[] {
  return fieldInfos
    .filter((field) => field.type !== 'object' && !isPersonalField(field.name))
    .slice(0, limit)
    .map((field) => field.name);
}

/** Champs personnels omis d'une lecture : signalés au modèle, qui peut les demander. */
function omittedPersonal(fieldInfos: FieldInfo[], fieldNames: string[]): Record<string, unknown> {
  const chosen = new Set(fieldNames);
  const omitted = fieldInfos.filter((field) => isPersonalField(field.name) && !chosen.has(field.name)).map((field) => field.name);
  return omitted.length ? { omitted_personal_fields: omitted } : {};
}

function chooseFields(requested: unknown, fieldInfos: FieldInfo[], fields: Map<string, FieldInfo>): string[] {
  if (!Array.isArray(requested) || requested.length === 0) return defaultFields(fieldInfos);
  const unknown = requested.filter((name) => name !== 'id' && !fields.has(name));
  if (unknown.length) throw new Error(`Champs inconnus : ${unknown.join(', ')}. Utilisez describe_resource.`);
  return requested as string[];
}

/** Résultat d'une lecture tenue dans le budget : `returned` lignes de `records`, `hint` si tronqué. */
type BudgetedResult = Record<string, unknown> & {
  records: Record<string, unknown>[];
  truncated: boolean;
  hint?: string;
  returned?: number;
};

/** Ajoute des lignes tant que le résultat tient dans le budget (spec §6.D). */
function fitInBudget(base: Record<string, unknown>, rows: Record<string, unknown>[], budget: number): BudgetedResult {
  const result: BudgetedResult = { ...base, records: [], truncated: false };
  let size = JSON.stringify(result).length;
  for (const row of rows) {
    const rowSize = JSON.stringify(row).length + 1;
    if (size + rowSize > budget) {
      result.truncated = true;
      result.hint = 'Résultat tronqué : affinez le domaine, demandez moins de champs (fields), passez à la suite (offset) ou agrégez (aggregate).';
      break;
    }
    result.records.push(row);
    size += rowSize;
  }
  result.returned = result.records.length;
  return result;
}

const domainSchema = {
  type: 'array',
  description: 'Filtre en notation Odoo : liste de conditions [champ, opérateur, valeur] (ET implicite), avec "|" et "!" en préfixe. Opérateurs : =, !=, >, <, >=, <=, in, not in, like, ilike. false désigne une valeur vide. Sur un champ multiple (*_ids), "=" teste l\'appartenance. Sur une durée, la valeur est en heures.',
  items: {},
};

const listResources: LlmTool = {
  name: 'list_resources',
  description: 'Liste les objets de la base que l\'utilisateur peut consulter (enseignants, classes, cours…), avec leur nom technique et leur libellé.',
  parameters: { type: 'object', properties: {} },
  async execute() {
    const [resources, screens] = await Promise.all([genericResources(), loadScreens().catch(() => [])]);
    return resources.map((resource) => {
      const screen = screenForResource(screens, resource);
      return { resource, label: screen ? screen.title.split(' › ').slice(-2).join(' › ') : resource };
    });
  },
  summarize: (_args, result) => `Lu : liste des objets (${Array.isArray(result) ? result.length : 0})`,
};

const describeResource: LlmTool<{ resource: string }> = {
  name: 'describe_resource',
  description: 'Décrit les champs d\'un objet : nom, libellé, type, objet lié (resource), valeurs possibles, aide. Une durée (type "duration") est toujours exprimée en heures. À appeler avant de filtrer sur un champ que tu ne connais pas.',
  parameters: { type: 'object', properties: { resource: { type: 'string', description: 'Nom technique (ex. "courses")' } }, required: ['resource'] },
  async execute(args) {
    return { resource: args.resource, fields: await describeFields(args.resource) };
  },
  summarize: (args) => `Lu : description de ${args.resource}`,
};

/** Paramètres de search_records (vérifiés contre `parameters`, harness.ts). */
type SearchRecordsArgs = { resource: string; domain?: unknown; fields?: unknown; order_by?: string; descending?: boolean; limit?: number; offset?: number };

const searchRecords: LlmTool<SearchRecordsArgs, BudgetedResult> = {
  name: 'search_records',
  description: 'Cherche les enregistrements d\'un objet qui satisfont un domaine. Les relations sont rendues par leur nom. Demande seulement les champs utiles (fields) ; le résultat est tronqué au-delà du budget de taille (truncated, total).',
  parameters: {
    type: 'object',
    properties: {
      resource: { type: 'string' },
      domain: domainSchema,
      fields: { type: 'array', items: { type: 'string' }, description: 'Champs à renvoyer (par défaut : les principaux, sans données personnelles).' },
      order_by: { type: 'string', description: 'Champ de tri' },
      descending: { type: 'boolean' },
      limit: { type: 'integer', description: 'Nombre maximal de lignes (100 par défaut)' },
      offset: { type: 'integer', description: 'Lignes à sauter (pagination)' },
    },
    required: ['resource'],
  },
  async execute(args, context) {
    const fieldInfos = await describeFields(args.resource);
    const fields = new Map(fieldInfos.map((field) => [field.name, field]));
    const domain = checkDomain(args.domain, fields);
    const fieldNames = chooseFields(args.fields, fieldInfos, fields);
    if (args.order_by && args.order_by !== 'id' && !fields.has(args.order_by)) throw new Error(`Champ de tri inconnu : ${args.order_by}.`);
    let records = (await context.readAll(args.resource)).filter((record) => evaluateDomain(record, domain));
    if (args.order_by) {
      const key = args.order_by;
      const sign = args.descending ? -1 : 1;
      // Valeurs d'un même champ (nombres, textes, dates en texte) : l'ordre de `<` en JavaScript.
      const lessThan = (x: unknown, y: unknown) => (x as number | string) < (y as number | string);
      records = [...records].sort((a, b) => (a[key] === b[key] ? 0 : a[key] == null ? 1 : b[key] == null ? -1 : lessThan(a[key], b[key]) ? -sign : sign));
    }
    const offset = Math.max(0, args.offset || 0);
    const limit = Math.max(1, Math.min(args.limit || 100, 1000));
    const page = records.slice(offset, offset + limit);
    const rows = await project(page, fieldNames, fields, context);
    const durations = durationFields(fieldNames, fields);
    return fitInBudget({ resource: args.resource, total: records.length, offset, ...omittedPersonal(fieldInfos, fieldNames), ...(durations.length ? { durations_in_hours: durations, note: HOURS_NOTE } : {}) }, rows, context.budget);
  },
  summarize: (args, result) => `Lu : ${args.resource} (${result.returned ?? 0}${typeof result.total === 'number' && result.total > (result.returned ?? 0) ? ` sur ${result.total}` : ''})`,
};

const getRecord: LlmTool<{ resource: string; id: number; fields?: unknown }, { record?: Record<string, unknown> }> = {
  name: 'get_record',
  description: 'Lit un enregistrement par son identifiant, relations rendues par leur nom. Sans fields, les données personnelles (état civil, coordonnées, responsables, accompagnement…) sont omises : les demander par fields seulement si la question l\'exige.',
  parameters: {
    type: 'object',
    properties: { resource: { type: 'string' }, id: { type: 'integer' }, fields: { type: 'array', items: { type: 'string' } } },
    required: ['resource', 'id'],
  },
  async execute(args, context) {
    const fieldInfos = await describeFields(args.resource);
    const fields = new Map(fieldInfos.map((field) => [field.name, field]));
    // Sans `fields` : tous les champs, sauf les données personnelles (minimisation, voir PERSONAL_FIELD).
    const fieldNames = Array.isArray(args.fields) && args.fields.length ? chooseFields(args.fields, fieldInfos, fields) : defaultFields(fieldInfos, Infinity);
    const record = (await context.readAll(args.resource)).find((candidate) => candidate.id === args.id);
    if (!record) throw new Error(`Aucun enregistrement ${args.id} dans ${args.resource} (ou il n'est pas visible pour cet utilisateur).`);
    const [projected] = await project([record], fieldNames, fields, context);
    const durations = durationFields(fieldNames, fields);
    return { resource: args.resource, record: projected, ...omittedPersonal(fieldInfos, fieldNames), ...(durations.length ? { durations_in_hours: durations, note: HOURS_NOTE } : {}) };
  },
  summarize: (args, result) => `Lu : ${args.resource} ${result.record ? '« ' + (labelOf(result.record) || args.id) + ' »' : args.id}`,
};

type Measure = { op: 'count' | 'sum' | 'avg' | 'min' | 'max'; field?: string };

const aggregate: LlmTool<{ resource: string; domain?: unknown; group_by?: unknown; measures?: unknown }, BudgetedResult> = {
  name: 'aggregate',
  description: 'Calcule des agrégats sur un objet, sans renvoyer de lignes : nombre, somme, moyenne, minimum, maximum, éventuellement regroupés par un ou plusieurs champs (relations rendues par leur nom ; un champ multiple compte dans chacun de ses groupes). Préférer cet outil pour toute question de chiffres ou de répartition.',
  parameters: {
    type: 'object',
    properties: {
      resource: { type: 'string' },
      domain: domainSchema,
      group_by: { type: 'array', items: { type: 'string' } },
      measures: {
        type: 'array',
        description: 'Par défaut [{"op": "count"}]. Ex. [{"op": "sum", "field": "duration_minutes"}] : somme des durées, rendue en heures (comme toute durée).',
        items: { type: 'object', properties: { op: { type: 'string', enum: ['count', 'sum', 'avg', 'min', 'max'] }, field: { type: 'string' } }, required: ['op'] },
      },
    },
    required: ['resource'],
  },
  async execute(args, context) {
    const fieldInfos = await describeFields(args.resource);
    const fields = new Map(fieldInfos.map((field) => [field.name, field]));
    const domain = checkDomain(args.domain, fields);
    const groupBy: string[] = Array.isArray(args.group_by) ? args.group_by : [];
    for (const name of groupBy) if (!fields.has(name)) throw new Error(`Champ de regroupement inconnu : ${name}.`);
    const measures: Measure[] = Array.isArray(args.measures) && args.measures.length ? args.measures : [{ op: 'count' }];
    for (const measure of measures) {
      if (measure.op !== 'count' && (!measure.field || !fields.has(measure.field))) throw new Error(`Mesure ${measure.op} : champ inconnu ou absent (${measure.field ?? '—'}).`);
    }
    const records = (await context.readAll(args.resource)).filter((record) => evaluateDomain(record, domain));
    // Noms des relations des champs de regroupement.
    const names = new Map<string, Map<number, string>>();
    for (const name of groupBy) {
      const info = fields.get(name)!;
      if (!info.resource) continue;
      const ids = new Set<number>();
      for (const record of records) {
        const value = record[name];
        (Array.isArray(value) ? value : [value]).forEach((id) => typeof id === 'number' && ids.add(id));
      }
      names.set(name, await relatedNames(info.resource, [...ids], context));
    }
    const keyValues = (record: GenericRecord): string[][] => groupBy.map((name) => {
      const value = record[name];
      const values = Array.isArray(value) ? (value.length ? value : [null]) : [value];
      const isDuration = fields.get(name)?.type === 'duration';
      return values.map((v: unknown) => (v === null || v === undefined ? '(vide)' : (typeof v === 'number' ? names.get(name)?.get(v) : undefined) ?? String(isDuration ? minutesToHours(v) : v)));
    });
    const groups = new Map<string, { key: Record<string, string>; rows: GenericRecord[] }>();
    for (const record of records) {
      // Produit cartésien des valeurs (champ multiple : le cours compte dans chacune de ses classes).
      let combos: string[][] = [[]];
      for (const values of keyValues(record)) combos = combos.flatMap((combo) => values.map((value) => [...combo, value]));
      for (const combo of combos) {
        const id = JSON.stringify(combo);
        if (!groups.has(id)) groups.set(id, { key: Object.fromEntries(groupBy.map((name, i) => [name, combo[i]])), rows: [] });
        groups.get(id)!.rows.push(record);
      }
    }
    const compute = (rows: GenericRecord[], measure: Measure): number | null => {
      if (measure.op === 'count') return rows.length;
      const numbers = rows.map((row) => row[measure.field!]).filter((value): value is number => typeof value === 'number');
      if (!numbers.length) return null;
      const inHours = (value: number) => (fields.get(measure.field!)?.type === 'duration' ? minutesToHours(value) as number : value);
      switch (measure.op) {
        case 'sum': return inHours(numbers.reduce((a, b) => a + b, 0));
        case 'avg': return Math.round((inHours(numbers.reduce((a, b) => a + b, 0)) / numbers.length) * 100) / 100;
        case 'min': return inHours(Math.min(...numbers));
        case 'max': return inHours(Math.max(...numbers));
      }
    };
    const label = (measure: Measure) => (measure.op === 'count' ? 'count' : `${measure.op}_${measure.field}`);
    const rows: Record<string, unknown>[] = [...groups.values()].map((group) => ({ ...group.key, ...Object.fromEntries(measures.map((m) => [label(m), compute(group.rows, m)])) }));
    if (!groupBy.length && rows.length === 0) rows.push(Object.fromEntries(measures.map((m) => [label(m), m.op === 'count' ? 0 : null])));
    const durations = durationFields([...groupBy, ...measures.map((m) => m.field || '')], fields);
    return fitInBudget({ resource: args.resource, matched: records.length, groups: rows.length, ...(durations.length ? { durations_in_hours: durations, note: HOURS_NOTE } : {}) }, rows, context.budget);
  },
  summarize: (args, result) => `Calculé : ${args.resource} (${result.matched ?? 0} enregistrements${typeof result.groups === 'number' && result.groups > 1 ? `, ${result.groups} groupes` : ''})`,
};

export const genericTools: LlmTool[] = [listResources, describeResource, searchRecords, getRecord, aggregate];
