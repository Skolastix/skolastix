import { $gettext } from '../i18n';
import { askSaveConfirmation } from '../composables/useSaveConfirmation';
import { Course } from '../types';
import { getSelectedDatabase, clearSelectedDatabase, databaseChangedElsewhere } from './dbSession';
import { BUILD_HEADER, checkServerBuild } from './appVersion';
import { ApiError } from './apiError';

export { ApiError, isApiError, errorMessage } from './apiError';

// ==========================================
// JETON D'ÉCRITURE (voir architecture.md, "mode exclusif") — apiFetch()
// ==========================================
// Toute requête passe par ce wrapper plutôt qu'un fetch() direct : il attache le dernier jeton
// d'écriture connu (X-Write-Token, voir core/database.py::check_write_token côté backend) sur
// CHAQUE requête, lecture ou écriture, et surveille le même en-tête sur CHAQUE réponse. Le backend
// l'annonce systématiquement : dès qu'il diffère de ce qu'on connaissait, nos données locales
// sont potentiellement périmées (ex: une résolution automatique vient de se terminer et a déplacé
// des cours) — un CustomEvent 'write-token:stale' est alors émis (même pattern que
// 'resource:mutated'), écouté une seule fois côté App.vue pour déclencher la réaction adaptée :
// rechargement silencieux pour une simple lecture périmée, notification explicite si c'est une
// écriture qui vient d'être activement rejetée (409, voir plus bas).
const WRITE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
let currentWriteToken: string | null = null;

export function getWriteToken(): string | null {
  return currentWriteToken;
}

// ==========================================
// BASE COURANTE (voir architecture.md, multi-base) — même wrapper apiFetch()
// ==========================================
// Extension directe du mécanisme ci-dessus, pas un nouveau pattern : l'en-tête
// X-Skolastix-Database est posé sur CHAQUE requête, depuis la base DE CET ONGLET (dbSession.ts —
// celle du cookie au chargement de la page), et l'écho de cet en-tête en
// réponse est comparé à ce qui a été envoyé. Deux anomalies distinctes, deux réactions distinctes :
// - Le backend rejette explicitement la base (428/404, code DATABASE_REQUIRED/DATABASE_UNKNOWN) :
//   le cookie est invalide/périmé, on redirige vers le sélecteur de base plutôt que de laisser
//   l'utilisateur face à des erreurs en boucle sur chaque appel API.
// - L'en-tête écho ne correspond pas à ce qui a été envoyé (course-condition, ex: un autre onglet
//   a changé la base entretemps) : rechargement forcé, pas de tentative de réconciliation côté JS.
function redirectToDatabaseSelection() {
  clearSelectedDatabase();
  const next = window.location.pathname + window.location.search;
  window.location.href = `/select-database?next=${encodeURIComponent(next)}`;
}

// Session instance absente/expirée (voir core/instance_session.py) : redirige vers /login, en
// portant la base déjà sélectionnée (?db=, pré-remplit le formulaire du provider local — voir
// pages/Login.vue) et la page de provenance (?next=) pour y revenir une fois connecté. `reason`
// optionnel (ex: "inactive") : affiché comme message explicite sur la page de connexion.
function redirectToLogin(reason?: string) {
  const next = window.location.pathname + window.location.search;
  const db = getSelectedDatabase();
  const params = new URLSearchParams({ next });
  if (db) params.set('db', db);
  if (reason) params.set('reason', reason);
  window.location.href = `/login?${params.toString()}`;
}

// PASSWORD_CHANGE_REQUIRED (voir database.py::current_db_user, UserIdentityProvider.
// must_change_password) : la session reste valide, seule une action est requise avant de continuer
// — contrairement à redirectToLogin(), on ne repart pas de zéro, `next` permet de revenir
// exactement là où l'utilisateur en était une fois le mot de passe changé (voir PasswordChange.vue).
function redirectToPasswordChange() {
  const next = window.location.pathname + window.location.search;
  window.location.href = `/password-change?forced=1&next=${encodeURIComponent(next)}`;
}

// Un autre onglet a ouvert une autre base (le cookie ne désigne plus celle de cet onglet) : aucune
// écriture ne part tant que l'utilisateur n'est pas revenu à sa base par le bandeau
// (DatabaseChangedBanner.vue, qui écoute l'évènement). Erreur fabriquée sur place, code
// `DATABASE_CHANGED_ELSEWHERE`, dont le message est affiché par les écrans comme toute erreur.
export const DATABASE_CHANGED_ELSEWHERE_EVENT = 'database:changed-elsewhere';

function refuseWriteInChangedDatabase(): ApiError {
  window.dispatchEvent(new CustomEvent(DATABASE_CHANGED_ELSEWHERE_EVENT));
  const message = $gettext('Un autre onglet a ouvert une autre base : revenez à la base de cet onglet pour enregistrer.');
  return new ApiError(message, { status: 409, code: 'DATABASE_CHANGED_ELSEWHERE' });
}

