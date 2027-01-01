<!--
  Bandeau « calcul en cours » (audit d'architecture SEP-1 point 8 ; maquette
  specs/archive/audit_architecture/fig-resultat.png) : affiché partout où le voile ne l'est pas — chez les
  autres utilisateurs, et dans les autres onglets de l'auteur d'un calcul fait dans le navigateur.
  Rien ne bloque la lecture ; une écriture reçoit le refus 423 du serveur. Quand le calcul ne donne
  plus de nouvelles (bail échu), le bandeau le dit : la première écriture demandera confirmation
  (services/api.ts, `SOLVE_LEASE_STALE`). Un administrateur de la base peut arrêter un calcul serveur
  lancé par un autre (recours). État lu dans solver.ts (`solverBanner`, sondage de `/status`).
-->
<template>
  <div v-if="banner" :class="['solver-running-banner', { stale: banner.stale }]" role="status">
    <BaseIcon :name="banner.stale ? 'alert-triangle' : 'lock'" />
    <span class="solver-running-text">{{ text }}</span>
    <BaseButton v-if="banner.canStop && !banner.mine" variant="secondary" size="sm" @click="confirmStop">
      {{ $gettext('Arrêter le calcul de %{name}', { name: author }) }}
    </BaseButton>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import BaseIcon from '../../components/BaseIcon.vue';
import BaseButton from '../../components/BaseButton.vue';
import { askSaveConfirmation } from '../../composables/useSaveConfirmation';
import { $gettext } from '../../i18n';
import { solverBanner, stopOthersSolve } from './solver';

const banner = solverBanner;

const author = computed(() => banner.value?.byName || $gettext('un autre utilisateur'));

function clock(iso: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

const text = computed(() => {
  const b = banner.value;
  if (!b) return '';
  if (b.stale) {
    const minutes = Math.max(1, Math.round((b.silentSeconds ?? 0) / 60));
    return $gettext('Le calcul de %{name} ne donne plus de nouvelles depuis %{minutes} min. Une modification l\'annulera, après confirmation.', { name: author.value, minutes });
  }
  if (b.mode === 'client' && b.mine) {
    return $gettext('Votre calcul tourne dans un autre onglet : la grille est en lecture seule jusqu\'à la fin.');
  }
  const time = clock(b.at);
  if (b.queued) {
    return time
      ? $gettext('Calcul demandé par %{name} à %{time}, en file d\'attente.', { name: author.value, time })
      : $gettext('Calcul demandé par %{name}, en file d\'attente.', { name: author.value });
  }
  return time
    ? $gettext('Calcul en cours, lancé par %{name} à %{time} : la grille est en lecture seule jusqu\'à la fin.', { name: author.value, time })
    : $gettext('Calcul en cours, lancé par %{name} : la grille est en lecture seule jusqu\'à la fin.', { name: author.value });
});

async function confirmStop() {
  const answer = await askSaveConfirmation({
    title: $gettext('Arrêter le calcul de %{name}', { name: author.value }),
    message: $gettext('Le meilleur résultat trouvé jusqu\'ici sera enregistré, comme pour tout arrêt. %{name} sera prévenu par la notification de fin de calcul.', { name: author.value }),
    items: [],
    confirmLabel: $gettext('Arrêter le calcul'),
  });
  if (answer !== null) await stopOthersSolve();
}
</script>

<style scoped>
.solver-running-banner {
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
.solver-running-banner > .base-icon { color: var(--color-info); flex-shrink: 0; }
.solver-running-banner.stale {
  background: var(--color-warning-bg);
  border-bottom-color: var(--color-warning-border);
}
.solver-running-banner.stale > .base-icon { color: var(--color-warning); }
.solver-running-text { flex: 1; min-width: 0; }
@media (max-width: 639px) {
  .solver-running-banner { flex-wrap: wrap; }
}
</style>
