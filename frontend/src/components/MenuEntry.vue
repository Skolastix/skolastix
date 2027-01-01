<template>
  <!-- display: contents — les éléments ci-dessous restent des enfants directs (flex) de l'entrée qui
       l'emploie : le compteur se cale à droite, l'icône prend la place de la puce. -->
  <span class="menu-entry">
    <span v-if="state" class="menu-step" :class="`menu-step-${state}`" :title="stateLabel" aria-hidden="true"><BaseIcon v-if="state === 'done'" name="check" /></span>
    <BaseIcon v-if="node.action" name="play" class="menu-wizard-icon" />
    <span class="menu-label">{{ node.title }}</span>
    <span v-if="state" class="sr-only">({{ stateLabel }})</span>
    <span v-if="badge" class="menu-badge" :class="`menu-badge-${badge.severity}`" :title="badgeTooltip">{{ badge.count }}<span class="sr-only"> : {{ badge.labels.join(', ') }}</span></span>
  </span>
</template>

<script setup lang="ts">
// Contenu d'une entrée du menu, à N'IMPORTE QUEL niveau (rubrique, sous-groupe, écran ; menu déplié ou
// fenêtre du menu replié) : NotebooksTree.vue l'emploie pour chacune, si bien qu'une règle d'affichage
// d'une entrée ne s'écrit qu'ici.
// - Toute feuille `action` (elle ouvre un assistant, qui écrit en base) porte l'icône « lancer », quel
//   que soit son niveau, sans rien déclarer dans ui.json.
// - Pastille d'état (sous-groupe d'une rubrique guidée) et compteur (écran) : calculés par
//   useMenuGuidance, passés ici tels quels (architecture.md § 28.Q, « Le menu guidé »).
import { computed } from 'vue';
import BaseIcon from './BaseIcon.vue';
import { $gettext } from '../i18n';
import type { ScreenBadge, StepState } from '../utils/tiles';

const props = defineProps<{
  node: { title: string; action?: unknown };
  state?: StepState | null;
  badge?: ScreenBadge | null;
}>();

// Infobulle du compteur : ce qu'il compte, point par point, et où le traiter.
const badgeTooltip = computed(() => (props.badge
  ? [$gettext('Points à traiter, repris du tableau de bord :'), ...props.badge.labels.map((label) => `• ${label}`), $gettext('Ouvrez l’écran pour les traiter.')].join('\n')
  : ''));

const stateLabel = computed(() => {
  if (props.state === 'done') return $gettext('Terminée');
  if (props.state === 'running') return $gettext('En cours');
  return $gettext('À faire');
});
</script>

<style scoped>
.menu-entry { display: contents; }
/* Libellé : passe à la ligne plutôt que d'être coupé par la largeur du menu. */
.menu-label { min-width: 0; white-space: normal; line-height: 1.35; }
/* Pastille d'état : mêmes formes et couleurs que les étapes du tableau de bord (tiles/StepTile.vue). */
.menu-step { display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; width: 14px; height: 14px; box-sizing: border-box; border: 1.5px solid var(--color-border-strong); border-radius: var(--radius-pill); background: var(--color-surface); }
.menu-step-running { border-color: var(--color-warning); }
.menu-step-running::after { content: ''; width: 6px; height: 6px; border-radius: var(--radius-pill); background: var(--color-warning); }
.menu-step-done { border-color: var(--color-success); background: color-mix(in srgb, var(--color-success) 14%, var(--color-surface)); }
.menu-step-done :deep(svg) { width: 10px; height: 10px; stroke: var(--color-success); stroke-width: 3; }
.menu-badge { flex-shrink: 0; margin-left: auto; padding: 0 6px; min-width: 18px; box-sizing: border-box; border-radius: var(--radius-pill); font-size: var(--text-xs); font-weight: 600; line-height: 18px; text-align: center; }
.menu-badge-blocking, .menu-badge-error { background: var(--color-danger-bg); color: var(--color-danger); border: 1px solid var(--color-danger-border); }
.menu-badge-warning { background: var(--color-warning-bg); color: var(--color-warning); border: 1px solid var(--color-warning-border); }
.menu-wizard-icon { flex-shrink: 0; width: 12px; height: 12px; stroke: var(--color-accent); fill: color-mix(in srgb, var(--color-accent) 20%, transparent); }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
</style>