// ==========================================
// CALCUL SANS NOUVELLES (voir architecture.md § 9.J, « Calcul dans le navigateur ») — apiFetch()
// ==========================================
// Une écriture tentée pendant un calcul fait dans le navigateur dont l'onglet ne donne plus de
// nouvelles (bail échu) reçoit 409 `SOLVE_LEASE_STALE` : elle peut passer, mais elle annulera ce
// calcul. La confirmation est demandée ici, une fois pour toutes les écritures de l'application
// (formulaire, liste, grille, assistant), puis la même requête est rejouée avec l'en-tête qui
// autorise la reprise du bail. Refuser rend la réponse 409 telle quelle à l'appelant.
export const TAKE_OVER_SOLVE_HEADER = 'X-Skolastix-Take-Over-Solve';

async function confirmTakeOverSolve(message: string): Promise<boolean> {
  const answer = await askSaveConfirmation({
    title: $gettext('Calcul sans nouvelles'),
    message,
    items: [],
    confirmLabel: $gettext('Continuer et annuler ce calcul'),
  });
  return answer !== null;
}

/**
 * Toute requête de l'application vers l'API. Rend la réponse si elle réussit ; sinon LÈVE une
 * `ApiError` (services/apiError.ts : statut, code, message traduit, détails), lue une seule fois ici
 * pour toute l'application (audit d'architecture SEP-6 point 4) — un appelant n'a jamais à relire le
 * corps d'une réponse en échec. Avant de lever, les codes qui concernent toute l'application sont
 * traités : redirections (connexion, sélecteur de base, changement de mot de passe), confirmation
 * d'un calcul sans nouvelles, jeton d'écriture.
 */
export async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  if (WRITE_METHODS.has((init.method || 'GET').toUpperCase()) && databaseChangedElsewhere()) {
    throw refuseWriteInChangedDatabase();
  }
  const headers = new Headers(init.headers || {});
  if (currentWriteToken) {
    headers.set('X-Write-Token', currentWriteToken);
  }
  const selectedDb = getSelectedDatabase();
  if (selectedDb) {
    headers.set('X-Skolastix-Database', selectedDb);
  }
  const response = await fetch(input, { ...init, headers });
  const error = response.ok ? null : await ApiError.fromResponse(response);
  const code = error?.code;

  if (response.status === 401 && code === 'NOT_AUTHENTICATED') {
    redirectToLogin();
    throw error;
  }

  // Session instance valide mais issue du mot de passe maître (voir database.py::current_db_user) :
  // cette identité ne correspond à aucun vrai compte dans aucune base — jamais une impasse
  // silencieuse, retour à /login pour s'authentifier avec une vraie identité.
  if (response.status === 403 && code === 'MASTER_IDENTITY_FORBIDDEN') {
    redirectToLogin();
    throw error;
  }

  // Identité locale présentée sur une AUTRE base que celle où son mot de passe a été vérifié (voir
  // core/instance_session.py::InstanceSession.db_slug). En usage normal : l'utilisateur a changé de
  // base via le sélecteur alors qu'il était connecté en local — il faut se reconnecter sur la
  // nouvelle base, d'où /login avec ?db= déjà rempli sur la base visée, pas le sélecteur.
  if (response.status === 403 && code === 'WRONG_DATABASE_FOR_LOCAL_IDENTITY') {
    redirectToLogin('wrong-database');
    throw error;
  }

  // Identité valide, mais aucun compte dans CETTE base (voir database.py::current_db_user,
  // auth.auto_provision_users). Retour au sélecteur plutôt qu'à /login : la session est bonne, et
  // le sélecteur liste précisément les bases où cette identité a un compte (my-databases).
  if (response.status === 403 && code === 'NOT_PROVISIONED') {
    redirectToDatabaseSelection();
    throw error;
  }

  // Compte désactivé (voir database.py::current_db_user, User.active) — local ou OIDC, ce point
  // est le seul traversé par les deux. Retour à /login avec un motif explicite (voir Login.vue).
  if (response.status === 403 && code === 'USER_INACTIVE') {
    redirectToLogin('inactive');
    throw error;
  }

  // Changement de mot de passe forcé (voir database.py::current_db_user,
  // UserIdentityProvider.must_change_password) — défense en profondeur : NotebooksTree.vue
  // redirige déjà au chargement de whoami, ceci couvre le cas où le flag est posé PENDANT une
  // session déjà ouverte (le prochain appel API, quel qu'il soit, se charge de rediriger).
  if (response.status === 403 && code === 'PASSWORD_CHANGE_REQUIRED') {
    redirectToPasswordChange();
    throw error;
  }

  if (selectedDb && (code === 'DATABASE_REQUIRED' || code === 'DATABASE_UNKNOWN')) {
    redirectToDatabaseSelection();
    throw error;
  }

  const echoedDb = response.headers.get('X-Skolastix-Database');
  if (selectedDb && echoedDb && echoedDb !== selectedDb) {
    window.dispatchEvent(new CustomEvent('database:mismatch', { detail: { expected: selectedDb, echoed: echoedDb } }));
    window.location.reload();
    if (error) throw error;
    return response;
  }

  checkServerBuild(response.headers.get(BUILD_HEADER));

  if (code === 'SOLVE_LEASE_STALE' && !headers.has(TAKE_OVER_SOLVE_HEADER) && error && await confirmTakeOverSolve(error.message)) {
    const retryHeaders = new Headers(init.headers || {});
    retryHeaders.set(TAKE_OVER_SOLVE_HEADER, '1');
    return apiFetch(input, { ...init, headers: retryHeaders });
  }

  const serverToken = response.headers.get('X-Write-Token');
  if (serverToken && serverToken !== currentWriteToken) {
    const wasKnown = currentWriteToken !== null;
    currentWriteToken = serverToken;
    if (wasKnown) {
      // Écriture refusée pour jeton périmé (`WRITE_TOKEN_STALE`) : son message est donné par le
      // comportement du code (App.vue) ; l'évènement ne fait que recharger les données.
      window.dispatchEvent(new CustomEvent('write-token:stale', {
        detail: { wasWriteAttempt: code === 'WRITE_TOKEN_STALE' },
      }));
    }
  }
  if (error) throw error;
  return response;
}

