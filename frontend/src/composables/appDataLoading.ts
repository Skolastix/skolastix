/**
 * Chargement des données de l'application (App.vue) : le premier chargement, au démarrage, et le
 * rechargement complet quand les données ont changé sous nos pieds (jeton d'écriture périmé, par
 * exemple à la fin d'un calcul lancé ailleurs). architecture.md § 15.AT, « Fraîcheur des données ».
 *
 * Les deux ne font pas la même chose :
 * - au démarrage, seules les données des modules sont lues (la grille d'emploi du temps, dont
 *   dépendent le score et le suivi d'un calcul en cours), sans rien invalider (`initial`). L'écran
 *   générique affiché charge lui-même ses données : sa liste (requêtes de `GenericList` ou de
 *   `useListFormScreen`, activées dès que la feuille est classée), sa liste de détail (relue à
 *   l'arrivée du schéma et des lignes du maître). L'invalider ici relisait la première page qui venait
 *   d'arriver — une seconde lecture au chargement de la page ;
 * - au rechargement, tout est relu : les données des modules, et le panneau générique affiché, que
 *   l'invalidation relit (liste, détail).
 */
import type { ModuleReloadOptions } from '../modules/registry';

export interface AppDataLoadingOptions {
  /** Données des modules (branchement `reloadData`, modules/registry.ts). */
  reloadModuleData: (options?: ModuleReloadOptions) => Promise<void> | void;
  /** Relit le panneau générique affiché : sa liste et sa liste de détail (useListFormScreen.ts). */
  refreshActiveGenericPanel: () => Promise<void>;
}

export interface AppDataLoading {
  /** Démarrage (base choisie, schéma lu, modules activés). */
  loadAtStartup: () => void;
  /** Rechargement global : les données ont changé côté serveur. */
  reloadAll: () => void;
}

export function createAppDataLoading(options: AppDataLoadingOptions): AppDataLoading {
  return {
    loadAtStartup() {
      void options.reloadModuleData({ initial: true });
    },
    reloadAll() {
      void options.reloadModuleData();
      void options.refreshActiveGenericPanel();
    },
  };
}
