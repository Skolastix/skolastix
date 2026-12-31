// Branchements du module timetable_solver sur l'application (voir modules/registry.ts, AppHooks) :
// suivi des calculs lancés côté serveur, calcul dans le navigateur (WebAssembly), aide au
// placement, score de l'emploi du temps. Repris d'App.vue (specs/archive/plan_modularite.md § 5.9, lot 7) sans
// changement de comportement : App.vue appelle ces branchements sans rien savoir du calcul, et
// fonctionne sans eux quand le module n'est pas chargé (placement des cours à la main).
import { ref } from 'vue';
import type { AppHooks, AppHost, CourseHeatmap, PlaceCoursesOptions, TimetableScore } from '../registry';
import { callInstanceMethod } from '../../services/api';
import { errorMessage } from '../../services/apiError';
import * as api from './api';
import { useClientSolve, type SolveCheckpoint, type SolveLaunch } from './useClientSolve';
import { useLocalHeatmap } from './useLocalHeatmap';
import { compareScore, mostDegradedConstraint, scoreLevels } from './scoreComparison';
import { scoreSummary } from './scoreDetail';
import { $gettext, $ngettext } from '../../i18n';
import { notifyLocally } from '../../services/pwa';
import { reportPlacement, takePlacementSnapshot, type PlacementSnapshot } from './placementReport';
import type { ProgressMetrics, SolverReport, StopRule } from './progress';

// État d'un calcul en cours, lu par SolverProgressOverlay.vue — que le calcul tourne sur le serveur
// (sondage de GET /api/solver/status) ou dans le navigateur (useClientSolve.ts).
export const solverProgress = ref<{ hard_score: number; medium_score?: number; soft_score: number } | null>(null);
export const solverElapsedSeconds = ref<number | null>(null);
export const solverTimeLimitSeconds = ref<number | null>(null);
// QUEUED : une résolution est demandée mais n'a pas encore obtenu d'emplacement (voir
// solver_orchestration.py::SolverState, "Concurrence des résolutions") — la base reste normalement
// modifiable tant que ce statut dure, seul SOLVING bloque l'écriture (mode exclusif, côté backend).
export const solverIsQueued = ref<boolean>(false);
export const solverQueuePosition = ref<number | null>(null);
export const solverQueueLength = ref<number>(0);
// kind/pipeline_step/pipeline_total_steps (voir plan salles §4) : distinguent placement/attribution
// des salles/optimisation, y compris les 2 phases du pipeline /optimize.
export const solverKind = ref<string | null>(null);
export const solverPipelineStep = ref<number>(1);
export const solverPipelineTotalSteps = ref<number>(1);
// Suivi d'un calcul (spec.md, « Suivre un calcul, puis son bilan » ; architecture.md § 26.N) :
// chiffres métier de la phase (départ et dernier), ancienneté de la dernière amélioration, règle
// d'arrêt, rythme d'actualisation (3 s : sondage du serveur ; 5 s : paquets du navigateur), et le
// bilan du calcul fini, affiché jusqu'à ce que l'utilisateur le ferme.
export const solverMetrics = ref<ProgressMetrics | null>(null);
export const solverInitialMetrics = ref<ProgressMetrics | null>(null);
export const solverSecondsSinceImprovement = ref<number | null>(null);
export const solverStopRule = ref<StopRule | null>(null);
export const SERVER_REFRESH_SECONDS = 3;
export const solverRefreshSeconds = ref<number>(SERVER_REFRESH_SECONDS);
export const solverReport = ref<SolverReport | null>(null);
// Message affiché pendant un calcul dans le navigateur (ex. réseau coupé, résultat en attente).
export const solverNotice = ref<string | null>(null);

// Voile chez l'auteur, bandeau chez les autres (audit d'architecture SEP-1 point 8, décision du
// 2026-12-29, dans les deux modes) : le voile, la progression et « Arrêter » ne s'affichent que chez
// l'auteur du calcul — tous ses onglets pour un calcul serveur, le seul onglet qui calcule pour un
// calcul dans le navigateur. Partout ailleurs, ce bandeau (SolverRunningBanner.vue), sans voile :
// la lecture reste permise, une écriture reçoit le refus 423 du serveur. Il interroge `/status`
// toutes les BANNER_REFRESH_SECONDS pour disparaître à la fin du calcul.
export interface SolverBanner {
  mode: 'client' | 'server';
  mine: boolean;
  queued: boolean;
  kind: string | null;
  byName: string | null;
  at: string | null;
  stale: boolean;
  silentSeconds: number | null;
  canStop: boolean;
}
export const solverBanner = ref<SolverBanner | null>(null);
export const BANNER_REFRESH_SECONDS = 45;

// Mode client (navigateur/WASM, plan_migration_multi_solver.md §5.x) — `clientSolveActive`
// distingue, pour stopSolve ci-dessous, lequel des deux chemins est actuellement en cours (annuler
// un Worker local n'a rien à voir avec POST /api/solver/stop) ; les refs ci-dessus restent la
// SEULE source de vérité pour SolverProgressOverlay.vue, quel que soit le chemin. Exporté pour le
// seul bandeau « gardez l'onglet ouvert » de cette couche (architecture.md § 26.H).
export const clientSolveActive = ref<boolean>(false);