// ==========================================
// CLIENTS D'API TIMETABLE
// ==========================================

export async function fetchMenus(): Promise<any> {
  const response = await apiFetch('/api/ui/menus');
  return response.json();
}

// Identité de l'utilisateur connecté sur la base courante + statut admin (super-admin d'instance OU
// membre du groupe "Admin" DANS cette base) — voir architecture.md §19, ui_endpoints.py::whoami.
// Langue choisie par l'utilisateur (voir i18n.ts, ui_endpoints.py::set_preferences).
export async function saveLanguage(language: string | null): Promise<void> {
  await apiFetch('/api/ui/preferences', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ language }),
  });
}

export async function fetchWhoAmI(): Promise<{ id: number; display_name: string; email: string | null; is_admin: boolean; must_change_password: boolean; max_upload_mb: number; capabilities?: { export: boolean; import: boolean }; ui_schema_version?: string }> {
  const response = await apiFetch('/api/ui/whoami');
  const data = await response.json();
  setMaxUploadMb(data.max_upload_mb);
  return data;
}

// Modules chargés par le serveur et dossiers frontend qu'ils attendent (voir modules/registry.ts).
export async function fetchServerModules(): Promise<{ name: string; frontend_depends: string[] }[]> {
  const response = await apiFetch('/api/ui/modules');
  return response.json();
}

// Wrapper partagé au niveau module : NotebooksTree.vue ET chaque GenericList.vue (icône poubelle
// des filtres personnalisés, voir CustomFilter côté backend) ont besoin de cette identité — un seul
// appel réseau pour toute la session plutôt qu'un par consommateur.
let whoAmIPromise: ReturnType<typeof fetchWhoAmI> | null = null;
export function fetchWhoAmICached() {
  if (!whoAmIPromise) whoAmIPromise = fetchWhoAmI();
  return whoAmIPromise;
}

// ==========================================
// PLAFOND D'ENVOI DE FICHIER (voir backend/app/core/upload_limits.py)
// ==========================================
// Servi par whoami plutôt que recopié en dur ici : le contrôle côté client n'est qu'un confort
// (éviter de lire 400 Mo en mémoire pour se faire répondre 413), la limite qui fait foi est celle
// du serveur — les deux doivent donc annoncer la même valeur, sans qu'on ait à y penser.
// `null` tant que whoami n'a pas répondu : aucun contrôle client, le serveur tranchera.
let maxUploadMb: number | null = null;

function setMaxUploadMb(value: unknown) {
  if (typeof value === 'number' && value > 0) maxUploadMb = value;
}

export function getMaxUploadMb(): number | null {
  return maxUploadMb;
}

// ==========================================
// GESTES DE LA GRILLE (audit d'architecture GEN-5)
// ==========================================
// Méthodes de `Course` appelées par le mécanisme générique (`/call/<méthode>`, comme toute action
// d'un modèle ; backend/app/modules/timetable_base/models/course_placement_actions.py) : même jeton
// d'écriture, même mode exclusif, même enveloppe d'erreur que le reste de l'API. Un chevauchement
// lève une `ApiError` de code `PLACEMENT_CONFLICT` (`details.conflicts`, `details.course`), que le
// module timetable_base présente dans sa fenêtre de conflit (services/errorBehaviors.ts).

/** Cours touchés par un geste, et leurs enfants, sérialisés comme par l'API générique. */
export interface PlacementResult {
  status: string;
  courses: Course[];
}

