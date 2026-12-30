// Sauvegarde d'un calcul fait dans le navigateur, pour le reprendre après la fermeture de son onglet
// (audit d'architecture SEP-1 point 7, architecture.md § 26.H « Reprise après fermeture »).
//
// - Le Worker du calcul écrit la sauvegarde (`createCheckpointWriter`) : seulement quand le meilleur
//   score progresse, et au plus toutes les 30 s — le `Schedule` pèse environ 1,1 Mo sur la base de
//   démonstration. Une reprise perd donc au plus 30 s de calcul.
// - La page l'efface dès que le résultat est enregistré, refusé ou abandonné.
// - Stockage : IndexedDB, qui survit au redémarrage du navigateur (`localStorage` serait trop petit).
//   Une seule sauvegarde par base (un seul calcul à la fois par base, verrou du serveur), sous la clé
//   du nom de la base.
// - Web Locks (`navigator.locks`) : l'onglet qui calcule tient un verrou du navigateur au nom de la
//   base. Un autre onglet qui le trouve tenu sait que le calcul vit ailleurs ; libre, l'onglet qui
//   calculait est mort, et la reprise peut être proposée tout de suite.
//
// Le stockage passe par l'interface `CheckpointStore` : IndexedDB dans l'application, une version en
// mémoire dans les tests (happy-dom n'a pas d'IndexedDB).
import type { LoopCounters, LoopLimits } from './solveLoop';
import type { SolverProblemKind } from './api';

/** Ce que l'utilisateur a lancé : de quoi enchaîner la suite du calcul après une reprise, ou le relancer. */
export type SolveLaunch =
  | {
    entry: 'solve'; kind: 'COURSE_PLACEMENT' | 'CLASSROOM_ASSIGNMENT'; optimizeTarget?: 'TEACHER' | 'DIVISION';
    courseIds?: number[]; selection: { maxNoProgressSeconds?: number; softFreeze?: boolean };
  }
  | { entry: 'optimize'; maxComputeSeconds: number; maxNoProgressSeconds: number; replaceRoomsWithGroups: boolean };

/** Partie de la sauvegarde fournie par la page au lancement de chaque passe. */
export interface CheckpointMeta {
  database: string;
  userId: number | null;
  leaseId: string;
  engineVersion: string;
  launch: SolveLaunch;
  // Rang du calcul sous ce bail (1, puis 2 : passe souple, phase « salles » d'« Optimiser »).
  step: number;
  totalSteps: number;
  // Domaine de cette passe, et son gel souple (placement d'une sélection).
  kind: SolverProblemKind;
  passSoftFreeze: boolean;
  idByIndex: number[];
}

/** Sauvegarde complète : la partie de la page, plus l'état de la boucle écrit par le Worker. */
export interface SolveCheckpoint extends CheckpointMeta {
  schedule: string;
  limits: LoopLimits;
  counters: LoopCounters;
  savedAt: number;
}

export interface CheckpointStore {
  get(database: string): Promise<SolveCheckpoint | null>;
  put(checkpoint: SolveCheckpoint): Promise<void>;
  /** Efface la sauvegarde de la base ; `leaseId` : seulement si elle porte encore ce bail. */
  delete(database: string, leaseId?: string): Promise<void>;
}

/** Clé d'une base : son nom, ou « » pour l'instance à une seule base. */
export function checkpointKey(database: string | null | undefined): string {
  return database || '';
}

// Intervalle minimal entre deux sauvegardes.
export const CHECKPOINT_MIN_INTERVAL_MS = 30_000;

/**
 * Décide et écrit les sauvegardes d'une passe, du côté du Worker. Première sauvegarde à la première
 * amélioration, puis à chaque amélioration distante d'au moins 30 s de la précédente. Une écriture en
 * échec (quota, navigation privée) n'arrête pas le calcul : il perd seulement sa reprise.
 */
