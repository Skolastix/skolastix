<template>
  <!-- Infobulle du placement assisté (spec.md, « Filtres Cumulatifs » § 5 ; architecture.md
       § 15.AL) : verdict du créneau, une ligne par règle enfreinte, cours en conflit nommés. Elle
       remplace l'attribut title natif (texte brut, invisible pendant un glisser-déposer). -->
  <Teleport to="body">
    <div v-if="info && anchor" ref="tipRef" class="hm-tip" role="tooltip" :style="style">
      <div class="hm-tip-head">
        <span class="hm-tip-slot">{{ info.slot }}</span>
        <span class="hm-tip-verdict" :class="`is-${info.verdict}`">{{ verdictLabel }}</span>
      </div>
      <div class="hm-tip-body">
        <div v-for="(reason, i) in info.reasons" :key="i" class="hm-tip-reason">
          <span class="hm-tip-icon" :class="`is-${reason.level}`" aria-hidden="true"><BaseIcon :name="reason.icon" /></span>
          <span class="hm-tip-rule">{{ reason.label }}</span>
          <span v-for="(detail, j) in reason.details" :key="j" class="hm-tip-detail">{{ detail }}</span>
        </div>
        <span v-if="info.reasons.length === 0" class="hm-tip-none">{{ $gettext('Aucune règle enfreinte.') }}</span>
      </div>
      <div class="hm-tip-foot">
        <span>{{ footLabel }}</span>
        <span class="hm-tip-score">{{ $gettext('%{hard} H · %{medium} M', { hard: info.hard, medium: info.medium }) }}</span>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch, nextTick } from 'vue';
import { computePosition, autoUpdate, flip, offset, shift } from '@floating-ui/dom';
import BaseIcon from '../../../components/BaseIcon.vue';
import { $gettext } from '../../../i18n';

export interface HeatmapTooltipReason {
  label: string;
  details: string[];
  level: 'hard' | 'medium';
  icon: string;
}

export interface HeatmapTooltipInfo {
  slot: string;
  verdict: 'r' | 'o' | 'g';
  reasons: HeatmapTooltipReason[];
  hard: number;
  medium: number;
}

const props = defineProps<{
  anchor: HTMLElement | null;
  info: HeatmapTooltipInfo | null;
}>();

const tipRef = ref<HTMLElement | null>(null);
const style = ref<Record<string, string>>({ position: 'fixed', top: '0px', left: '0px' });
let stop: (() => void) | null = null;

const verdictLabel = computed(() => {
  if (!props.info) return '';
  if (props.info.verdict === 'r') return $gettext('Impossible');
  if (props.info.verdict === 'o') return $gettext('Possible, pénalisé');
  return $gettext('Libre');
});

const footLabel = computed(() => {
  if (!props.info) return '';
  if (props.info.verdict === 'r') return $gettext('Placer ici crée un conflit');
  if (props.info.verdict === 'o') return $gettext('Placer ici est permis');
  return $gettext('Placer ici est sans pénalité');
});

async function update() {
  if (!props.anchor || !tipRef.value) return;
  const { x, y } = await computePosition(props.anchor, tipRef.value, {
    strategy: 'fixed',
    placement: 'right-start',
    middleware: [offset(8), flip({ fallbackPlacements: ['left-start', 'bottom-start', 'top-start'] }), shift({ padding: 8 })],
  });
  style.value = { position: 'fixed', top: `${y}px`, left: `${x}px` };
}

watch(() => [props.anchor, props.info], async () => {
  stop?.();
  stop = null;
  if (!props.anchor || !props.info) return;
  await nextTick();
  if (props.anchor && tipRef.value) stop = autoUpdate(props.anchor, tipRef.value, update);
});

onUnmounted(() => stop?.());
</script>

<style scoped>
.hm-tip {
  z-index: 5200;
  width: 300px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  font-size: var(--text-sm);
  color: var(--color-text);
  pointer-events: none;
}

.hm-tip-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px 7px;
  border-bottom: 1px solid var(--color-border);
}

.hm-tip-slot {
  font-weight: 600;
}

.hm-tip-verdict {
  margin-left: auto;
  font-size: var(--text-xs);
  font-weight: 600;
  border-radius: var(--radius-pill);
  padding: 1px 8px;
  white-space: nowrap;
}

.hm-tip-verdict.is-r { background: var(--color-danger-bg); color: var(--color-danger); }
.hm-tip-verdict.is-o { background: var(--color-warning-bg); color: var(--color-warning); }
.hm-tip-verdict.is-g { background: var(--color-success-bg); color: var(--color-success); }

.hm-tip-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px 12px;
}

.hm-tip-reason {
  display: grid;
  grid-template-columns: 20px 1fr;
  column-gap: 7px;
  row-gap: 1px;
}

.hm-tip-icon {
  grid-row: span 6;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  display: grid;
  place-items: center;
  --icon-size: 12px;
}

.hm-tip-icon.is-hard { background: var(--color-danger-bg); color: var(--color-danger); }
.hm-tip-icon.is-medium { background: var(--color-warning-bg); color: var(--color-warning); }

.hm-tip-rule {
  font-weight: 600;
}

.hm-tip-detail {
  grid-column: 2;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
}

.hm-tip-none {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.hm-tip-foot {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 12px;
  border-top: 1px solid var(--color-border);
  background: var(--color-bg-subtle);
  border-radius: 0 0 var(--radius-container) var(--radius-container);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.hm-tip-score {
  white-space: nowrap;
}
</style>