function callCourseMethod(courseId: number, method: string, kwargs: Record<string, unknown>): Promise<PlacementResult> {
  return callInstanceMethod('courses', courseId, method, { kwargs });
}

/** « Réinitialiser » : tous les cours retirés de la grille et désépinglés. */
export async function resetTimetable(): Promise<{ status: string }> {
  return callClassMethod('courses', 'reset_placements');
}

/** Place, retire (`timeslotId: null`) ou épingle un cours, en une transaction. */
export async function updateCourse(
  courseId: number,
  timeslotId: number | null,
  isPinned?: boolean,
  weekType?: 'A' | 'B'
): Promise<PlacementResult> {
  const vals: Record<string, unknown> = { timeslot_id: timeslotId };
  if (isPinned !== undefined) vals.is_pinned = isPinned;
  if (weekType !== undefined) vals.week_type = weekType;
  return callCourseMethod(courseId, 'set_placement', vals);
}

/** Cours qui empêche un placement (`details.conflicts` d'une erreur `PLACEMENT_CONFLICT`). */
export interface PlacementConflict {
  course_id: number;
  name: string;
  pinned: boolean;
  timeslot_id: number | null;
  week_type: string;
  duration_minutes: number;
  resources: { type: 'teacher' | 'non_teaching_staff' | 'classroom' | 'division' | 'detached_student'; id: number | null; name: string }[];
}

/** Le cours refusé et la place demandée (`details.course` d'une erreur `PLACEMENT_CONFLICT`). */
export interface PlacementConflictCourse {
  id: number;
  timeslot_id: number | null;
  week_type: string;
  duration_minutes: number;
}

/** Retire les cours gênants puis place le cours, en une seule transaction (tout ou rien) — avec
 *  sa nouvelle durée s'il s'agit d'un changement de durée à la souris. */
export async function placeCourseDisplacing(courseId: number, timeslotId: number, displaceIds: number[], weekType?: 'A' | 'B', durationMinutes?: number) {
  return callCourseMethod(courseId, 'place_displacing', {
    timeslot_id: timeslotId, displace_ids: displaceIds, week_type: weekType ?? null, duration_minutes: durationMinutes ?? null,
  });
}

/** Change la durée d'un cours placé (bord bas), et son créneau pour le bord haut. */
export async function resizeCourse(courseId: number, durationMinutes: number, timeslotId?: number) {
  return callCourseMethod(courseId, 'set_placement', timeslotId !== undefined
    ? { timeslot_id: timeslotId, duration_minutes: durationMinutes }
    : { duration_minutes: durationMinutes });
}

export interface StudentTimetable {
  date: string;
  student: { id: number; name: string; division: string | null; groups: string[] };
  fragments: { course_id: number; timeslot_id: number; duration_minutes: number; week_type: 'W' | 'A' | 'B'; kind: string; partial: boolean }[];
}

/** Emploi du temps effectif d'un élève (filtre « Élèves » du visualiseur), règles de l'impression. */
export async function fetchStudentTimetable(studentId: number): Promise<StudentTimetable> {
  const response = await apiFetch(`/api/timetable/students/${studentId}/timetable`);
  return response.json();
}

export interface CoursePlace {
  id: number;
  timeslot_id: number | null;
  week_type: string;
  duration_minutes: number;
}

/** « Annuler » d'un geste de la grille : remet les cours à leur place d'avant, en une transaction. */
export async function restoreCoursePlaces(places: CoursePlace[]): Promise<PlacementResult> {
  return callClassMethod('courses', 'restore_places', { kwargs: { places } });
}

/** « Inverser A et B » : les cours en semaine A passent en B et inversement, en une transaction. */
export async function swapCourseWeeks(courseIds: number[]): Promise<PlacementResult> {
  return callClassMethod('courses', 'swap_weeks', { kwargs: { course_ids: courseIds } });
}

/** Échange deux cours : celui-ci prend la place visée, l'autre l'ancienne place de celui-ci. */
export async function swapCourses(courseId: number, otherId: number, timeslotId: number, weekType?: 'A' | 'B') {
  return callCourseMethod(courseId, 'swap_with', { other_id: otherId, timeslot_id: timeslotId, week_type: weekType ?? null });
}

// ==========================================
// CLIENTS D'API CRUD GÉNÉRIQUES V2
// ==========================================

export async function fetchGenericList(
  resourceName: string,
  skip: number = 0,
  limit: number = 1000,
  schoolId?: number,
  filters?: Record<string, any>,
  options: { signal?: AbortSignal } = {},
): Promise<{ total: number; items: any[] }> {
  let url = `/api/generic/${resourceName}?skip=${skip}&limit=${limit}`;
  if (schoolId !== undefined && schoolId !== null) {
    url += `&school_id=${schoolId}`;
  }
  if (filters) {
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== null) {
        // Une valeur non scalaire (tableau/objet — ex: le mapping du wizard de composition de
        // cours) doit être sérialisée en JSON avant l'URL-encodage : String([...]) produirait
        // "[object Object]", illisible côté serveur (voir generic.py, domain[key] reçoit alors la
        // chaîne brute et la parse lui-même avec json.loads). Une valeur déjà string traverse
        // inchangée pour ne rien changer au comportement existant (filtres scalaires classiques,
        // ex: address_city_id/zip_code).
        const raw = typeof value === 'string' ? value : JSON.stringify(value);
        url += `&${encodeURIComponent(key)}=${encodeURIComponent(raw)}`;
      }
    }
  }
  const response = await apiFetch(url, { signal: options.signal });
  return response.json();
}