// Reprise d'un calcul fait dans le navigateur après la fermeture de son onglet (audit d'architecture
// SEP-1 point 7, décision du 2026-12-29) : à l'ouverture, une sauvegarde trouvée dans ce navigateur
// donne une proposition, affichée par SolverResumeBanner.vue :
// - `ready` : « Votre calcul a été interrompu à 6 min 40 (onglet fermé). Personne n'a modifié la
//   grille depuis. [Reprendre le calcul] [Abandonner] » ;
// - `impossible` : la grille a été modifiée ou un calcul lancé entre-temps (`taken` : par qui, à
//   quelle heure, avec [Relancer]), ou le moteur a changé (`outdated`).
export interface SolverResumeOffer {
  state: 'ready' | 'impossible';
  reason: 'taken' | 'outdated' | null;
  kind: string;
  // Temps de calcul atteint à la dernière sauvegarde, et heure de celle-ci.
  elapsedSeconds: number;
  savedAt: number;
  takenByName: string | null;
  takenAt: string | null;
}
export const solverResumeOffer = ref<SolverResumeOffer | null>(null);
let pendingCheckpoint: SolveCheckpoint | null = null;

let host: AppHost;
let clientSolve: ReturnType<typeof useClientSolve>;

// Heatmap locale (mode client, WASM, plan_migration_multi_solver.md §5.4) — voir
// useLocalHeatmap.ts pour le détail complet du cache/invalidation.
const localHeatmap = useLocalHeatmap();

// RPC d'assistant pouvant tourner côté navigateur (plan_migration_multi_solver.md §5.x) — un RPC
// absent d'ici suit toujours le vrai appel serveur (voir rpcOverride ci-dessous), quel que soit le
// mode. `mutatedResources` : mêmes valeurs que ce que le VRAI RPC renvoie (voir
// wizards/course_placement.py, wizards/classroom_assignment.py) — l'assistant générique dispatche
// un CustomEvent `resource:mutated` par entrée, peu importe d'où vient le résultat.
// `rpc_start_optimize` (wizards/optimize_timetable.py, pipeline à 1 ou 2 phases) n'a pas sa place
// dans cette table : ni un domaine solveur unique, ni les mêmes kwargs — traité à part dans
// rpcOverride ci-dessous (clientSolve.runOptimizePipeline).
const SOLVER_RPC: Record<string, { kind: 'COURSE_PLACEMENT' | 'CLASSROOM_ASSIGNMENT'; mutatedResources: string[] }> = {
  rpc_start_course_placement: { kind: 'COURSE_PLACEMENT', mutatedResources: ['courses'] },
  rpc_start_classroom_assignment: { kind: 'CLASSROOM_ASSIGNMENT', mutatedResources: ['course_classroom_requirements'] },
};
const OPTIMIZE_PIPELINE_RPC = 'rpc_start_optimize';
const OPTIMIZE_PIPELINE_MUTATED_RESOURCES = ['courses', 'course_classroom_requirements'];

// Remplace l'appel RPC réel (voir GenericWizard.vue::rpcOverride) UNIQUEMENT si (a) ce step appelle
// un RPC solveur connu ET (b) le mode courant est "client" — sinon renvoie `null`, et
// GenericWizard.vue appelle le vrai RPC comme toujours. L'assistant reste ouvert tel quel dans les
// deux cas (ex : le choix TEACHER/DIVISION d'« Attribuer les salles » continue de se faire dans le
// MÊME formulaire, que le calcul tourne ensuite côté serveur ou côté navigateur).
//
// Le calcul lui-même N'EST PAS attendu ici (la modale restait sinon ouverte, avec SON PROPRE
// spinner, pendant toute la durée du calcul — masquant SolverProgressOverlay, qui lit les MÊMES
// refs que le chemin serveur). Même sémantique que ce chemin serveur, dont le thread Python ne
// l'est pas non plus (fire-and-forget) : la modale se ferme tout de suite, `resource:mutated` part
// immédiatement, et la couche de progression prend le relais ; les données sont rechargées une
// fois le calcul RÉEL terminé (équivalent client de checkStatus() sur la transition SOLVING ->
// fini côté serveur).
// Placement d'une sélection (spec.md, « Placer une sélection de cours ») : photo des cours prise
// avant le calcul, pour le bilan de fin (placementReport.ts). Calcul serveur : la photo attend dans
// `serverPlacementCandidate` que l'assistant confirme le lancement (backgroundJobStarted), puis dans
// `serverPlacementPending` la fin du calcul (checkStatus). Une demande refusée par le serveur
// n'appelle jamais backgroundJobStarted : sa photo est écrasée par la demande suivante.
let serverPlacementCandidate: PlacementSnapshot | null = null;
let serverPlacementPending: PlacementSnapshot | null = null;

/** Paramètres d'un RPC de calcul, tels que l'assistant les envoie (champs de son brouillon, voir les
 *  assistants du serveur : wizards/course_placement.py, wizards/optimize_timetable.py…). */
