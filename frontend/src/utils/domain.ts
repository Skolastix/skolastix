// Domaine de filtre façon Odoo (arbre ET/OU) — MÊME format que `IrModelAccess.domain` côté backend
// (voir backend/app/core/access_control.py) : liste de tuples préfixés, connecteurs '&'/'|'/'!'.
// Portage volontairement partiel : contrairement au compilateur backend, celui-ci n'évalue que des
// champs DIRECTS d'un objet JS déjà aplati (pas de chemin pointé multi-relations `a.b.c`, pas de
// valeur magique `user.id`) — ce sont des concepts serveur/SQL sans équivalent simple sur les items
// déjà chargés en mémoire par fetchAllGenericItems. Fonctions pures, sans dépendance Vue — même
// esprit que services/urlState.ts.
// Exception, une liste multiple (`teacher_ids`) : `ilike` (nom d'usage d'un enregistrement lié) et
// `any` (sous-filtre sur les enregistrements liés) lisent les enregistrements liés dans un
// DomainContext fourni par l'appelant (voir architecture.md § 15.AO).

import { localDateOfTimestamp } from './date';
import { relationNamesOf } from './relationNames';

export type DomainOperator = '=' | '!=' | '>' | '<' | '>=' | '<=' | 'in' | 'not in' | 'like' | 'ilike' | 'any';
export type DomainConnector = '&' | '|' | '!';
export type DomainCondition = [string, DomainOperator, any];
export type DomainToken = DomainConnector | DomainCondition;
// Domaine sérialisé (persisté/échangé avec le backend) : liste à plat de tokens préfixés — les
// termes de haut niveau non consommés par un connecteur explicite sont implicitement combinés en ET
// (même convention que compile_domain côté backend).
export type DomainNode = DomainToken[];

export const DOMAIN_OPERATORS: DomainOperator[] = ['=', '!=', '>', '<', '>=', '<=', 'in', 'not in', 'like', 'ilike', 'any'];

// Enregistrements liés d'un champ relationnel, par numéro : nom d'usage et enregistrement complet
// (options du champ, ou enregistrements lus à la demande, utils/domainContext.ts), et le contexte de
// leur propre ressource pour un `any` imbriqué.
export interface RelatedRecord {
  label: string;
  record?: any;
}
export interface RelationLookup {
  byId: Map<any, RelatedRecord>;
  context?: DomainContext;
}
export interface DomainContext {
  relation?: (field: string) => RelationLookup | undefined;
  // Champ date-heure (`dateTime`, horodatage du serveur en UTC : create_date…) : comparé par son
  // JOUR en heure locale, comme une date — « = 28/12/2026 » trouve tout ce qui a été créé ce jour-là.
  isDateTime?: (field: string) => boolean;
}

// Opérateurs pertinents selon le type de champ (voir FormField.type, GenericList.vue) — pilote le
// sélecteur d'opérateur du constructeur de domaine (GenericListDomainGroupEditor.vue).
export function operatorsForFieldType(type: string): DomainOperator[] {
  switch (type) {
    case 'text':
      return ['=', '!=', 'like', 'ilike'];
    case 'number':
    case 'duration':
    case 'date':
      return ['=', '!=', '>', '<', '>=', '<='];
    case 'select':
      return ['=', '!=', 'in', 'not in'];
    // Liste multiple : « = » et « != » n'y servent qu'avec false (« est vide », « n'est pas vide »),
    // voir GenericListDomainGroupEditor.vue.
    case 'multiselect':
      return ['ilike', 'in', 'not in', 'any', '=', '!='];
    case 'boolean':
    case 'color':
    default:
      return ['=', '!='];
  }
}

