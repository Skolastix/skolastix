// Domaine de filtre façon Odoo (arbre ET/OU) — MÊME format que `IrModelAccess.domain` côté backend
// (voir backend/app/core/access_control.py) : liste de tuples préfixés, connecteurs '&'/'|'/'!'.
//
// Depuis le temps 2 de SEP-5 (audit d'architecture, architecture.md § 15.AT), la RECHERCHE dans une
// ressource est faite par le serveur (`compile_domain`) : ce module ne sert plus qu'à
// - évaluer une condition sur UN enregistrement déjà en mémoire : conditions d'un formulaire en cours
//   de saisie (champ masqué, obligatoire, en lecture seule — utils/fieldExpressions.ts, SEP-2),
//   lignes d'une source « mémoire » (liste intégrée, assistant, ressource virtuelle), repli du
//   comptage d'une tuile sur un champ que le serveur ne filtre pas ;
// - représenter un domaine pour l'éditeur de filtre (arbre ET/OU ↔ notation préfixée).
// Une dizaine d'opérateurs simples, sans tri, sans regroupement, sans relation traversée : pas de
// chemin pointé `a.b.c`, pas de valeur magique `user.id`, et `any` (sous-filtre sur les enregistrements
// liés) n'est évalué que par le serveur. Le jeu de cas commun (domain.parity.test.ts, rejoué contre
// `compile_domain`) garde les deux évaluateurs d'accord. Fonctions pures, sans dépendance Vue.

import { localDateOfTimestamp } from './date';
import { isRecord } from './records';
import { relationNamesOf } from './relationNames';

export type DomainOperator = '=' | '!=' | '>' | '<' | '>=' | '<=' | 'in' | 'not in' | 'like' | 'ilike' | 'any';
export type DomainConnector = '&' | '|' | '!';
// Valeur d'une condition : nombre, texte, booléen, liste d'identifiants, sous-domaine d'un `any`…
// telle que le ui.json, l'URL ou l'éditeur de filtre la donnent.
export type DomainCondition = [string, DomainOperator, unknown];
export type DomainToken = DomainConnector | DomainCondition;
// Domaine sérialisé (persisté/échangé avec le backend) : liste à plat de tokens préfixés — les
// termes de haut niveau non consommés par un connecteur explicite sont implicitement combinés en ET
// (même convention que compile_domain côté backend).
export type DomainNode = DomainToken[];

export const DOMAIN_OPERATORS: DomainOperator[] = ['=', '!=', '>', '<', '>=', '<=', 'in', 'not in', 'like', 'ilike', 'any'];

/** Un champ d'une autre ressource, tel que l'éditeur de filtre le présente (sous-filtre d'un `any`). */
export interface RelatedFilterField {
  key: string;
  label?: string;
  type?: string;
  resource?: string;
  dateTime?: boolean;
  filterable?: boolean;
  options?: Array<{ value: unknown; label: string }>;
}
/** Champs d'une autre ressource (composables/useListFormScreen.ts::getFormFieldsConfig), pour le sous-filtre d'un `any`. */
export type ResolveResourceFields = (resource: string) => RelatedFilterField[] | undefined;

// Contexte d'évaluation : seulement la nature date-heure d'un champ.
export interface DomainContext {
  // Champ date-heure (`dateTime`, horodatage du serveur en UTC : create_date…) : comparé par son
  // JOUR en heure locale, comme une date — « = 28/12/2026 » trouve tout ce qui a été créé ce jour-là
  // (même règle que composables/listData.ts::serverDomainOf pour le serveur).
  isDateTime?: (field: string) => boolean;
}

// Opérateurs pertinents selon le type de champ (voir FieldDef.type, GenericList.vue) — pilote le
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

function evalCondition(item: unknown, field: string, op: DomainOperator, value: unknown, ctx?: DomainContext): boolean {
  const raw = isRecord(item) ? item[field] : undefined;
  const actual = typeof raw === 'string' && ctx?.isDateTime?.(field) ? localDateOfTimestamp(raw) : raw;
  // Sous-filtre sur les enregistrements liés : évalué par le serveur seulement (les enregistrements
  // liés ne sont pas dans le navigateur) — ne vérifie rien ici.
  if (op === 'any') return false;
  // Champ multiple (relation *_ids, liste d'identifiants) : sémantique d'Odoo — « = 12 » vaut
  // « contient 12 », « in [..] » vaut « en contient au moins un ».
  if (Array.isArray(actual)) {
    const wanted = Array.isArray(value) ? value : [value];
    if (op === 'ilike') {
      // Nom d'usage d'au moins un enregistrement lié (Odoo : recherche par nom sur le modèle lié) :
      // celui que la ligne porte (`relation_names`, utils/relationNames.ts).
      const needle = String(value ?? '').toLowerCase();
      const names = relationNamesOf(item, field);
      return actual.some((id) => String(names[String(id)] ?? '').toLowerCase().includes(needle));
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
  // Borne d'une comparaison (> < >= <=) : nombre ou texte (date ISO), comparée nativement par
  // JavaScript comme elle l'a toujours été ; la valeur d'un domaine n'est pas typée.
  const bound = value as number | string;
  // `false` désigne aussi une valeur vide (notation Odoo : [["timeslot_id", "=", false]]).
  const isEmptyMatch = value === false && (actual === null || actual === undefined);
  switch (op) {
    case '=':
      return actual === value || isEmptyMatch;
    case '!=':
      return actual !== value && !isEmptyMatch;
    case '>':
      return actual != null && actual > bound;
    case '<':
      return actual != null && actual < bound;
    case '>=':
      return actual != null && actual >= bound;
    case '<=':
      return actual != null && actual <= bound;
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
function evalTerm(item: unknown, domain: DomainToken[], pos: number, ctx?: DomainContext): [boolean, number] {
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
// Même évaluation, sans filet : lève sur un domaine invalide.
export function evaluateDomainStrict(item: unknown, domain: DomainNode | null | undefined, ctx?: DomainContext): boolean {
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

export function evaluateDomain(item: unknown, domain: DomainNode | null | undefined, ctx?: DomainContext): boolean {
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
  value: unknown;
}

export interface DomainGroupNode {
  connector: '&' | '|';
  children: Array<DomainGroupNode | DomainConditionNode>;
}

// Accepte aussi la valeur d'une condition (sous-filtre d'un `any` dans l'éditeur).
export function isDomainGroupNode(node: unknown): node is DomainGroupNode {
  return isRecord(node) && node.connector !== undefined;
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
  // Sous-filtre d'un `any` : un domaine préfixé (une autre forme fait échouer la lecture, comme avant).
  if (operator === 'any') return [{ field, operator, value: prefixToDomainTree(value as DomainNode) }, pos + 1];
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