// Récupère TOUS les enregistrements d'une ressource, en paginant par appels de fetchGenericList
// plutôt qu'un unique appel avec une limite arbitraire (1000, 2000, 5000...) codée en dur à chaque
// site d'appel — ce plafond tronquait silencieusement toute ressource qui le dépasserait un jour
// (aucune erreur, aucun avertissement, juste des lignes manquantes). Ne fait PAS de pagination
// serveur réelle (audit SEP-5, vague 2) : charge tout en mémoire, comme le faisaient déjà tous les
// appelants existants, juste sans plafond arbitraire et de façon homogène.
//
// Audit FRONT-4 (court terme) :
// - **pages en parallèle** : la première donne le total, les suivantes partent ensemble (elles
//   attendaient chacune la précédente) ; le tableau est assemblé une fois, sans `concat` répété ;
// - **annulation** : `signal` (celui que TanStack Query passe à sa `queryFn`) est transmis à chaque
//   `fetch` : quitter un écran ou changer de ressource interrompt les téléchargements en vol.
export const GENERIC_PAGE_SIZE = 500;

export async function fetchAllGenericItems(
  resourceName: string,
  schoolId?: number,
  filters?: Record<string, any>,
  options: { signal?: AbortSignal } = {},
): Promise<{ total: number; items: any[] }> {
  const first = await fetchGenericList(resourceName, 0, GENERIC_PAGE_SIZE, schoolId, filters, options);
  const total = first.total;
  // Garde-fou : une première page vide ou courte, ou un total incohérent, arrête là.
  if (first.items.length === 0 || first.items.length >= total) return { total, items: first.items };
  const skips: number[] = [];
  for (let skip = GENERIC_PAGE_SIZE; skip < total; skip += GENERIC_PAGE_SIZE) skips.push(skip);
  const pages = await Promise.all(skips.map(skip => fetchGenericList(resourceName, skip, GENERIC_PAGE_SIZE, schoolId, filters, options)));
  return { total, items: [first.items, ...pages.map(page => page.items)].flat() };
}

// ==========================================
// RECHERCHE AU SERVEUR (audit SEP-5 temps 2, architecture.md § 5.I et § 15.AT)
// ==========================================
// Domaine, ordre, page et projection calculés par le serveur (`?domain=`, `order=`, `skip/limit`,
// `fields=`), groupes et agrégats par `read_group` : les listes d'une ressource ne téléchargent plus
// la ressource entière pour la filtrer, la trier ou la regrouper dans le navigateur.

// Un échec de recherche lève une `ApiError` comme toute requête : un 400 signale une demande que le
// serveur refuse (filtre enregistré devenu invalide, champ non filtrable…).

/** Une recherche de lignes : tout est facultatif, la page par défaut est celle du serveur. */
export interface GenericSearchParams {
  /** Domaine à la façon d'Odoo, compilé au serveur (champs publiés filtrables). */
  domain?: unknown[] | null;
  /** Ordre à la façon d'Odoo (« name, begin_date desc ») ; champs publiés triables. */
  order?: string | null;
  offset?: number;
  limit?: number;
  /** Projection (`?fields=`) ; `null` : tous les champs. */
  fields?: string[] | null;
  /** Filtres d'égalité et `ids` de la route de liste (ceux d'un écran, `listConfig.filters`). */
  filters?: Record<string, unknown> | null;
  signal?: AbortSignal;
}

/** Taille d'une page de la route de liste (plafond du serveur, audit BACK-4). */
export const MAX_SEARCH_LIMIT = 1000;

function appendSearchParams(query: URLSearchParams, params: GenericSearchParams) {
  if (params.domain && params.domain.length) query.set('domain', JSON.stringify(params.domain));
  if (params.order) query.set('order', params.order);
  if (params.fields && params.fields.length) query.set('fields', params.fields.join(','));
  for (const [key, value] of Object.entries(params.filters || {})) {
    if (value === undefined || value === null) continue;
    query.set(key, typeof value === 'string' ? value : JSON.stringify(value));
  }
}

/** Une ligne de l'API générique : ses champs, connus à l'exécution. */
export type GenericRow = Record<string, unknown>;

