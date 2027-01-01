<template>
  <div v-if="visible" class="solver-overlay-fullscreen">
    <div
      ref="card"
      class="solver-card"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      :aria-busy="!report"
      tabindex="-1"
    >
      <!-- Bilan du calcul fini (spec.md, « Suivre un calcul, puis son bilan ») : le résultat est
           déjà enregistré, il n'y a rien à valider. -->
      <template v-if="report">
        <div class="solver-card-head">
          <h2 :id="titleId" class="solver-card-title">
            <BaseIcon :name="reportFailed ? 'x' : 'check'" :class="reportFailed ? 'icon-failed' : 'icon-done'" />
            {{ reportTitle }}
          </h2>
        </div>
        <p class="solver-card-sub">{{ reportSubtitle }}</p>
        <section v-for="(phase, index) in reportPhases" :key="index" class="solver-phase">
          <h3 v-if="reportPhases.length > 1" class="solver-phase-title">{{ phaseLabel(phase.kind) }}</h3>
          <template v-if="phase.metrics">
            <ProgressBar :metrics="phase.metrics" :room-kind="isRoomKind(phase.kind)" :final="true" />
            <QualityTable
              v-if="!isRoomKind(phase.kind)"
              :rows="qualityRows(phase.metrics, phase.initial_metrics, isOptimizeKind(phase.kind), isOptimizeKind(phase.kind))"
              :with-initial="isOptimizeKind(phase.kind)"
              :caption="$gettext('Qualité')"
            />
          </template>
        </section>
        <div class="solver-card-actions">
          <a v-if="hasUnplacedCourses" href="#" class="solver-link" @click.prevent="openUnplaced">
            {{ $gettext('Voir les cours non placés') }}
          </a>
          <span v-else />
          <BaseButton ref="closeButton" variant="primary" size="sm" @click="closeReport">{{ $gettext('Fermer') }}</BaseButton>
        </div>
      </template>

      <!-- Calcul en cours -->
      <template v-else>
        <div class="solver-card-head">
          <h2 :id="titleId" class="solver-card-title">
            <span class="spinner" aria-hidden="true"></span>
            {{ solverIsQueued ? $gettext('En file d\'attente...') : solverStatusLabel }}
          </h2>
          <span v-if="!solverIsQueued && solverPipelineTotalSteps > 1" class="solver-step">
            {{ $gettext('Étape %{step} sur %{total}', { step: solverPipelineStep, total: solverPipelineTotalSteps }) }}
          </span>
        </div>

        <!-- Position inconnue quand l'exécuteur des calculs à part ne répond pas (le site ne lit alors
             que la base, architecture.md §9.J) : rien plutôt que « Position sur 0 ». -->
        <p v-if="solverIsQueued" class="solver-card-sub">
          <template v-if="solverQueuePosition != null">
            {{ $gettext('Position %{position} sur %{count}', { position: solverQueuePosition, count: solverQueueLength }) }}
          </template>
        </p>
        <template v-else>
          <div v-if="optimizePipeline" class="solver-steps">
            <span :class="['solver-step-pill', { active: solverPipelineStep === 1 }]">{{ $gettext('1. Emplois du temps') }}</span>
            <span :class="['solver-step-pill', { active: solverPipelineStep === 2 }]">{{ $gettext('2. Salles') }}</span>
          </div>
          <template v-if="solverMetrics">
            <p class="solver-card-sub">{{ scopeText }}</p>
            <ProgressBar :metrics="solverMetrics" :room-kind="roomKind" :final="false" />
            <QualityTable
              v-if="!roomKind && liveRows.length"
              :rows="liveRows"
              :with-initial="optimizeKind"
              :caption="optimizeKind ? '' : $gettext('Qualité des emplois du temps placés')"
            />
          </template>

          <div v-if="solverElapsedSeconds != null" class="solver-time">
            <div class="solver-time-line">
              <span>{{ $gettext('%{elapsed} écoulées · actualisé toutes les %{seconds} s', { elapsed: formatDuration(solverElapsedSeconds), seconds: solverRefreshSeconds }) }}</span>
              <span v-if="solverTimeLimitSeconds">{{ $gettext('au plus tard à %{limit}', { limit: formatDuration(solverTimeLimitSeconds) }) }}</span>
            </div>
            <div v-if="solverTimeLimitSeconds" class="solver-time-bar"><div :style="{ width: timeShare + '%' }"></div></div>
            <p v-if="improvementText || stopText" class="solver-time-note">
              <template v-if="improvementText">{{ improvementText }}<br v-if="stopText"></template>{{ stopText }}
            </p>
          </div>
        </template>

        <!-- Calcul dans le navigateur (mode client) : une fermeture de l'onglet ou une mise en veille
             l'arrête (architecture.md § 26.H). L'écran est gardé allumé (useScreenWakeLock.ts) ; ce
             bandeau dit le reste, y compris quand le navigateur ne sait pas garder l'écran allumé. -->
        <!-- Réseau coupé pendant l'envoi du résultat : il part dès le retour du réseau. -->
        <p v-if="solverNotice" class="solver-client-warning" role="status">{{ solverNotice }}</p>
        <p v-else-if="clientSolveActive" class="solver-client-warning" role="status">
          {{ coarsePointer
            ? $gettext('Calcul en cours sur cet appareil : ne quittez pas l\'application et gardez l\'écran allumé.')
            : $gettext('Calcul en cours dans ce navigateur : gardez cet onglet ouvert et l\'ordinateur allumé.') }}
        </p>
        <div class="solver-card-actions end">
          <BaseButton variant="secondary" size="sm" @click="stopSolve">{{ $gettext('Arrêter et garder le résultat') }}</BaseButton>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
