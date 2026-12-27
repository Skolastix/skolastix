// Bases accessibles à l'utilisateur connecté, pour le sélecteur de base (DatabaseSwitcher.vue) et
// la page de choix (pages/SelectDatabase.vue) — voir specs/spec.md, « Choisir sa base ».
//
// `GET /api/instance/my-databases` est de portée instance : appel direct (pas apiFetch()), sans
// en-tête de base, mais il exige une session (401 sinon).

export interface DatabaseSchool {
  name: string;
  uai?: string | null;
}

export interface DatabaseSummary {
  slug: string;
  /** Nom de la base (« Emploi du temps », « Essai demi-groupes »), saisi à sa création. */
  label: string | null;
  schools: DatabaseSchool[];
  /** Millésime de septembre (« 2026 » pour 2026-2027). */
  school_year: string | null;
}

export interface MyDatabases {
  databases: DatabaseSummary[];
  /** Compte local : son mot de passe ne vaut que pour une base, la seule de la liste. */
  localIdentity: boolean;
}

export class NotAuthenticatedError extends Error {}

export async function fetchMyDatabases(): Promise<MyDatabases> {
  const response = await fetch('/api/instance/my-databases');
  if (response.status === 401) throw new NotAuthenticatedError();
  if (!response.ok) throw new Error(`my-databases: ${response.status}`);
  const data = await response.json();
  return {
    databases: (data.databases || []).map(normalizeSummary),
    localIdentity: !!data.local_identity,
  };
}

/** Accepte aussi l'ancienne forme de la réponse (une liste de noms techniques). */
function normalizeSummary(entry: DatabaseSummary | string): DatabaseSummary {
  if (typeof entry === 'string') return { slug: entry, label: null, schools: [], school_year: null };
  return { slug: entry.slug, label: entry.label ?? null, schools: entry.schools ?? [], school_year: entry.school_year ?? null };
}

/** « 2026 » → « 2026-2027 » ; rien si l'année est inconnue. */
export function schoolYearLabel(year: string | null): string {
  const start = Number(year);
  return year && Number.isInteger(start) ? `${start}-${start + 1}` : '';
}

/** Établissement(s) de la base, ou son nom technique faute d'établissement saisi. */
export function schoolsLabel(database: DatabaseSummary): string {
  return database.schools.map((school) => school.name).filter(Boolean).join(' · ') || database.slug;
}

/** Deuxième ligne : année scolaire et nom de la base (« 2026-2027 · Emploi du temps »). */
export function databaseDetail(database: DatabaseSummary): string {
  const name = database.label || (database.schools.length ? database.slug : '');
  return [schoolYearLabel(database.school_year), name].filter(Boolean).join(' · ');
}

// Mots qui ne disent pas QUEL établissement c'est (type, liaison) : écartés des initiales, pour que
// « Collège Jean Jaurès » donne « JJ » et non « CJ ».
const NON_DISTINCTIVE_WORDS = new Set([
  'collège', 'college', 'lycée', 'lycee', 'école', 'ecole', 'cité', 'cite', 'scolaire', 'groupe',
  'établissement', 'etablissement', 'ensemble', 'polyvalent', 'professionnel', 'général', 'general',
  'technologique', 'agricole', 'privé', 'prive', 'public', 'régional', 'regional', 'erea', 'lp', 'lpo', 'lgt',
  'de', 'du', 'des', 'la', 'le', 'les', 'et', 'en', 'sur', 'sous', 'aux', 'au',
]);

/** Initiales de la pastille d'une base : deux lettres, tirées du nom de son premier établissement. */
export function databaseInitials(database: DatabaseSummary): string {
  const source = database.schools[0]?.name || database.label || database.slug;
  const words = source
    .split(/[\s\-'’_.]+/)
    .filter(Boolean)
    .filter((word) => !NON_DISTINCTIVE_WORDS.has(word.toLocaleLowerCase('fr')));
  const picked = words.length ? words : source.split(/[\s\-'’_.]+/).filter(Boolean);
  const initials = picked.length >= 2
    ? picked[0][0] + picked[1][0]
    : (picked[0] || '?').slice(0, 2);
  return initials.toLocaleUpperCase('fr');
}

export interface DatabaseGroup {
  key: string;
  label: string;
  /** Codes UAI des établissements du groupe. */
  codes: string;
  databases: DatabaseSummary[];
}

/** Bases regroupées par établissement(s), dans l'ordre des noms ; années les plus récentes d'abord. */
export function groupDatabases(databases: DatabaseSummary[]): DatabaseGroup[] {
  const groups = new Map<string, DatabaseGroup>();
  for (const database of databases) {
    const key = database.schools.length ? database.schools.map((s) => s.uai || s.name).join('|') : `slug:${database.slug}`;
    let group = groups.get(key);
    if (!group) {
      group = {
        key,
        label: database.schools.length ? schoolsLabel(database) : '',
        codes: database.schools.map((s) => s.uai).filter(Boolean).join(' · '),
        databases: [],
      };
      groups.set(key, group);
    }
    group.databases.push(database);
  }
  const sorted = [...groups.values()];
  for (const group of sorted) {
    group.databases.sort((a, b) => Number(b.school_year || 0) - Number(a.school_year || 0)
      || (a.label || a.slug).localeCompare(b.label || b.slug, 'fr'));
  }
  // Les bases sans établissement saisi (base neuve) viennent en dernier.
  return sorted.sort((a, b) => (a.label ? 0 : 1) - (b.label ? 0 : 1) || a.label.localeCompare(b.label, 'fr'));
}

/** Recherche dans le sélecteur : établissement, code UAI, année, nom de la base ou nom technique. */
export function matchesDatabase(database: DatabaseSummary, query: string): boolean {
  const normalize = (value: string) => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('fr');
  const needle = normalize(query.trim());
  if (!needle) return true;
  const haystack = normalize([
    schoolsLabel(database), ...database.schools.map((s) => s.uai || ''), schoolYearLabel(database.school_year),
    database.label || '', database.slug,
  ].join(' '));
  return needle.split(/\s+/).every((word) => haystack.includes(word));
}