/** Une page de lignes et le nombre total de lignes qui vérifient le domaine. */
export async function searchGenericList(resource: string, params: GenericSearchParams = {}): Promise<{ total: number; items: GenericRow[] }> {
  const query = new URLSearchParams();
  query.set('skip', String(params.offset ?? 0));
  query.set('limit', String(Math.min(params.limit ?? 100, MAX_SEARCH_LIMIT)));
  appendSearchParams(query, params);
  const response = await apiFetch(`/api/generic/${resource}?${query}`, { signal: params.signal });
  return response.json();
}

/** Toutes les lignes qui vérifient le domaine, par pages de 1 000 (la première donne le total, les
 *  suivantes partent ensemble) : l'option « Tout » d'une liste, ou l'ensemble d'une sélection. */
export async function searchAllGenericList(resource: string, params: Omit<GenericSearchParams, 'offset' | 'limit'> = {}): Promise<{ total: number; items: GenericRow[] }> {
  const first = await searchGenericList(resource, { ...params, offset: 0, limit: MAX_SEARCH_LIMIT });
  if (first.items.length === 0 || first.items.length >= first.total) return first;
  const offsets: number[] = [];
  for (let offset = MAX_SEARCH_LIMIT; offset < first.total; offset += MAX_SEARCH_LIMIT) offsets.push(offset);
  const pages = await Promise.all(offsets.map(offset => searchGenericList(resource, { ...params, offset, limit: MAX_SEARCH_LIMIT })));
  return { total: first.total, items: [first.items, ...pages.map(page => page.items)].flat() };
}

/** Identifiants de toutes les lignes qui vérifient le domaine (« sélectionner les N lignes »). */
export async function searchGenericIds(resource: string, params: Omit<GenericSearchParams, 'offset' | 'limit' | 'fields'> = {}): Promise<number[]> {
  const { items } = await searchAllGenericList(resource, { ...params, fields: ['id'] });
  return items.map(item => item.id as number);
}

/** Nombre de lignes qui vérifient le domaine (une page d'une ligne, sans autre champ que `id`). */
export async function countGenericList(resource: string, params: Omit<GenericSearchParams, 'offset' | 'limit' | 'fields' | 'order'> = {}): Promise<number> {
  const { total } = await searchGenericList(resource, { ...params, offset: 0, limit: 1, fields: ['id'] });
  return total;
}

/** Un groupe de `read_group` : valeur de chaque regroupement demandé (`[id, nom]` pour un lien),
 *  effectif (`__count`), agrégats (`champ:fonction`) et domaine de ses lignes (`__domain`). */
export interface ReadGroupGroup {
  __count: number;
  __domain: unknown[];
  [key: string]: unknown;
}

export interface ReadGroupParams {
  domain?: unknown[] | null;
  /** Regroupements (`champ`, ou `date:week`…), un au moins. */
  groupby: string[];
  /** Agrégats : `champ` (agrégat déclaré) ou `champ:sum|avg|min|max|count`. */
  aggregates?: string[];
  orderby?: string | null;
  lazy?: boolean;
  offset?: number;
  limit?: number;
  signal?: AbortSignal;
}

/** Groupes, effectifs et agrégats calculés par la base (`GET …/read_group`). */
export async function readGroup(resource: string, params: ReadGroupParams): Promise<{ length: number; groups: ReadGroupGroup[] }> {
  const query = new URLSearchParams();
  if (params.domain && params.domain.length) query.set('domain', JSON.stringify(params.domain));
  query.set('groupby', params.groupby.join(','));
  if (params.aggregates?.length) query.set('fields', params.aggregates.join(','));
  if (params.orderby) query.set('orderby', params.orderby);
  if (params.lazy === false) query.set('lazy', 'false');
  if (params.offset) query.set('offset', String(params.offset));
  if (params.limit) query.set('limit', String(Math.min(params.limit, MAX_SEARCH_LIMIT)));
  const response = await apiFetch(`/api/generic/${resource}/read_group?${query}`, { signal: params.signal });
  return response.json();
}

/** Un enregistrement par son id (GET /api/generic/{ressource}/{id}), ex. la page de réglages. */
export async function fetchGenericItem(resourceName: string, id: number): Promise<any> {
  const response = await apiFetch(`/api/generic/${resourceName}/${id}`);
  return response.json();
}