// Un champ est utilisable comme condition de filtre si le modèle le dit filtrable : capacité
// publiée pour chaque champ (generic.py::_publish_capabilities, comme `searchable` chez Odoo) —
// ni un one2many (ses lignes ne sont pas chargées avec la liste), ni un JSON, ni un fichier. Une
// liste multiple (many2many) l'est (architecture.md § 15.AO).
export function isFieldFilterableInDomain(field: { type?: string; filterable?: boolean }): boolean {
  return field.filterable !== false;
}

// Un champ tel que le constructeur de filtre le présente : une date-heure (`dateTime`, affichée en
// texte ailleurs) s'y filtre comme une date — opérateurs de comparaison, saisie d'un jour — et
// s'évalue sur son jour local (DomainContext.isDateTime).
export function asFilterField<T extends { type: string; dateTime?: boolean }>(field: T): T {
  return field.dateTime ? { ...field, type: 'date' } : field;
}

// Le sous-filtre d'un `any` : vrai si au moins un enregistrement lié le vérifie. Un enregistrement
// lié introuvable (options pas encore chargées) ne vérifie rien.
function evalAny(actual: any, field: string, value: any, ctx: DomainContext | undefined): boolean {
  const ids = Array.isArray(actual) ? actual : (actual == null ? [] : [actual]);
  const lookup = ctx?.relation?.(field);
  if (!lookup) return false;
  return ids.some((id) => {
    const related = lookup.byId.get(id);
    return !!related?.record && evaluateDomainStrict(related.record, value as DomainNode, lookup.context);
  });
}

function evalCondition(item: any, field: string, op: DomainOperator, value: any, ctx?: DomainContext): boolean {
  const raw = item ? item[field] : undefined;
  const actual = typeof raw === 'string' && ctx?.isDateTime?.(field) ? localDateOfTimestamp(raw) : raw;
  if (op === 'any') return evalAny(actual, field, value, ctx);
  // Champ multiple (relation *_ids, liste d'identifiants) : sémantique d'Odoo — « = 12 » vaut
  // « contient 12 », « in [..] » vaut « en contient au moins un ».
  if (Array.isArray(actual)) {
    const wanted = Array.isArray(value) ? value : [value];
    if (op === 'ilike') {
      // Nom d'usage d'au moins un enregistrement lié (Odoo : recherche par nom sur le modèle lié) :
      // celui que la ligne porte (`relation_names`, utils/relationNames.ts), sinon celui du contexte.
      const needle = String(value ?? '').toLowerCase();
      const names = relationNamesOf(item, field);
      const byId = ctx?.relation?.(field)?.byId;
      return actual.some((id) => String(names[String(id)] ?? byId?.get(id)?.label ?? '').toLowerCase().includes(needle));
    }
    switch (op) {
      case '=':
      case 'in':
        return value === false || value === null ? actual.length === 0 : wanted.some((v) => actual.includes(v));
      case '!=':
      case 'not in':
        return value === false || value === null ? actual.length > 0 : !wanted.some((v) => actual.includes(v));
      default:
        break;
    }
  }
  // `false` désigne aussi une valeur vide (notation Odoo : [["timeslot_id", "=", false]]).
  const isEmptyMatch = value === false && (actual === null || actual === undefined);
  switch (op) {
    case '=':
      return actual === value || isEmptyMatch;
    case '!=':
      return actual !== value && !isEmptyMatch;
    case '>':
      return actual != null && actual > value;
    case '<':
      return actual != null && actual < value;
    case '>=':
      return actual != null && actual >= value;
    case '<=':
      return actual != null && actual <= value;
    case 'in':
      return Array.isArray(value) && value.includes(actual);
    case 'not in':
      return Array.isArray(value) && !value.includes(actual);
    case 'like':
      // Toujours substring côté backend (col.like(f"%{v}%"), access_control.py) — jamais de
      // wildcards SQL à interpréter ici, portage direct en .includes().
      return String(actual ?? '').includes(String(value ?? ''));
    case 'ilike':
      return String(actual ?? '').toLowerCase().includes(String(value ?? '').toLowerCase());
    default:
      throw new Error(`Opérateur de domaine non supporté : ${op}`);
  }
}

