<script setup lang="ts">
/**
 * Presentation video, served from the site itself: site.yml downloads it from the "demo-video"
 * GitHub release into public/videos/ before the build (architecture.md § 27.G). No third party,
 * no cookie. When the file is missing (no such release yet, or a local build without it), the
 * player fails to load and hides itself, title included, instead of showing an empty frame.
 */
import { computed, onMounted, ref } from 'vue'
import { useData, withBase } from 'vitepress'

const { lang } = useData()
const french = computed(() => lang.value.startsWith('fr'))
const available = ref(true)
const player = ref<HTMLVideoElement | null>(null)

// The server-rendered player may fail before hydration attaches @error: check once mounted too.
// Only `error` counts: a player created on the client (dev server, or arriving on the page by a
// link inside the site) is briefly in NETWORK_NO_SOURCE while it starts loading, which is not a failure.
onMounted(() => {
  if (player.value?.error) available.value = false
})
</script>

<template>
  <section v-if="available" class="demo-video">
    <h2>{{ french ? 'Découvrir Skolastix en vidéo' : 'Skolastix in a short video' }}</h2>
    <figure>
      <video
        ref="player"
        controls
        preload="metadata"
        playsinline
        :poster="withBase('/videos/skolastix.jpg')"
        :src="withBase('/videos/skolastix.mp4')"
        :aria-label="french ? 'Vidéo de présentation de Skolastix' : 'Skolastix presentation video'"
        @error="available = false"
      />
      <figcaption v-if="!french">Narrated in French.</figcaption>
    </figure>
  </section>
</template>

<style scoped>
.demo-video figure {
  margin: 1.5rem 0 0;
}
.demo-video video {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 10;
  border-radius: 12px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg-soft);
}
.demo-video figcaption {
  margin-top: 0.5rem;
  font-size: 0.875rem;
  color: var(--vp-c-text-2);
}
</style>