export async function createGenericItem(resourceName: string, payload: any): Promise<any> {
  const response = await apiFetch(`/api/generic/${resourceName}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });
  return response.json();
}

// Valeurs par défaut d'un nouvel enregistrement, dépendantes d'un contexte (ex: la sélection
// courante d'un panneau maître) — pendant de default_get() côté Odoo. À appeler depuis TOUT point
// d'entrée qui crée un nouvel objet (pas seulement un écran maître/détail précis), pour que
// n'importe quel modèle bénéficie automatiquement de son propre default_get() backend sans que le
// frontend ait à connaître sa logique.
export async function fetchDefaults(resourceName: string, context: Record<string, any> = {}): Promise<any> {
  try {
    const response = await apiFetch(`/api/generic/${resourceName}/defaults`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ context }),
    });
    return response.json();
  } catch (error) {
    // Valeurs par défaut indisponibles : la fiche s'ouvre vide plutôt que pas du tout.
    if (error instanceof ApiError) return {};
    throw error;
  }
}

/** Choix demandés par le serveur avant d'écrire (409 `CONFIRMATION_REQUIRED`), ou `null`. */
function confirmationSpec(error: unknown): any | null {
  return error instanceof ApiError && error.code === 'CONFIRMATION_REQUIRED' ? error.details.confirmation_required ?? null : null;
}

export async function updateGenericItem(resourceName: string, id: number, payload: any, confirmations?: Record<string, string>): Promise<any> {
  const query = confirmations ? `?confirmations=${encodeURIComponent(JSON.stringify(confirmations))}` : '';
  try {
    const response = await apiFetch(`/api/generic/${resourceName}/${id}${query}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });
    return await response.json();
  } catch (error) {
    // Confirmation à l'enregistrement (composables/useSaveConfirmation.ts) : le serveur demande des
    // choix avant d'écrire — boîte de dialogue, puis le même enregistrement rejoué avec les choix.
    const spec = confirmations ? null : confirmationSpec(error);
    if (!spec) throw error;
    const answers = await askSaveConfirmation(spec);
    if (!answers) throw new ConfirmationCancelledError($gettext('Enregistrement annulé.'));
    return updateGenericItem(resourceName, id, payload, answers);
  }
}

// Une confirmation demandée par le serveur (409 `CONFIRMATION_REQUIRED`) a été refusée : rien n'a
// été écrit. L'appelant ne la présente pas comme une erreur.
export class ConfirmationCancelledError extends Error {}

// Suppression, unitaire ou groupée : une seule requête, une seule transaction côté serveur. Si la
// suppression a des effets ailleurs (cours retirés de la grille…), le serveur répond d'abord 409
// `confirmation_required` sans rien écrire : la boîte de confirmation (useSaveConfirmation.ts)
// s'ouvre, puis la même suppression est rejouée, confirmée — audit d'architecture, SEP-4. Le
// résultat porte alors `confirmed: true`, pour que l'appelant recharge les données touchées.
async function deleteWithConfirmation(
  resourceName: string,
  send: (query: string) => Promise<Response>,
  confirmations?: Record<string, string>,
): Promise<any> {
  const query = confirmations ? `?confirmations=${encodeURIComponent(JSON.stringify(confirmations))}` : '';
  let response: Response;
  try {
    response = await send(query);
  } catch (error) {
    const spec = confirmations ? null : confirmationSpec(error);
    if (!spec) throw error;
    const answers = await askSaveConfirmation(spec);
    if (!answers) throw new ConfirmationCancelledError($gettext('Suppression annulée.'));
    return deleteWithConfirmation(resourceName, send, answers);
  }
  const result = await response.json();
  return confirmations ? { ...result, confirmed: true } : result;
}

export async function deleteGenericItem(resourceName: string, id: number): Promise<any> {
  return deleteWithConfirmation(resourceName, (query) => apiFetch(`/api/generic/${resourceName}/${id}${query}`, {
    method: 'DELETE',
  }));
}

// Duplication d'une sélection, tout ou rien (voir architecture.md § 15.AM) : une seule requête,
// une seule transaction côté serveur. Renvoie les copies, lues comme par getGenericItem.
export async function copyGenericItems(resourceName: string, ids: number[], defaults?: Record<string, any>): Promise<any[]> {
  const response = await apiFetch(`/api/generic/${resourceName}/copy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(defaults ? { ids, default: defaults } : { ids }),
  });
  return (await response.json()).items;
}

// Suppression d'une sélection, tout ou rien (voir architecture.md § 15.AJ) : une seule requête,
// une seule transaction côté serveur — jamais une boucle sur deleteGenericItem, qui laisserait une
// suppression partielle au premier refus.
export async function deleteGenericItems(resourceName: string, ids: number[]): Promise<{ status: string; deleted: number; confirmed?: boolean }> {
  return deleteWithConfirmation(resourceName, (query) => apiFetch(`/api/generic/${resourceName}/bulk_delete${query}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  }));
}

export async function callInstanceMethod(
  resourceName: string,
  id: number,
  methodName: string,
  payload: { args?: any[]; kwargs?: Record<string, any> } = {}
): Promise<any> {
  const response = await apiFetch(`/api/generic/${resourceName}/${id}/call/${methodName}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });
  return response.json();
}

export async function callClassMethod(
  resourceName: string,
  methodName: string,
  payload: { args?: any[]; kwargs?: Record<string, any> } = {}
): Promise<any> {
  const response = await apiFetch(`/api/generic/${resourceName}/call/${methodName}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });
  return response.json();
}

export async function fetchGenericActions(resourceName: string): Promise<any[]> {
  const response = await apiFetch(`/api/generic/${resourceName}/actions`);
  return response.json();
}