// Portage direct de _compile_term (access_control.py), évalué contre l'objet JS au lieu d'être
// compilé en clause SQL. Lève une erreur sur un domaine structurellement invalide (jeton inconnu,
// tuple malformé) — à l'appelant de décider du repli (voir evaluateDomain ci-dessous, qui absorbe
// cette erreur pour ne jamais faire planter un filtrage en lot).
function evalTerm(item: any, domain: DomainToken[], pos: number, ctx?: DomainContext): [boolean, number] {
  const token = domain[pos];
  if (token === undefined) {
    throw new Error('Domaine de filtre incomplet.');
  }
  if (token === '&') {
    const [left, pos1] = evalTerm(item, domain, pos + 1, ctx);
    const [right, pos2] = evalTerm(item, domain, pos1, ctx);
    return [left && right, pos2];
  }
  if (token === '|') {
    const [left, pos1] = evalTerm(item, domain, pos + 1, ctx);
    const [right, pos2] = evalTerm(item, domain, pos1, ctx);
    return [left || right, pos2];
  }
  if (token === '!') {
    const [operand, pos1] = evalTerm(item, domain, pos + 1, ctx);
    return [!operand, pos1];
  }
  const [field, op, value] = token as DomainCondition;
  return [evalCondition(item, field, op, value, ctx), pos + 1];
}

// Évalue un domaine (arbre ET/OU) contre UN item déjà aplati (props.items de GenericList.vue).
// Ne lève jamais : un domaine structurellement invalide (URL bricolée à la main, réponse serveur
// corrompue) fait considérer l'item comme NON filtré (visible) plutôt que de casser tout le tableau
// — un faux positif ponctuel est moins grave qu'une liste qui se vide silencieusement.
// Même évaluation, sans filet : lève sur un domaine invalide (utilisé pour le sous-filtre d'un
// `any`, dont l'erreur remonte ainsi jusqu'au filet de evaluateDomain).
export function evaluateDomainStrict(item: any, domain: DomainNode | null | undefined, ctx?: DomainContext): boolean {
  if (!domain || domain.length === 0) return true;
  let pos = 0;
  let result = true;
  let first = true;
  while (pos < domain.length) {
    const [value, nextPos] = evalTerm(item, domain, pos, ctx);
    result = first ? value : result && value; // termes de haut niveau implicitement ET
    first = false;
    pos = nextPos;
  }
  return result;
}

export function evaluateDomain(item: any, domain: DomainNode | null | undefined, ctx?: DomainContext): boolean {
  try {
    return evaluateDomainStrict(item, domain, ctx);
  } catch (e) {
    console.warn('evaluateDomain: domaine invalide, ignoré pour cet item.', e);
    return true;
  }
}

// --- Conversions arbre <-> notation préfixée -------------------------------------------------
// L'arbre ci-dessous n'est qu'une représentation plus commode à éditer récursivement dans l'UI
// (GenericListDomainGroupEditor.vue) que la notation préfixée persistée/échangée avec le backend.
// Volontairement plus restreint que le domaine complet : seuls '&'/'|' sont représentables (pas de
// NOT) — cohérent avec la demande d'un arbre ET/OU, pas d'un éditeur de domaine Odoo complet.

export interface DomainConditionNode {
  field: string;
  operator: DomainOperator;
  value: any;
}

export interface DomainGroupNode {
  connector: '&' | '|';
  children: Array<DomainGroupNode | DomainConditionNode>;
}

export function isDomainGroupNode(node: DomainGroupNode | DomainConditionNode): node is DomainGroupNode {
  return (node as DomainGroupNode).connector !== undefined;
}

