// Sélection de la base courante côté navigateur (voir architecture.md, multi-base, § 16.E).
//
// Deux mémoires :
// - le cookie `skolastix_db`, commun à tous les onglets, jamais HttpOnly : il dit quelle base ouvrir
//   au prochain chargement d'une page (nouvel onglet, rechargement) ;
// - la base DE CET ONGLET, lue dans le cookie au premier accès puis gardée en mémoire : c'est elle
//   que porte l'en-tête X-Skolastix-Database de chaque requête (services/api.ts). Un autre onglet
//   qui change de base change le cookie, jamais la base de cet onglet ; l'écart se voit
//   (`databaseChangedElsewhere`), et l'interface le signale par un bandeau qui bloque
//   l'enregistrement tant que l'utilisateur n'est pas revenu à sa base (DatabaseChangedBanner.vue).
const COOKIE_NAME = 'skolastix_db';

let tabDatabase: string | null | undefined;

/** Base désignée par le cookie, celle qu'ouvrira la prochaine page chargée. */
export function getCookieDatabase(): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${COOKIE_NAME}=([^;]*)`));
  // Une valeur vide (cookie présent mais sans contenu, ex: certains environnements n'expirent pas
  // un Max-Age=0 aussi agressivement qu'un vrai navigateur) n'est jamais un slug de base valide
  // (voir db_registry.py::SLUG_PATTERN, backend) — traitée comme "aucune base sélectionnée".
  if (!match || !match[1]) return null;
  return decodeURIComponent(match[1]);
}

/** Base de cet onglet (celle du cookie au chargement de la page, puis celle que l'onglet choisit). */
export function getSelectedDatabase(): string | null {
  if (tabDatabase === undefined) tabDatabase = getCookieDatabase();
  return tabDatabase;
}

export function setSelectedDatabase(slug: string): void {
  tabDatabase = slug;
  document.cookie = `${COOKIE_NAME}=${encodeURIComponent(slug)}; path=/; SameSite=Lax`;
}

export function clearSelectedDatabase(): void {
  tabDatabase = null;
  document.cookie = `${COOKIE_NAME}=; path=/; SameSite=Lax; Max-Age=0`;
}

/** Un autre onglet a ouvert une autre base depuis le chargement de celui-ci. */
export function databaseChangedElsewhere(): boolean {
  const tab = getSelectedDatabase();
  return !!tab && getCookieDatabase() !== tab;
}

/** « Revenir à cette base » : le cookie reprend la base de cet onglet. */
export function restoreTabDatabase(): void {
  const tab = getSelectedDatabase();
  if (tab) setSelectedDatabase(tab);
}

/** Tests uniquement : oublie la base mémorisée par l'onglet. */
export function resetTabDatabaseForTests(): void {
  tabDatabase = undefined;
}