export function createCheckpointWriter(
  store: CheckpointStore, meta: CheckpointMeta, now: () => number = Date.now, minIntervalMs = CHECKPOINT_MIN_INTERVAL_MS,
) {
  let lastSavedAt: number | null = null;
  return async function checkpoint(schedule: string, counters: LoopCounters, limits: LoopLimits, improved: boolean): Promise<boolean> {
    if (!improved) return false;
    const at = now();
    if (lastSavedAt !== null && at - lastSavedAt < minIntervalMs) return false;
    try {
      await store.put({ ...meta, schedule, limits, counters, savedAt: at });
      lastSavedAt = at;
      return true;
    } catch {
      return false;
    }
  };
}

/** Stockage en mémoire (tests). */
export function memoryCheckpointStore(): CheckpointStore & { records: Map<string, SolveCheckpoint> } {
  const records = new Map<string, SolveCheckpoint>();
  return {
    records,
    async get(database) {
      return records.get(database) ?? null;
    },
    async put(checkpoint) {
      records.set(checkpoint.database, structuredClone(checkpoint));
    },
    async delete(database, leaseId) {
      if (leaseId === undefined || records.get(database)?.leaseId === leaseId) records.delete(database);
    },
  };
}

const IDB_NAME = 'skolastix-solver';
const IDB_STORE = 'checkpoints';

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(IDB_NAME, 1);
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(IDB_STORE)) request.result.createObjectStore(IDB_STORE, { keyPath: 'database' });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function transaction<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest | void): Promise<T | undefined> {
  return openDatabase().then((database) => new Promise<T | undefined>((resolve, reject) => {
    const tx = database.transaction(IDB_STORE, mode);
    const request = run(tx.objectStore(IDB_STORE));
    tx.oncomplete = () => {
      database.close();
      resolve(request ? (request.result as T) : undefined);
    };
    tx.onerror = () => {
      database.close();
      reject(tx.error);
    };
    tx.onabort = () => {
      database.close();
      reject(tx.error);
    };
  }));
}

/** Stockage IndexedDB (fil principal et Worker) ; `null` si le navigateur n'en a pas. */
export function indexedDbCheckpointStore(): CheckpointStore | null {
  if (typeof indexedDB === 'undefined') return null;
  return {
    async get(database) {
      return (await transaction<SolveCheckpoint>('readonly', (store) => store.get(database))) ?? null;
    },
    async put(checkpoint) {
      await transaction('readwrite', (store) => store.put(checkpoint));
    },
    async delete(database, leaseId) {
      await transaction('readwrite', (store) => {
        if (leaseId === undefined) return store.delete(database);
        // Effacement conditionnel, dans la même transaction que la lecture.
        const read = store.get(database);
        read.onsuccess = () => {
          if ((read.result as SolveCheckpoint | undefined)?.leaseId === leaseId) store.delete(database);
        };
        return undefined;
      });
    },
  };
}

// ---------------------------------------------------------------------------------------------
// Verrou du navigateur (Web Locks)
// ---------------------------------------------------------------------------------------------

export function solveLockName(database: string): string {
  return `skolastix-solve:${database}`;
}

/**
 * Tente de prendre, SANS attendre (`ifAvailable`), le verrou du navigateur du calcul de cette base.
 * - `held` : un autre onglet de ce navigateur le tient — le calcul vit ailleurs ;
 * - sinon, une fonction qui le rend : le verrou reste à cet onglet jusqu'à son appel (ou jusqu'à la
 *   fermeture de l'onglet, que le navigateur constate de lui-même) ;
 * - `unsupported` : navigateur sans Web Locks (on fait comme si le verrou était libre).
 */
export function tryHoldSolveLock(database: string): Promise<(() => void) | 'held' | 'unsupported'> {
  const locks = typeof navigator !== 'undefined' ? (navigator as Navigator & { locks?: LockManager }).locks : undefined;
  if (!locks || typeof locks.request !== 'function') return Promise.resolve('unsupported');
  return new Promise((resolve) => {
    locks.request(solveLockName(database), { ifAvailable: true }, (lock) => {
      if (!lock) {
        resolve('held');
        return undefined;
      }
      return new Promise<void>((release) => resolve(() => release()));
    }).catch(() => resolve('unsupported'));
  });
}