type SolverRpcKwargs = {
  course_ids?: number[];
  soft_freeze?: boolean;
  optimize_target?: 'TEACHER' | 'DIVISION';
  max_compute_seconds?: number;
  max_no_progress_seconds?: number;
  replace_rooms_with_groups?: boolean;
};

async function snapshotSelection(rpc: string, kwargs: SolverRpcKwargs): Promise<PlacementSnapshot | null> {
  if (rpc !== 'rpc_start_course_placement' || !Array.isArray(kwargs.course_ids)) return null;
  try {
    return await takePlacementSnapshot(kwargs.course_ids, !!kwargs.soft_freeze);
  } catch {
    return null; // Pas de bilan, mais le calcul part quand même.
  }
}

async function rpcOverride(rpc: string, kwargs: SolverRpcKwargs): Promise<{ status: string; mutated_resources: string[] } | null> {
  const isOptimizePipeline = rpc === OPTIMIZE_PIPELINE_RPC;
  const entry = SOLVER_RPC[rpc];
  if (!isOptimizePipeline && !entry) return null;
  const mode = await api.fetchSolverMode();
  const snapshot = await snapshotSelection(rpc, kwargs);
  if (mode.execution_mode !== 'client') {
    serverPlacementCandidate = snapshot;
    return null;
  }

  const courseIds = Array.isArray(kwargs.course_ids) ? kwargs.course_ids : undefined;
  // Prise du verrou AVANT de fermer l'assistant (audit d'architecture SEP-1) : un refus (calcul déjà
  // en cours, nouvelle version du moteur) s'affiche dans l'assistant, comme une erreur de son étape.
  await clientSolve.claim(isOptimizePipeline ? 'OPTIMIZE_COURSE_PLACEMENT' : entry!.kind, { ...kwargs });
  const mutatedResources = isOptimizePipeline ? OPTIMIZE_PIPELINE_MUTATED_RESOURCES : entry!.mutatedResources;
  // Réglages de l'assistant « Optimiser » : des champs obligatoires de son brouillon, toujours envoyés.
  followClientSolve(() => (isOptimizePipeline
    ? clientSolve.runOptimizePipeline(kwargs.max_compute_seconds!, kwargs.max_no_progress_seconds!, kwargs.replace_rooms_with_groups!)
    : clientSolve.runSolve(entry!.kind, kwargs.optimize_target, courseIds, {
      maxNoProgressSeconds: kwargs.max_no_progress_seconds, softFreeze: !!kwargs.soft_freeze,
    })), snapshot);

  return { status: 'success', mutated_resources: mutatedResources };
}

// Suit un calcul fait dans ce navigateur, lancé par un assistant, repris ou relancé : le voile est
// celui de cet onglet ; à la fin, notification (l'onglet prévient lui-même s'il n'est pas au premier
// plan, le serveur n'en sait rien — architecture.md § 32.E) et rechargement des données.
function followClientSolve(run: () => Promise<{ cancelled: boolean }>, snapshot: PlacementSnapshot | null) {
  clientSolveActive.value = true;
  solverBanner.value = null;
  stopBannerPolling();
  run()
    .then(({ cancelled }) => {
      if (snapshot) void reportPlacement(snapshot, host.notify);
      return notifyLocally(
        cancelled ? 'solver_stopped' : 'solver_done', 'Skolastix',
        cancelled ? $gettext('Calcul arrêté.') : $gettext('Calcul terminé.'),
      );
    })
    .catch((err: unknown) => {
      // Calcul interrompu (verrou repris pendant une coupure, moteur périmé) : le bilan le dit déjà
      // (comportements des codes, `errorBehaviors` ci-dessous).
      host.notifyError(err, $gettext('Erreur pendant la résolution.'));
      void notifyLocally('solver_failed', 'Skolastix', $gettext('Le calcul a échoué.'));
    })
    .finally(() => {
      clientSolveActive.value = false;
      localHeatmap.invalidate();
      host.reloadData();
    });
}

// ---------------------------------------------------------------------------------------------
// Reprise après la fermeture de l'onglet (SEP-1 point 7)
// ---------------------------------------------------------------------------------------------

// À l'ouverture de l'application, avant le premier sondage de `/status` : une sauvegarde de calcul
// dans ce navigateur ? Le bail est échangé contre un nouveau si personne n'a écrit (useClientSolve.ts,
// `probeResume`), et la proposition s'affiche. Tant qu'elle est affichée, le bandeau « calcul en
// cours » n'a pas lieu d'être : c'est le calcul de cet onglet, en attente de la réponse.
async function offerResume() {
  let probe: Awaited<ReturnType<typeof clientSolve.probeResume>>;
  try {
    probe = await clientSolve.probeResume();
  } catch (err) {
    console.warn('Reprise du calcul impossible à vérifier', err);
    return;
  }
  if (probe.state === 'already_saved') {
    host.notify('success', $gettext('Le résultat du calcul interrompu avait déjà été enregistré.'));
    return;
  }
  if (probe.state !== 'ready' && probe.state !== 'impossible') return;
  pendingCheckpoint = probe.checkpoint;
  solverResumeOffer.value = {
    state: probe.state,
    reason: probe.state === 'impossible' ? probe.reason : null,
    kind: probe.checkpoint.kind,
    elapsedSeconds: probe.checkpoint.counters.elapsed,
    savedAt: probe.checkpoint.savedAt,
    takenByName: probe.state === 'impossible' ? probe.takenByName : null,
    takenAt: probe.state === 'impossible' ? probe.takenAt : null,
  };
}