function nodeToPrefix(node: DomainGroupNode | DomainConditionNode): DomainToken[] {
  if (!isDomainGroupNode(node)) {
    // `any` : la valeur est un sous-arbre dans l'éditeur, un domaine préfixé une fois sérialisée.
    const value = node.operator === 'any' ? domainTreeToPrefix(node.value as DomainGroupNode) : node.value;
    return [[node.field, node.operator, value]];
  }
  const childTokenLists = node.children.map(nodeToPrefix);
  if (childTokenLists.length === 0) return [];
  if (childTokenLists.length === 1) return childTokenLists[0];
  // Notation Odoo : (n-1) connecteurs préfixés avant les n termes, dans l'ordre.
  const connectorTokens: DomainToken[] = new Array(childTokenLists.length - 1).fill(node.connector);
  return [...connectorTokens, ...childTokenLists.flat()];
}

export function domainTreeToPrefix(tree: DomainGroupNode): DomainNode {
  if (tree.children.length === 0) return [];
  return nodeToPrefix(tree);
}

function mergeIntoChildren(connector: '&' | '|', node: DomainGroupNode | DomainConditionNode): Array<DomainGroupNode | DomainConditionNode> {
  // Chaîne de même connecteur (ex: ["&","&",t1,t2,t3]) : aplatie en un seul groupe à 3 enfants
  // plutôt que reconstruite en sous-groupes imbriqués — plus lisible/éditable dans l'UI.
  if (isDomainGroupNode(node) && node.connector === connector) return node.children;
  return [node];
}

function parseTerm(domain: DomainToken[], pos: number): [DomainGroupNode | DomainConditionNode, number] {
  const token = domain[pos];
  if (token === undefined) {
    throw new Error('Domaine de filtre incomplet.');
  }
  if (token === '&' || token === '|') {
    const [left, pos1] = parseTerm(domain, pos + 1);
    const [right, pos2] = parseTerm(domain, pos1);
    return [{ connector: token, children: [...mergeIntoChildren(token, left), ...mergeIntoChildren(token, right)] }, pos2];
  }
  if (token === '!') {
    // NOT non représentable dans l'arbre ET/OU de l'éditeur visuel (v1) — voir docstring de
    // section. Le domaine reste néanmoins évaluable par evaluateDomain, seule sa RECONSTRUCTION en
    // arbre pour la popin échoue explicitement (l'appelant doit alors proposer de repartir d'un
    // filtre vide plutôt que d'éditer celui-ci).
    throw new Error('Opérateur "!" non supporté par le constructeur visuel de filtre.');
  }
  const [field, operator, value] = token as DomainCondition;
  if (operator === 'any') return [{ field, operator, value: prefixToDomainTree(value) }, pos + 1];
  return [{ field, operator, value }, pos + 1];
}

export function prefixToDomainTree(domain: DomainNode | null | undefined): DomainGroupNode {
  if (!domain || domain.length === 0) return { connector: '&', children: [] };
  let pos = 0;
  const terms: Array<DomainGroupNode | DomainConditionNode> = [];
  while (pos < domain.length) {
    const [node, nextPos] = parseTerm(domain, pos);
    terms.push(node);
    pos = nextPos;
  }
  if (terms.length === 1 && isDomainGroupNode(terms[0])) return terms[0] as DomainGroupNode;
  return { connector: '&', children: terms };
}

// Ajoute une condition À LA FIN de l'arbre, en ET avec tout ce qui précède (filtre lancé depuis
// l'entonnoir d'un en-tête de colonne, voir architecture.md § 15.AO). Racine en ET, ou avec un
// seul terme (son connecteur n'a alors pas de sens) : la condition la rejoint. Racine en OU d'au
// moins deux termes : elle devient le premier terme d'un nouveau ET. Ne modifie pas l'arbre reçu.
export function appendConditionWithAnd(tree: DomainGroupNode, condition: DomainConditionNode): DomainGroupNode {
  if (tree.connector === '&' || tree.children.length <= 1) {
    return { connector: '&', children: [...tree.children, condition] };
  }
  return { connector: '&', children: [tree, condition] };
}