// ==========================================
// IMPRESSION PDF (voir architecture.md §22, backend/app/core/reports/)
// ==========================================
// Téléchargement via apiFetch() + blob, et NON par window.open()/<a href> comme le fait Odoo avec
// sa route /report/download : une navigation directe du navigateur ne porte pas l'en-tête
// X-Skolastix-Database, que resolve_database exige (428 sinon — voir core/database.py). Ce
// détour a l'avantage de garder l'impression sur le chemin unique d'apiFetch, donc de continuer à
// bénéficier du suivi du jeton d'écriture et des redirections d'authentification.
// Impression refusée parce que trop d'impressions sont déjà en cours (503, pool d'impression saturé
// — voir architecture.md §22.J). Seul échec PASSAGER de l'impression : l'appelant le présente comme
// une simple information (« réessayez dans un instant »), pas comme une erreur. Un délai dépassé
// (504) ou un échec du moteur (500) restent des erreurs : les relancer n'y changerait rien.
export class PrintBusyError extends Error {}

export async function downloadReport(
  reportName: string,
  ids: number[] = [],
  // Options propres à CE rapport (ex: show_breaks du rapport "emploi du temps") — encodées en un
  // unique paramètre `params` (objet JSON), jamais en query params de premier niveau : voir
  // api/report.py::generate_report, même raison (la route générique ne connaît aucun rapport en
  // particulier, seul `get_values(db, ids, params)` lit ces clés).
  reportParams: Record<string, unknown> = {},
): Promise<void> {
  const query = new URLSearchParams();
  if (ids.length) query.set('ids', ids.join(','));
  if (Object.keys(reportParams).length) query.set('params', JSON.stringify(reportParams));

  let response: Response;
  try {
    response = await apiFetch(`/api/report/${reportName}?${query}`);
  } catch (error) {
    if (error instanceof ApiError && error.code === 'PRINT_QUEUE_FULL') throw new PrintBusyError(error.message);
    throw error;
  }

  await saveResponseAsFile(response, `${reportName}.pdf`);
}

// Enregistre le corps d'une réponse comme un fichier téléchargé. Nom de fichier calculé côté
// serveur (en-tête Content-Disposition, équivalent de print_report_name chez Odoo), jamais
// reconstruit ici — sinon deux sources de vérité pour le même nom. Partagé par l'impression et
// l'export générique.
async function saveResponseAsFile(response: Response, fallbackName: string): Promise<void> {
  const disposition = response.headers.get('Content-Disposition') || '';
  const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1] || fallbackName;

  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  // Révocation différée : le navigateur lit l'URL `blob:` APRÈS le clic, de façon asynchrone. La
  // révoquer aussitôt donnait, sous Chromium, un fichier téléchargé vide (constaté sur l'export
  // CSV par le test Playwright data-export.spec.ts) — un délai généreux ne coûte que la mémoire du
  // fichier pendant ce temps.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

// ==========================================
// IMPORT ET EXPORT GÉNÉRIQUES (voir architecture.md § 29, core/data_exchange/)
// ==========================================

export type ExportFormat = 'xlsx' | 'ods' | 'csv';

export interface ExportRequest {
  fields: string[];
  ids?: number[];
  format: ExportFormat;
  labels?: Record<string, string>;
  import_compatible?: boolean;
}

// Fichier d'export d'une ressource : le serveur vérifie le groupe « Export de données » ET le droit
// de lecture, et ne sort que les lignes que l'utilisateur peut lire.
export async function downloadExport(resource: string, request: ExportRequest): Promise<void> {
  const response = await apiFetch(`/api/generic/${resource}/export`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  });
  await saveResponseAsFile(response, `${resource}.${request.format}`);
}

export interface ExchangeField {
  name: string;
  label: string;
  kind: 'column' | 'many2one' | 'related' | 'computed' | 'many2many' | 'one2many';
  resource: string | null;
  importable: boolean;
  exportable: boolean;
  required: boolean;
}

// Assistant d'import d'une ressource (core/data_exchange/wizard.py) : ses étapes, construites pour
// la ressource (champs proposés dans la correspondance), et l'enregistrement initial de l'assistant,
// complété de la ressource visée — que chaque étape repasse au serveur (rpcParams).
export async function fetchImportWizard(resource: string): Promise<{ action: any; model: Record<string, any> }> {
  const [actionResponse, modelResponse] = await Promise.all([
    apiFetch(`/api/generic/${resource}/import_action`),
    apiFetch('/api/generic/wizard_data_imports/1'),
  ]);
  return { action: await actionResponse.json(), model: { ...(await modelResponse.json()), target_resource: resource } };
}

// Champs exportables et importables d'une ressource (catalogue déduit du modèle côté serveur).
export async function fetchExchangeFields(resource: string): Promise<ExchangeField[]> {
  const response = await apiFetch(`/api/generic/${resource}/exchange_fields`);
  return response.json();
}