// Fenêtre affichée pendant toute résolution asynchrone du solveur (placement automatique,
// attribution des salles, optimisation — les trois lancés depuis un wizard générique, voir
// GenericWizard.vue::startsBackgroundJob), puis son bilan (spec.md, « Suivre un calcul, puis son
// bilan » ; architecture.md § 26.N ; maquettes dans specs/archive/overlay_calcul/). Montée au niveau
// d'App.vue plutôt que dans TimetableGrid.vue : un wizard peut être déclenché depuis n'importe quel
// écran, et la progression doit rester visible si l'utilisateur change d'écran. Couche du module
// timetable_solver (voir modules/registry.ts, `overlays`) : elle lit l'état du calcul (solver.ts)
// et l'indicateur `loading` de l'application, aussi posé par la réinitialisation de la grille.
// Chiffres métier seulement : le score dur/moyen/souple n'a pas de sens pour l'utilisateur.
import { computed, nextTick, ref, watch } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import BaseIcon from '../../components/BaseIcon.vue';
import { getAppHost } from '../registry';
import { $gettext, $ngettext } from '../../i18n';
import { loadScreens, screenById, screenUrl } from '../../services/screens';
import {
  solverElapsedSeconds, solverTimeLimitSeconds, solverIsQueued, solverQueuePosition,
  solverQueueLength, solverKind, solverPipelineStep, solverPipelineTotalSteps, stopSolve,
  clientSolveActive, solverMetrics, solverInitialMetrics, solverSecondsSinceImprovement,
  solverStopRule, solverRefreshSeconds, solverReport, solverNotice,
} from './solver';
import {
  formatDuration, isOptimizeKind, isRoomKind, qualityRows, stopRuleText,
} from './progress';
import ProgressBar from './SolverProgressBar.vue';
import QualityTable from './SolverQualityTable.vue';

// Appareil tactile (tablette) : « l'application » plutôt que « l'onglet ». Lu à l'affichage, pas
// suivi : un appareil ne change pas de nature pendant un calcul.
const coarsePointer = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
  && window.matchMedia('(pointer: coarse)').matches;

const loading = getAppHost().loading;
const report = solverReport;
const visible = computed(() => loading.value || !!report.value);
const titleId = 'solver-overlay-title';
const card = ref<HTMLElement | null>(null);
const closeButton = ref<InstanceType<typeof BaseButton> | null>(null);

