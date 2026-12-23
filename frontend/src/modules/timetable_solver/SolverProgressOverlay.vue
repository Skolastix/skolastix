<template>
  <div class="solver-overlay-fullscreen" v-if="loading">
    <div class="spinner"></div>
    <div class="solver-overlay-label">
      {{ solverIsQueued ? $gettext('En file d\'attente...') : solverStatusLabel }}
    </div>
    <div v-if="!solverIsQueued && solverPipelineTotalSteps > 1" class="solver-pipeline-step">
      {{ $gettext('Étape %{step} sur %{total}', { step: solverPipelineStep, total: solverPipelineTotalSteps }) }}
    </div>
    <!-- Progression best-effort (voir solver.py) : le score dur/doux le plus récent connu peut
         manquer par intermittence (limitation du paquet timefold bêta), le temps écoulé/limite
         reste lui toujours fiable. Tant que la résolution est seulement en file d'attente (voir
         solver.py::SolverState, "Concurrence des résolutions"), ni le score ni le temps écoulé
         n'ont de sens (la résolution n'a pas encore démarré) — seule la position dans la file est
         affichée. -->
    <div class="solver-progress-info">
      <!-- Position inconnue quand l'exécuteur des calculs à part ne répond pas (le site ne lit alors
           que la base, architecture.md §9.J) : rien plutôt que « Position sur 0 ». -->
      <span v-if="solverIsQueued && solverQueuePosition != null">
        {{ $gettext('Position %{position} sur %{count}', { position: solverQueuePosition, count: solverQueueLength }) }}
      </span>
      <template v-else>
        <span v-if="solverProgress">{{ $gettext('Score :') }} {{ solverProgress.hard_score }}H / {{ solverProgress.medium_score !== undefined ? solverProgress.medium_score + 'M / ' : '' }}{{ solverProgress.soft_score }}S</span>
        <span v-if="solverElapsedSeconds != null">
          {{ $gettext('Temps écoulé : %{seconds}s', { seconds: Math.round(solverElapsedSeconds) }) }}{{ solverTimeLimitSeconds ? ` / ${solverTimeLimitSeconds}s max` : '' }}
        </span>
      </template>
      <BaseButton variant="danger" size="sm" @click="stopSolve">
        {{ $gettext('Arrêter le calcul') }}
      </BaseButton>
    </div>
    <!-- Calcul dans le navigateur (mode client) : une fermeture de l'onglet ou une mise en veille
         l'arrête (architecture.md § 26.H). L'écran est gardé allumé (useScreenWakeLock.ts) ; ce
         bandeau dit le reste, y compris quand le navigateur ne sait pas garder l'écran allumé. -->
    <p v-if="clientSolveActive" class="solver-client-warning" role="status">
      {{ coarsePointer
        ? $gettext('Calcul en cours sur cet appareil : ne quittez pas l\'application et gardez l\'écran allumé.')
        : $gettext('Calcul en cours dans ce navigateur : gardez cet onglet ouvert et l\'ordinateur allumé.') }}
    </p>
  </div>
</template>

<script setup lang="ts">
// Couche plein écran affichée pendant toute résolution asynchrone du solveur (placement
// automatique, attribution des salles, optimisation — les trois lancés depuis un wizard générique,
// voir GenericWizard.vue::startsBackgroundJob), montée au niveau d'App.vue plutôt que dans
// TimetableGrid.vue : un wizard peut être déclenché depuis n'importe quel onglet (menu "Emploi du
// temps"), pas seulement depuis la grille elle-même, et la progression doit rester visible même si
// l'utilisateur navigue vers un autre onglet pendant le calcul. Couche du module timetable_solver
// (voir modules/registry.ts, `overlays`) : elle lit l'état du calcul (solver.ts) et l'indicateur
// `loading` de l'application, aussi posé par la réinitialisation de la grille.
import { computed } from 'vue';
import BaseButton from '../../components/BaseButton.vue';
import { getAppHost } from '../registry';
import { $gettext } from '../../i18n';
import {
  solverProgress, solverElapsedSeconds, solverTimeLimitSeconds, solverIsQueued, solverQueuePosition,
  solverQueueLength, solverKind, solverPipelineStep, solverPipelineTotalSteps, stopSolve,
  clientSolveActive,
} from './solver';

// Appareil tactile (tablette) : « l'application » plutôt que « l'onglet ». Lu à l'affichage, pas
// suivi : un appareil ne change pas de nature pendant un calcul.
const coarsePointer = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
  && window.matchMedia('(pointer: coarse)').matches;

const loading = getAppHost().loading;

// Même table que l'ancien TimetableGrid.vue (voir SolverState.kind côté backend) — null/undefined
// (pas encore reçu un premier /status) retombe sur le libellé générique historique.
const SOLVER_KIND_LABELS: Record<string, string> = {
  COURSE_PLACEMENT: $gettext('Placement automatique en cours...'),
  CLASSROOM_ASSIGNMENT: $gettext('Attribution des salles en cours...'),
  OPTIMIZE_COURSE_PLACEMENT: $gettext('Optimisation — placement des cours...'),
  OPTIMIZE_CLASSROOM_ASSIGNMENT: $gettext('Optimisation — attribution des salles...'),
};
const solverStatusLabel = computed(() => {
  return (solverKind.value && SOLVER_KIND_LABELS[solverKind.value]) || $gettext('Calcul de l\'emploi du temps optimal...');
});
</script>

<style scoped>
/* Même gabarit que .modal-overlay de BaseModal.vue (position fixed, z-index 1000) — seul pattern
   plein écran déjà établi dans le code — plutôt que .loader-overlay (position absolute, partagé
   avec d'autres loaders scopés à leur panneau, voir GenericList.vue) qui ne peut pas couvrir tout
   le viewport sans effet de bord sur ces autres usages. */
.solver-overlay-fullscreen {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: rgba(255, 255, 255, 0.75);
  backdrop-filter: blur(4px);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  gap: 16px;
  animation: fadeIn var(--transition-normal);
}

.spinner {
  width: 48px;
  height: 48px;
  border: 4px solid var(--color-accent-border);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

.solver-overlay-label {
  color: var(--color-text);
  font-weight: 500;
  font-size: 16px;
}

.solver-pipeline-step {
  font-size: 13px;
  color: #64748b;
}

.solver-client-warning {
  max-width: 32rem;
  margin: 0;
  padding: 8px 12px;
  text-align: center;
  font-size: 13px;
  color: var(--color-on-accent-subtle);
  background: var(--color-accent-subtle);
  border: 1px solid var(--color-accent-border);
  border-radius: 6px;
}

.solver-progress-info {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  color: #475569;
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
</style>
