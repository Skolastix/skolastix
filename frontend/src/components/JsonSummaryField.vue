<template>
  <!-- Champ objet calculé côté serveur (ex : Course.underventilated_resource_ids), toujours en
       lecture seule : un résumé compact, et le détail derrière un vrai bouton (RGAA 10.13 —
       auparavant une infobulle au seul survol, inaccessible au clavier et au toucher). -->
  <div class="json-summary" :class="{ 'is-compact': compact }">
    <template v-if="hasValue">
      <span class="json-summary-text">{{ summary }}</span>
      <button
        type="button"
        class="json-summary-btn"
        :title="$gettext('Voir le détail')"
        :aria-label="label ? $gettext('Voir le détail : %{label}', { label }) : $gettext('Voir le détail')"
        @click.stop="open = true"
      ><BaseIcon name="eye" /></button>
    </template>
    <span v-else class="json-summary-text">—</span>

    <BaseModal v-model="open" :title="label || $gettext('Détail')" max-width="560px">
      <pre class="json-summary-detail">{{ detail }}</pre>
    </BaseModal>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import BaseIcon from './BaseIcon.vue';
import BaseModal from './BaseModal.vue';
import { $gettext, $ngettext } from '../i18n';

const props = defineProps<{
  value: unknown;
  /** Libellé du champ : titre de la fenêtre de détail et nom du bouton. */
  label?: string;
  /** Cellule de liste : texte plus court. */
  compact?: boolean;
  /** Ce que compte le résumé (« séquences ») : « 20 séquences » au lieu du texte par défaut. */
  unitLabel?: string;
}>();

const open = ref(false);
const count = computed(() => (props.value && typeof props.value === 'object' ? Object.keys(props.value as object).length : 0));
const hasValue = computed(() => count.value > 0);
const summary = computed(() => (props.unitLabel
  ? `${count.value} ${props.unitLabel}`
  : props.compact
  ? $ngettext('%{count} type(s)', '%{count} type(s)', count.value, { count: count.value })
  : $ngettext('%{count} type(s) de ressource', '%{count} type(s) de ressource', count.value, { count: count.value })));
const detail = computed(() => JSON.stringify(props.value, null, 2));
</script>

<style scoped>
.json-summary {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 6px 10px;
  box-sizing: border-box;
  color: var(--color-text-secondary);
  font-size: var(--text-md);
}

.json-summary.is-compact {
  padding: 2px 10px;
  font-size: var(--text-sm);
  white-space: nowrap;
}

.json-summary-text {
  font-style: italic;
  overflow: hidden;
  text-overflow: ellipsis;
}

.json-summary-btn {
  display: inline-grid;
  place-items: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  --icon-size: 14px;
}

.json-summary-btn:hover {
  background: var(--color-hover);
  color: var(--color-accent);
}

.json-summary-detail {
  margin: 0;
  max-height: 60vh;
  overflow: auto;
  font-size: var(--text-sm);
  white-space: pre-wrap;
}
</style>