// Même table que l'ancien TimetableGrid.vue (voir SolverState.kind côté backend) — null/undefined
// (pas encore reçu un premier /status) retombe sur le libellé générique historique.
const SOLVER_KIND_LABELS: Record<string, string> = {
  COURSE_PLACEMENT: $gettext('Placement automatique en cours...'),
  CLASSROOM_ASSIGNMENT: $gettext('Attribution des salles en cours...'),
  OPTIMIZE_COURSE_PLACEMENT: $gettext('Optimisation en cours...'),
  OPTIMIZE_CLASSROOM_ASSIGNMENT: $gettext('Optimisation en cours...'),
};
const solverStatusLabel = computed(() => {
  return (solverKind.value && SOLVER_KIND_LABELS[solverKind.value]) || $gettext('Calcul de l\'emploi du temps optimal...');
});

const roomKind = computed(() => isRoomKind(solverKind.value));
const optimizeKind = computed(() => isOptimizeKind(solverKind.value));
// Optimisation en deux étapes (emplois du temps, puis salles) : étapes nommées.
const optimizePipeline = computed(() => optimizeKind.value && solverPipelineTotalSteps.value > 1);

const scopeText = computed(() => {
  const m = solverMetrics.value;
  if (!m) return '';
  if (roomKind.value) return $ngettext('%{count} salle à attribuer', '%{count} salles à attribuer', m.to_place, { count: m.to_place });
  const toPlace = $ngettext('%{count} cours à placer', '%{count} cours à placer', m.to_place, { count: m.to_place });
  if (!m.pinned) return toPlace;
  return `${toPlace} · ${$ngettext('%{count} cours figé reste à sa place', '%{count} cours figés restent à leur place', m.pinned, { count: m.pinned })}`;
});

const liveRows = computed(() => (solverMetrics.value
  ? qualityRows(solverMetrics.value, solverInitialMetrics.value, optimizeKind.value, optimizeKind.value)
  : []));

const timeShare = computed(() => {
  if (!solverTimeLimitSeconds.value || solverElapsedSeconds.value == null) return 0;
  return Math.min(100, (solverElapsedSeconds.value / solverTimeLimitSeconds.value) * 100);
});
const improvementText = computed(() => (solverSecondsSinceImprovement.value == null
  ? ''
  : $gettext('Dernière amélioration il y a %{duration}.', { duration: formatDuration(solverSecondsSinceImprovement.value) })));
const stopText = computed(() => stopRuleText(solverStopRule.value, roomKind.value) || '');

// --- Bilan ---------------------------------------------------------------------------------------

// Une ligne par nature de phase : les deux passes d'un placement de sélection en gel souple sont
// toutes deux un placement des cours, la seconde reprenant le résultat de la première.
const reportPhases = computed(() => {
  // Calcul interrompu : ses chiffres ne sont pas ceux de la base (rien n'a été enregistré).
  if (report.value?.outcome === 'interrupted') return [];
  const phases = report.value?.phases || [];
  return phases.filter((phase, index) => !phases.slice(index + 1).some((later) => isRoomKind(later.kind) === isRoomKind(phase.kind)));
});
// Échec, ou calcul interrompu (verrou repris pendant une coupure, moteur périmé) : rien d'enregistré.
const reportFailed = computed(() => report.value?.outcome === 'failed' || report.value?.outcome === 'interrupted');
const reportTitle = computed(() => {
  const r = report.value;
  if (!r) return '';
  if (r.outcome === 'failed') return $gettext('Le calcul a échoué');
  if (r.outcome === 'interrupted') return $gettext('Calcul interrompu');
  if (r.outcome === 'stopped') return $gettext('Calcul arrêté');
  if (isOptimizeKind(r.kind)) return $gettext('Optimisation terminée');
  if (isRoomKind(r.kind)) return $gettext('Attribution des salles terminée');
  return $gettext('Placement terminé');
});
const reportSubtitle = computed(() => {
  const r = report.value;
  if (!r) return '';
  if (r.outcome === 'failed') return $gettext('Le calcul n\'a pas pu aller au bout.');
  if (r.outcome === 'interrupted') return r.message || $gettext('Le résultat n\'est pas enregistré.');
  return r.elapsed_seconds != null
    ? $gettext('En %{duration} · le résultat est enregistré', { duration: formatDuration(r.elapsed_seconds) })
    : $gettext('Le résultat est enregistré');
});
const hasUnplacedCourses = computed(() => reportPhases.value.some((p) => !isRoomKind(p.kind) && p.metrics && p.metrics.placed < p.metrics.to_place));

