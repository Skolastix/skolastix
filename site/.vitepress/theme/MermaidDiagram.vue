<script setup lang="ts">
// Renders one ```mermaid block (see the fence rule in config.mts). Mermaid is a large library: it is
// imported here, on demand, so only pages that contain a diagram download it.
import { onMounted, ref, watch } from 'vue'
import { useData } from 'vitepress'

const props = defineProps<{ code: string }>()
const { isDark } = useData()
const container = ref<HTMLDivElement>()
let renderCount = 0

async function render(): Promise<void> {
  const { default: mermaid } = await import('mermaid')
  mermaid.initialize({ startOnLoad: false, theme: isDark.value ? 'dark' : 'default' })
  const id = `mermaid-${Math.random().toString(36).slice(2)}-${renderCount++}`
  const { svg } = await mermaid.render(id, decodeURIComponent(props.code))
  if (container.value) container.value.innerHTML = svg
}

onMounted(render)
watch(isDark, render)
</script>

<template>
  <div ref="container" class="mermaid-diagram" />
</template>

<style scoped>
.mermaid-diagram { display: flex; justify-content: center; margin: 1.5rem 0; overflow-x: auto; }
</style>