/** « Reprendre le calcul » : le voile réapparaît, la boucle repart de la sauvegarde avec le budget
 *  restant, puis la suite du calcul s'enchaîne (passe souple, phase « salles »). */
export function resumeSolve() {
  const checkpoint = pendingCheckpoint;
  solverResumeOffer.value = null;
  pendingCheckpoint = null;
  if (!checkpoint) return;
  followClientSolve(() => clientSolve.resume(checkpoint), null);
}

/** « Abandonner » : le verrou est rendu, la sauvegarde effacée. */
export async function abandonResume() {
  solverResumeOffer.value = null;
  pendingCheckpoint = null;
  try {
    await clientSolve.abandon();
    host.notify('success', $gettext('Calcul abandonné : la grille est de nouveau modifiable.'));
  } finally {
    void checkStatus();
  }
}

/** Ferme le message d'une reprise impossible. */
export function dismissResume() {
  solverResumeOffer.value = null;
  pendingCheckpoint = null;
}

/** « Relancer » (reprise impossible : la grille a changé) : le même calcul, depuis le début, sur les
 *  données d'aujourd'hui. */
export async function relaunchSolve() {
  const launch: SolveLaunch | undefined = pendingCheckpoint?.launch;
  dismissResume();
  if (!launch) return;
  try {
    if (launch.entry === 'optimize') {
      await clientSolve.claim('OPTIMIZE_COURSE_PLACEMENT', {
        max_compute_seconds: launch.maxComputeSeconds, max_no_progress_seconds: launch.maxNoProgressSeconds,
        replace_rooms_with_groups: launch.replaceRoomsWithGroups,
      });
      followClientSolve(() => clientSolve.runOptimizePipeline(launch.maxComputeSeconds, launch.maxNoProgressSeconds, launch.replaceRoomsWithGroups), null);
      return;
    }
    const kwargs = { optimize_target: launch.optimizeTarget, course_ids: launch.courseIds, soft_freeze: !!launch.selection.softFreeze };
    const snapshot = launch.courseIds ? await snapshotSelection('rpc_start_course_placement', kwargs) : null;
    await clientSolve.claim(launch.kind, kwargs);
    followClientSolve(() => clientSolve.runSolve(launch.kind, launch.optimizeTarget, launch.courseIds, launch.selection), snapshot);
  } catch (err: unknown) {
    host.notify('error', errorMessage(err, $gettext('Impossible de lancer le calcul.')));
  }
}

async function startUp() {
  await offerResume();
  await checkStatus();
}

let pollingInterval: number | undefined;
let bannerInterval: number | undefined;
// Cet onglet affiche le voile d'un calcul serveur (le sien).
let followingJob = false;

function stopBannerPolling() {
  if (bannerInterval) {
    window.clearInterval(bannerInterval);
    bannerInterval = undefined;
  }
}

function stopPolling() {
  if (pollingInterval) {
    window.clearInterval(pollingInterval);
    pollingInterval = undefined;
  }
}

// Un calcul est en cours, mais cet onglet n'en affiche pas le voile : celui d'un autre utilisateur,
// ou le calcul de l'utilisateur qui tourne dans un autre onglet de son navigateur.
function showBanner(res: Awaited<ReturnType<typeof api.fetchTimetableStatus>>) {
  stopPolling();
  if (followingJob) {
    // Cet onglet suivait un calcul (voile ouvert par backgroundJobStarted) qui n'est pas celui en
    // cours : le sien a été refusé, ou il est fini et un autre a pris la place.
    followingJob = false;
    host.loading.value = false;
  }
  solverBanner.value = {
    mode: res.mode === 'client' ? 'client' : 'server',
    mine: res.is_mine === true,
    queued: res.status === 'QUEUED',
    kind: res.kind,
    byName: res.requested_by_name ?? null,
    at: res.requested_at ?? null,
    stale: res.lease_stale === true,
    silentSeconds: res.silent_seconds ?? null,
    canStop: res.can_stop === true,
  };
  if (!bannerInterval) bannerInterval = window.setInterval(checkStatus, BANNER_REFRESH_SECONDS * 1000);
}