function phaseLabel(kind: string | null): string {
  return isRoomKind(kind) ? $gettext('Salles') : $gettext('Emplois du temps');
}

function closeReport() {
  solverReport.value = null;
}

// Liste des cours filtrée sur les cours de premier niveau sans créneau (architecture.md § 26.N).
async function openUnplaced() {
  const screens = await loadScreens().catch(() => []);
  const screen = screenById(screens, 'courses_list_tab');
  closeReport();
  if (screen) getAppHost().navigate(screenUrl(screen, { domain: [['timeslot_id', '=', null], ['parent_id', '=', null]] }));
}

// Focus : sur la fenêtre pendant le calcul, sur « Fermer » au bilan (dialogue modal, RGAA 7.1).
watch([visible, () => !!report.value], async ([shown, hasReport]) => {
  if (!shown) return;
  await nextTick();
  const button = (closeButton.value as unknown as { $el?: HTMLElement } | null)?.$el;
  (hasReport && button ? button : card.value)?.focus();
}, { immediate: true });
</script>

<style scoped>
/* Même gabarit que .modal-overlay de BaseModal.vue (position fixed, z-index 1000) : la fenêtre de
   calcul est une modale comme les autres, sur un voile plus sombre (--color-overlay-strong, gris
   foncé) — l'application est inutilisable pendant le calcul. Pas de flou (charte, architecture.md
   § 30, R3). */
.solver-overlay-fullscreen {
  position: fixed;
  inset: 0;
  background-color: var(--color-overlay-strong);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: var(--spacing-md);
  animation: fadeIn var(--transition-normal);
}

.solver-card {
  width: min(540px, 100%);
  max-height: 100%;
  overflow-y: auto;
  background: var(--color-surface);
  border: 1px solid var(--color-card-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  padding: 20px 24px;
  font-size: var(--text-md);
  color: var(--color-text);
  outline: none;
}

.solver-card-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--spacing-md);
}

.solver-card-title {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.solver-step {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.solver-card-sub {
  margin: 4px 0 16px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.solver-steps {
  display: flex;
  gap: 8px;
  margin: 12px 0 4px;
  font-size: var(--text-sm);
}

.solver-step-pill {
  padding: 3px 10px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
}

.solver-step-pill.active {
  background: var(--color-accent-subtle);
  border-color: var(--color-accent-border);
  color: var(--color-on-accent-subtle);
}

.solver-phase + .solver-phase {
  margin-top: 16px;
}

.solver-phase-title {
  margin: 0 0 8px;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-secondary);
}

.solver-time {
  margin-top: 16px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.solver-time-line {
  display: flex;
  justify-content: space-between;
  gap: var(--spacing-md);
  margin-bottom: 6px;
}

.solver-time-bar {
  height: 4px;
  border-radius: 2px;
  background: var(--color-bg-muted);
}

.solver-time-bar > div {
  height: 4px;
  border-radius: 2px;
  background: var(--color-text-muted);
  transition: width var(--transition-normal);
}

.solver-time-note {
  margin: 8px 0 0;
}

.solver-client-warning {
  margin: 16px 0 0;
  padding: 8px 12px;
  font-size: var(--text-sm);
  color: var(--color-on-accent-subtle);
  background: var(--color-accent-subtle);
  border: 1px solid var(--color-accent-border);
  border-radius: 6px;
}

.solver-card-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 20px;
}

.solver-card-actions.end {
  justify-content: flex-end;
  margin-top: 16px;
}

.solver-link {
  color: var(--color-accent);
}

.icon-done {
  color: var(--color-success);
}

.icon-failed {
  color: var(--color-danger);
}

.spinner {
  flex: none;
  width: 18px;
  height: 18px;
  border: 3px solid var(--color-accent-border);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }

  to {
    opacity: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .spinner {
    animation-duration: 3s;
  }
}
</style>
