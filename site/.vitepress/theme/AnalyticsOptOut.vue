<script setup lang="ts">
/**
 * Opt-out of the audience measurement (privacy page), for this browser and every page: see
 * analytics.ts. Refusing also deletes the visitor identifier.
 */
import { computed, onMounted, ref } from 'vue'
import { useData } from 'vitepress'
import { isOptedOut, setOptedOut } from './analytics'

const { lang } = useData()
const french = computed(() => lang.value.startsWith('fr'))

/** null until mounted: the server-side render cannot read localStorage. */
const optedOut = ref<boolean | null>(null)

onMounted(() => {
  optedOut.value = isOptedOut()
})

function toggle(): void {
  setOptedOut(!optedOut.value)
  optedOut.value = !optedOut.value
}

const status = computed(() => {
  if (optedOut.value === null) return ''
  if (french.value) {
    return optedOut.value
      ? "Vos visites ne sont pas mesurées sur ce navigateur."
      : 'Vos visites sont mesurées anonymement sur ce navigateur.'
  }
  return optedOut.value
    ? 'Your visits are not measured in this browser.'
    : 'Your visits are measured anonymously in this browser.'
})

const label = computed(() => {
  if (french.value) return optedOut.value ? 'Accepter à nouveau la mesure' : 'Ne plus être mesuré'
  return optedOut.value ? 'Allow measurement again' : 'Stop measuring my visits'
})
</script>

<template>
  <div v-if="optedOut !== null" class="analytics-opt-out">
    <p role="status">{{ status }}</p>
    <button type="button" @click="toggle">{{ label }}</button>
  </div>
</template>

<style scoped>
.analytics-opt-out {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 16px;
  margin: 16px 0;
  padding: 12px 16px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  background: var(--vp-c-bg-soft);
}

.analytics-opt-out p {
  margin: 0;
}

.analytics-opt-out button {
  padding: 6px 14px;
  border: 1px solid var(--vp-c-brand-1);
  border-radius: 6px;
  color: var(--vp-c-brand-1);
  font-weight: 500;
}

.analytics-opt-out button:hover {
  background: var(--vp-c-brand-soft);
}

.analytics-opt-out button:focus-visible {
  outline: 2px solid var(--vp-c-brand-1);
  outline-offset: 2px;
}
</style>