// Sondage d'une résolution : au démarrage (une résolution lancée par un autre onglet ou un autre
// utilisateur peut être en cours), puis toutes les 3 s tant qu'elle dure chez son auteur (voile et
// progression), ou toutes les 45 s ailleurs (bandeau). Le calcul que CET onglet fait dans le
// navigateur ne passe pas par ici (useClientSolve.ts).
async function checkStatus() {
  if (clientSolveActive.value || solverResumeOffer.value?.state === 'ready') return;
  try {
    const res = await api.fetchTimetableStatus();
    if (clientSolveActive.value) return;
    const active = res.status === 'SOLVING' || res.status === 'QUEUED';
    // Voile : calcul serveur de l'utilisateur courant (`is_mine` absent : serveur d'avant SEP-1).
    if (active && (res.mode === 'client' || res.is_mine === false)) {
      showBanner(res);
      return;
    }
    if (solverBanner.value && !active) {
      // Le calcul vu dans le bandeau est fini : ses résultats sont en base.
      solverBanner.value = null;
      stopBannerPolling();
      host.reloadData();
    }
    if (active) {
      solverBanner.value = null;
      stopBannerPolling();
      followingJob = true;
      host.loading.value = true;
      solverIsQueued.value = res.status === 'QUEUED';
      solverProgress.value = res.progress;
      solverElapsedSeconds.value = res.elapsed_seconds;
      solverTimeLimitSeconds.value = res.time_limit_seconds;
      solverQueuePosition.value = res.queue_position;
      solverQueueLength.value = res.queue_length;
      solverKind.value = res.kind;
      solverPipelineStep.value = res.pipeline_step;
      solverPipelineTotalSteps.value = res.pipeline_total_steps;
      solverMetrics.value = res.metrics ?? null;
      solverInitialMetrics.value = res.initial_metrics ?? null;
      solverSecondsSinceImprovement.value = res.seconds_since_improvement ?? null;
      solverStopRule.value = res.stop_rule ?? null;
      solverRefreshSeconds.value = SERVER_REFRESH_SECONDS;
      solverReport.value = null;
      if (!pollingInterval) {
        pollingInterval = window.setInterval(checkStatus, SERVER_REFRESH_SECONDS * 1000);
      }
    } else {
      if (host.loading.value) {
        followingJob = false;
        host.loading.value = false;
        // Bilan seulement dans l'onglet qui suivait le calcul (c'est lui qui voit la transition).
        solverReport.value = res.report ?? null;
        host.reloadData();
        if (serverPlacementPending) {
          void reportPlacement(serverPlacementPending, host.notify);
          serverPlacementPending = null;
        }
      }
      solverIsQueued.value = false;
      solverProgress.value = null;
      solverElapsedSeconds.value = null;
      solverTimeLimitSeconds.value = null;
      solverQueuePosition.value = null;
      solverQueueLength.value = 0;
      solverKind.value = null;
      solverPipelineStep.value = 1;
      solverPipelineTotalSteps.value = 1;
      solverMetrics.value = null;
      solverInitialMetrics.value = null;
      solverSecondsSinceImprovement.value = null;
      solverStopRule.value = null;
      if (pollingInterval) {
        window.clearInterval(pollingInterval);
        pollingInterval = undefined;
      }
    }
  } catch (err) {
    console.error('Erreur lors de la vérification du statut', err);
    // Erreur passagère pendant un calcul affiché (typiquement : le site redémarre — avec l'exécuteur
    // des calculs à part, le calcul lui survit, architecture.md §9.J) : le sondage continue, et
    // l'affichage se remet à jour dès que le statut répond. Arrêter ici figeait la progression
    // jusqu'au rechargement de la page.
    if (!host.loading.value && pollingInterval) {
      window.clearInterval(pollingInterval);
      pollingInterval = undefined;
    }
  }
}

// Un assistant vient de lancer une résolution asynchrone en arrière-plan (placement, attribution
// des salles, optimisation — voir startsBackgroundJob dans GenericWizard.vue).
//
// `!clientSolveActive.value` : en mode client, ce flag est déjà vrai à cet instant précis (posé de
// façon SYNCHRONE dans rpcOverride avant son retour, donc avant même que ce branchement ne soit
// appelé) — le calcul réel se déroule dans le navigateur, jamais côté serveur. Sans cette garde,
// checkStatus() interrogerait GET /api/solver/status, qui ne verrait qu'un serveur inactif, et
// couperait `loading` — donc SolverProgressOverlay — IMMÉDIATEMENT, en pleine résolution côté
// navigateur. Le chemin client gère déjà entièrement sa propre fin (voir rpcOverride).
function backgroundJobStarted() {
  if (!clientSolveActive.value) {
    serverPlacementPending = serverPlacementCandidate;
    serverPlacementCandidate = null;
    followingJob = true;
    host.loading.value = true;
    checkStatus();
  }
}

// Placement automatique d'une sélection de cours demandé par la grille (branchement placeCourses,
// specs/archive/proposition_visualiseur_evolutions.md § 2 et § 3) :
// - par défaut, l'assistant « Placement automatique » s'ouvre sur la sélection (mêmes réglages que
//   depuis la liste des cours) ; depuis le volet des cours à placer, son texte le dit (`origin`) et
//   le gel souple est coché d'office ;
// - `silent` (cours retirés par la fenêtre de conflit) : le calcul part sans assistant, en gel strict
//   sauf demande contraire — le cours que l'utilisateur vient de poser ne doit pas bouger —, par le
//   même chemin que l'assistant : rpcOverride en mode navigateur, sinon le RPC de l'assistant puis le
//   suivi du calcul serveur (backgroundJobStarted).
const PLACEMENT_WIZARD = 'wizard_course_placements';
const PLACEMENT_ACTION = 'start_course_placement';
// L'assistant est un modèle transitoire à un seul enregistrement (wizards/course_placement.py::read).
const PLACEMENT_WIZARD_RECORD_ID = 1;

