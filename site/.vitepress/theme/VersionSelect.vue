<script setup lang="ts">
// "Votre version :" / "Your version:" selector at the top of the documentation pages
// (documentation and guide/<version>/…, in both languages). Versions come from
// themeConfig.docVersions (config.mts, built from guide/versions.json): latest first, then each
// release tag from newest to oldest, then dev. Switching keeps the same guide when the chosen
// version has it, else opens that version's index.
import { computed } from 'vue'
import { useData, useRouter, withBase } from 'vitepress'

interface DocVersion {
  id: string
  label: string
  tag: string | null
  slugs: string[]
}

const TEXTS = {
  fr: {
    label: 'Votre version :',
    dev: 'Documentation de la version en développement : elle peut décrire des fonctions qui ne sont pas encore dans une version publiée.',
    older: (tag: string | null) => `Vous consultez la documentation de la version ${tag}.`,
    latest: (tag: string) => `La dernière version publiée est la ${tag}.`,
    none: "Aucune version n'est encore publiée.",
  },
  en: {
    label: 'Your version:',
    dev: 'Documentation of the version in development: it may describe features that are not in a released version yet.',
    older: (tag: string | null) => `You are reading the documentation of version ${tag}.`,
    latest: (tag: string) => `The latest released version is ${tag}.`,
    none: 'No version has been released yet.',
  },
}

const { theme, page } = useData()
const router = useRouter()

const versions = computed<DocVersion[]>(() => theme.value.docVersions ?? [])
const location = computed(() => {
  const match = /^(en\/)?(?:documentation\.md|guide\/([^/]+)\/(.+)\.md)$/.exec(page.value.relativePath)
  if (!match) return null
  const slug = match[3] && match[3] !== 'index' ? match[3] : null
  return { prefix: match[1] ? '/en/' : '/', lang: match[1] ? 'en' : 'fr', versionId: match[2] ?? 'latest', slug } as const
})
const texts = computed(() => TEXTS[location.value?.lang ?? 'fr'])
const current = computed(() => versions.value.find((version) => version.id === location.value?.versionId))
const latest = computed(() => versions.value[0])

function switchVersion(event: Event): void {
  const target = versions.value.find((version) => version.id === (event.target as HTMLSelectElement).value)
  if (!target || !location.value) return
  const { prefix, slug } = location.value
  const path = slug && target.slugs.includes(slug) ? `${prefix}guide/${target.id}/${slug}` : `${prefix}guide/${target.id}/`
  router.go(withBase(path))
}
</script>

<template>
  <div v-if="location && current" class="version-select">
    <label>
      <span class="version-select-label">{{ texts.label }}</span>
      <select :value="current.id" @change="switchVersion">
        <option v-for="version in versions" :key="version.id" :value="version.id">{{ version.label }}</option>
      </select>
    </label>
    <p v-if="current.id === 'dev'" class="version-select-note">{{ texts.dev }}</p>
    <p v-else-if="current.id !== latest?.id" class="version-select-note">
      {{ texts.older(current.tag) }} {{ latest?.tag ? texts.latest(latest.tag) : texts.none }}
    </p>
  </div>
</template>

<style scoped>
.version-select {
  margin-bottom: 1.5rem;
  padding: 0.6rem 0.9rem;
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  background: var(--vp-c-bg-soft);
  font-size: 0.9rem;
}
.version-select label { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.version-select-label { font-weight: 600; }
.version-select select {
  padding: 0.25rem 0.5rem;
  border: 1px solid var(--vp-c-divider);
  border-radius: 6px;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-1);
  font: inherit;
  cursor: pointer;
}
.version-select select:focus-visible { outline: 2px solid var(--vp-c-brand-1); outline-offset: 1px; }
.version-select-note { margin: 0.5rem 0 0; color: var(--vp-c-warning-1); line-height: 1.5; }
</style>
