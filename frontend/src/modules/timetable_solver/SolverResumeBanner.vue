<!--
  Reprise d'un calcul fait dans le navigateur après la fermeture de son onglet (audit d'architecture
  SEP-1 point 7) : à l'ouverture de l'application, une sauvegarde trouvée dans ce navigateur donne
  ce bandeau (état lu dans solver.ts, `solverResumeOffer`).
  - Reprise possible (le bail a été échangé : personne n'a modifié la grille) : « Votre calcul a été
    interrompu à 6 min 40 (onglet fermé). Personne n'a modifié la grille depuis. » [Reprendre le
    calcul] [Abandonner]. Reprendre réaffiche le voile et repart de la sauvegarde.
  - Reprise impossible : qui a modifié la grille, et quand, avec [Relancer] ; ou nouvelle version du
    moteur. La sauvegarde est déjà effacée ; [Fermer].
-->
<template>
  <div v-if="offer" :class="['solver-resume-banner', { impossible: offer.state === 'impossible' }]" role="status">
    <BaseIcon :name="offer.state === 'ready' ? 'refresh-cw' : 'alert-triangle'" />
    <span class="solver-resume-text">{{ text }}</span>
    <template v-if="offer.state === 'ready'">
      <BaseButton size="sm" @click="resumeSolve">{{ $gettext('Reprendre le calcul') }}</BaseButton>
      <BaseButton variant="secondary" size="sm" @click="abandonResume">{{ $gettext('Abandonner') }}</BaseButton>
    </template>
    <template v-else>
      <BaseButton v-if="offer.reason === 'taken'" size="sm" @click="relaunchSolve">{{ $gettext('Relancer') }}</BaseButton>
      <BaseButton variant="secondary" size="sm" @click="dismissResume">{{ $gettext('Fermer') }}</BaseButton>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import BaseIcon from '../../components/BaseIcon.vue';
import BaseButton from '../../components/BaseButton.vue';
import { $gettext } from '../../i18n';
import { formatDuration } from './progress';
import { abandonResume, dismissResume, relaunchSolve, resumeSolve, solverResumeOffer } from './solver';

const offer = solverResumeOffer;

function clock(value: string | number | null): string {
  if (value === null) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

const text = computed(() => {
  const o = offer.value;
  if (!o) return '';
  if (o.state === 'ready') {
    return $gettext('Votre calcul a été interrompu à %{elapsed} (onglet fermé). Personne n\'a modifié la grille depuis.', {
      elapsed: formatDuration(o.elapsedSeconds),
    });
  }
  if (o.reason === 'outdated') {
    return $gettext('Votre calcul a été interrompu (onglet fermé), et une nouvelle version est disponible : rechargez la page, puis relancez le calcul.');
  }
  const time = clock(o.takenAt);
  if (o.takenByName && time) {
    return $gettext('Votre calcul a été interrompu (onglet fermé). %{name} a modifié la grille à %{time} : le calcul ne peut pas reprendre.', { name: o.takenByName, time });
  }
  return $gettext('Votre calcul a été interrompu (onglet fermé). La grille a été modifiée depuis : le calcul ne peut pas reprendre.');
});
</script>

<style scoped>
.solver-resume-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  background: var(--color-info-bg);
  border-bottom: 1px solid var(--color-info-border);
  color: var(--color-text);
  font-size: var(--text-sm);
  --icon-size: 16px;
}
.solver-resume-banner > .base-icon { color: var(--color-info); flex-shrink: 0; }
.solver-resume-banner.impossible {
  background: var(--color-warning-bg);
  border-bottom-color: var(--color-warning-border);
}
.solver-resume-banner.impossible > .base-icon { color: var(--color-warning); }
.solver-resume-text { flex: 1; min-width: 0; }
@media (max-width: 639px) {
  .solver-resume-banner { flex-wrap: wrap; }
}
</style>