async function placeCourses(courseIds: number[], options: PlaceCoursesOptions = {}) {
  if (!courseIds.length) return;
  if (!options.silent) {
    const softFreeze = options.softFreeze ?? options.origin === 'unplaced_panel';
    await host.triggerAction({
      resourceKey: PLACEMENT_WIZARD,
      actionId: PLACEMENT_ACTION,
      context: {
        active_model: 'courses', active_ids: courseIds, origin: options.origin, soft_freeze: softFreeze,
        ...(options.origin === 'unplaced_panel' ? {
          scope_label: $ngettext('Porte sur le cours à placer.', 'Porte sur les %{count} cours à placer.', courseIds.length, { count: courseIds.length }),
        } : {}),
      },
    });
    return;
  }
  const kwargs = { course_ids: courseIds, soft_freeze: !!options.softFreeze };
  try {
    const started = await rpcOverride('rpc_start_course_placement', kwargs);
    if (!started) {
      await callInstanceMethod(PLACEMENT_WIZARD, PLACEMENT_WIZARD_RECORD_ID, 'rpc_start_course_placement', { kwargs });
      backgroundJobStarted();
    }
  } catch (err: unknown) {
    host.notify('error', errorMessage(err, $gettext('Impossible de lancer le placement automatique.')));
  }
}

/** « Arrêter le calcul de X » du bandeau, pour un administrateur de la base (recours, calcul
 *  serveur seulement) : le meilleur résultat trouvé est enregistré, comme pour tout arrêt, et
 *  l'auteur est prévenu par la notification de fin de calcul. */
export async function stopOthersSolve() {
  try {
    const result = await api.stopTimetable();
    host.notify('success', result.message || $gettext('Interruption demandée...'));
    await checkStatus();
  } catch (err: unknown) {
    host.notify('error', errorMessage(err, $gettext('Erreur lors de l\'interruption')));
  }
}

/** Bouton « Arrêter le calcul » de SolverProgressOverlay.vue. */
export async function stopSolve() {
  if (clientSolveActive.value) {
    // Annuler un Worker local n'a rien à voir avec POST /api/solver/stop (aucune résolution
    // serveur n'est en cours) : le meilleur résultat trouvé jusqu'ici sera quand même persisté
    // (voir useClientSolve.runSolve). Notification immédiate, même esprit que le chemin serveur
    // ci-dessous (ack de la DEMANDE, pas du résultat final — l'annulation réelle n'est effective
    // qu'entre deux paquets).
    clientSolve.cancel();
    host.notify('success', $gettext('Interruption demandée...'));
    return;
  }
  try {
    const result = await api.stopTimetable();
    host.notify('success', result.message || $gettext('Interruption demandée...'));
  } catch (err: unknown) {
    host.notify('error', errorMessage(err, $gettext('Erreur lors de l\'interruption')));
  }
}

// Aide au placement : calcul local (WASM) en mode client, route serveur
// GET /api/solver/courses/{id}/heatmap en mode serveur.
async function fetchHeatmap(courseId: number): Promise<CourseHeatmap | null> {
  const mode = await api.fetchSolverMode();
  const data = mode.execution_mode !== 'client' ? await api.fetchCourseHeatmap(courseId) : await localHeatmap.getHeatmap(courseId);
  return data ? withConstraintInfo(data) : data;
}

// Score de l'emploi du temps (badge, alertes après une modification à la main) : calculé par le
// Worker de la heatmap en mode client — le même code Rust que le serveur, sur le problème déjà en
// cache, sans requête au serveur à chaque dépôt (audit d'architecture BACK-1) —, route serveur
// GET /api/solver/score en mode serveur. Le résumé de l'infobulle est rédigé ici dans les deux
// modes, dans la langue de l'interface (scoreDetail.ts). Si le calcul local échoue (problème
// refusé par le serveur — services de demi-pension non conformes à la grille —, Worker en panne),
// la route serveur prend le relais : le badge reste juste.
async function fetchScore(): Promise<TimetableScore | null> {
  const mode = await api.fetchSolverMode();
  if (mode.execution_mode === 'client') {
    try {
      return await localHeatmap.getScore();
    } catch (err) {
      console.warn('Score local indisponible, score demandé au serveur', err);
    }
  }
  const score = await api.fetchTimetableScore();
  return score ? { ...score, summary: scoreSummary(score) } : score;
}

// Libellé court de chaque contrainte et, pour un conflit de ressource, le type de ressource en cause
// (champ du cours : teacher_ids, division_ids…) : l'infobulle du placement assisté nomme ainsi le
// cours qui occupe déjà la ressource (TimetableGrid.vue, architecture.md § 15.AL). Reprend les
// libellés de HARD_CONSTRAINT_LABELS (timetable_quality.py) ; la table vit ici parce qu'en mode client
// la heatmap est calculée dans le navigateur. Une contrainte absente garde son nom.
export function constraintInfo(): Record<string, { label: string; resource?: string }> {
  return {
    "Teacher conflict": { label: $gettext("Conflit d'enseignant"), resource: 'teacher_ids' },
    "Division conflict": { label: $gettext('Conflit de classe'), resource: 'division_ids' },
    "Group link conflict": { label: $gettext("Conflit entre groupes d'élèves"), resource: 'group_ids' },
    "Class part conflict": { label: $gettext('Conflit de partie de classe'), resource: 'group_ids' },
    "Non-teaching staff conflict": { label: $gettext('Conflit de personnel'), resource: 'non_teaching_staff_ids' },
    "Detached student conflict": { label: $gettext("Conflit d'élève détaché"), resource: 'detached_student_ids' },
    "Leaf classroom conflict": { label: $gettext('Salle réservée deux fois'), resource: 'classroom_ids' },
    "Leaf classroom unsuited": { label: $gettext('Salle inadaptée') },
    "Classroom group capacity": { label: $gettext('Pas assez de salles du type demandé') },
    "Resource unavailability (strict)": { label: $gettext('Indisponibilité stricte') },
    "Course break overlap": { label: $gettext('Chevauche une récréation') },
    "Course day overflow": { label: $gettext('Déborde de la journée') },
    "Division half board": { label: $gettext('Demi-pension : aucun service libre (classe)') },
    "Teacher half board": { label: $gettext('Demi-pension : aucun service libre (enseignant)') },
    "Half board capacity": { label: $gettext("Demi-pension : élèves sans place au réfectoire") },
    "Half board balance": { label: $gettext('Demi-pension : services déséquilibrés') },
    "Site travel time": { label: $gettext('Sites : temps de trajet insuffisant') },
    "Site change moment": { label: $gettext('Sites : changement de site hors pause') },
    "Site max changes": { label: $gettext('Sites : trop de changements de site') },
    "Resource preference undesirable": { label: $gettext("Créneau à éviter pour une ressource") },
    "Resource preference preferred": { label: $gettext('Créneau souhaité par une ressource') },
    "Teacher gap minimization": { label: $gettext("Trou dans la journée de l'enseignant") },
    "Teacher gap tolerance": { label: $gettext("Trous de l'enseignant au-delà de sa tolérance") },
    "Teacher time efficiency": { label: $gettext("Trou dans la journée de l'enseignant") },
    "Division gap minimization": { label: $gettext('Trou dans la journée de la classe') },
    "Division gap tolerance": { label: $gettext('Trous de la classe au-delà de la tolérance') },
    "Division time efficiency": { label: $gettext('Trou dans la journée de la classe') },
    "Teacher max presence hours per day": { label: $gettext("Journée de l'enseignant trop longue") },
    "Teacher min free half days per week": { label: $gettext("Demi-journée libre de l'enseignant perdue") },
    "Teacher max hours per day": { label: $gettext("Trop d'heures dans la journée de l'enseignant") },
    "Division max hours per day": { label: $gettext("Trop d'heures dans la journée de la classe") },
    "Student group subject variety": { label: $gettext('Même matière deux fois de suite') },
    "Subject Max Hours Per Day Mandatory": { label: $gettext('Trop d\'heures de la matière dans la journée') },
    "Subject Max Hours Per Day Optional": { label: $gettext('Trop d\'heures de la matière dans la journée') },
    "Subject Max Hours Per Half Day Mandatory": { label: $gettext('Trop d\'heures de la matière dans la demi-journée') },
    "Subject Max Hours Per Half Day Optional": { label: $gettext('Trop d\'heures de la matière dans la demi-journée') },
    "Subject Min Free Half Days Between Mandatory": { label: $gettext('Matières trop rapprochées') },
    "Subject Min Free Half Days Between Optional": { label: $gettext('Matières trop rapprochées') },
    "Minimize timetable disruption": { label: $gettext("Éloigne le cours de son créneau d'origine") },
  };
}

function withConstraintInfo(data: api.ServerHeatmap): CourseHeatmap {
  const info = constraintInfo();
  const out: CourseHeatmap = {};
  for (const [slot, entry] of Object.entries(data)) {
    out[slot] = {
      ...entry,
      reasons: (entry?.reasons || []).map((r) => ({ ...r, label: info[r.name]?.label || r.name, resource: info[r.name]?.resource })),
    };
  }
  return out;
}

// Clés = noms EXACTS des contraintes, identiques côté Timefold (`.as_constraint()`, timefold_engine/
// constraints.py) et SolverForge (`.named()`, klepsydrix_solver_core/.../constraints.rs). Une clé
// qui ne correspond à aucune contrainte n'est jamais lue : l'alerte retombe sur le nom brut
// ("Règle enfreinte : …"). Une fonction, pas une constante de module : les phrases passent par
// `$gettext()` à l'usage, une fois les traductions chargées (voir i18n.ts).
function constraintTranslations(): Record<string, string> {
  return {
    "Teacher conflict": $gettext("Ce déplacement crée un conflit d'emploi du temps pour le professeur."),
    "Leaf classroom conflict": $gettext("Ce déplacement crée une double réservation pour cette salle."),
    "Division conflict": $gettext("Ce déplacement crée un conflit pour cette classe (ils ont déjà cours)."),
    "Minimize timetable disruption": $gettext("Vous avez éloigné le cours de son créneau d'origine."),
    "Student group subject variety": $gettext("Ce déplacement force les élèves à suivre deux cours de suite de la même matière."),
    "Teacher time efficiency": $gettext("Ce déplacement crée un 'trou' dans l'emploi du temps du professeur."),
    "Division time efficiency": $gettext("Ce déplacement crée un 'trou' dans l'emploi du temps des élèves."),
    "Teacher max presence hours per day": $gettext("Ce déplacement allonge la journée du professeur au-delà de l'amplitude permise."),
    "Teacher min free half days per week": $gettext("Ce déplacement prive le professeur d'une demi-journée libre garantie."),
    "Subject Min Free Half Days Between Mandatory": $gettext("Ce déplacement rapproche trop deux matières qui doivent être espacées."),
    "Subject Max Hours Per Day Mandatory": $gettext("Ce déplacement dépasse le volume horaire journalier permis pour cette matière."),
    "Subject Max Hours Per Half Day Mandatory": $gettext("Ce déplacement dépasse le volume horaire par demi-journée permis pour cette matière."),
    "Division half board": $gettext("Ce déplacement prive une classe ou un groupe d'élèves de tout service de demi-pension libre ce jour-là."),
    "Teacher half board": $gettext("Ce déplacement prive le professeur de tout service de demi-pension libre ce jour-là."),
    "Half board capacity": $gettext("Ce déplacement laisse des élèves sans place dans les services de demi-pension ce jour-là."),
    "Half board balance": $gettext("Ce déplacement déséquilibre la fréquentation des services de demi-pension ce jour-là."),
  };
}

// Alerte après une modification à la main (déplacement, verrouillage, retrait de la grille) :
// règle enfreinte si le score se dégrade, félicitations s'il s'améliore, sinon `null` (l'application
// affiche la confirmation de l'action).
function scoreChangeNotification(oldScore: TimetableScore, newScore: TimetableScore) {
  const newLevels = scoreLevels(newScore);
  const oldLevels = scoreLevels(oldScore);
  const comparison = compareScore(newLevels, oldLevels);

  if (comparison < 0) {
    const ruleName = mostDegradedConstraint(newScore.matches, oldScore.matches);
    const brokenRule = ruleName
      ? (constraintTranslations()[ruleName] || $gettext('Règle enfreinte : %{name}', { name: ruleName }))
      : $gettext('Le planning a été dégradé.');
    if (newLevels.hard < oldLevels.hard) {
      return { type: 'error' as const, message: $gettext('Attention : %{message}', { message: brokenRule }) };
    }
    return { type: 'error' as const, message: $gettext('Info : %{message}', { message: brokenRule }) };
  }
  if (comparison > 0) {
    return { type: 'success' as const, message: `${$gettext('Amélioration du planning ! Nouveau score : %{hard}H / %{medium}M / %{soft}S.', { hard: newLevels.hard, medium: newLevels.medium, soft: newLevels.soft })}` };
  }
  return null;
}

export function setupSolver(appHost: AppHost): AppHooks {
  host = appHost;
  clientSolve = useClientSolve({
    loading: host.loading, solverProgress, solverElapsedSeconds, solverTimeLimitSeconds, solverKind,
    solverPipelineStep, solverPipelineTotalSteps, solverMetrics, solverInitialMetrics,
    solverSecondsSinceImprovement, solverStopRule, solverRefreshSeconds, solverReport, solverNotice,
  });
  return {
    start: startUp,
    rpcOverride,
    backgroundJobStarted,
    placeCourses,
    fetchHeatmap,
    fetchScore,
    scoreChangeNotification,
    // Garde le cache local (heatmap et score) à jour via le delta DÉJÀ renvoyé par le serveur,
    // jamais en le reconstruisant — voir useLocalHeatmap.ts.
    courseMoved: (courseId, timeslotId, weekType) => localHeatmap.recordOverride(courseId, timeslotId, weekType),
    // Inconditionnel (voir useLocalHeatmap.ts) — n'importe quelle ressource mutée, ou une écriture
    // concurrente (jeton périmé), invalide le cache local.
    dataChanged: () => localHeatmap.invalidate(),
    // Calcul interrompu (verrou repris pendant une coupure, moteur périmé) : le bilan « Calcul
    // interrompu » de la fenêtre de calcul le dit, avec la raison du serveur (useClientSolve.ts,
    // `settleFailure`) ; aucune notification d'erreur en plus (audit SEP-6 point 4).
    errorBehaviors: {
      SOLVE_LEASE_LOST: () => true,
      SOLVER_ENGINE_OUTDATED: () => true,
    },
  };
}
