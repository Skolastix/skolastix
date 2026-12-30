<template>
  <span class="record-avatar" :style="boxStyle" aria-hidden="true">
    <!-- Avatar d'un enregistrement (widgets « many2one_avatar » et « many2many_tags_avatar »,
         vignette d'une liste), comme Odoo : sa photo, carrée à coins arrondis, recadrée ; sinon ses
         initiales en blanc sur une couleur tirée de son nom. Décoratif (aria-hidden) : le nom est
         toujours écrit à côté, ou porté par la cellule. Commentaire DANS la racine : placé avant,
         il ferait du composant un fragment, et les classes du parent (value-avatar, tag-avatar) ne
         s'appliqueraient pas. -->
    <img
      v-if="shownSrc"
      :src="shownSrc"
      alt=""
      class="record-avatar-img"
      loading="lazy"
      decoding="async"
      @error="failedSrc = shownSrc"
    />
    <span v-else class="record-avatar-initials">{{ initials }}</span>
  </span>
</template>

<script setup lang="ts">
// La photo n'est jamais dans une liste ni dans une liste de choix (audit d'architecture FRONT-7,
// architecture.md § 15.AR) : l'avatar affiche la VIGNETTE de 128 px, servie à part par son adresse
// (`src`, utils/avatarUrl.ts), chargée seulement quand elle devient visible (`loading="lazy"`) et
// gardée par le navigateur. Une vignette introuvable (photo retirée entre-temps, droits) laisse
// place aux initiales.
//
// Sans photo, Odoo génère une image : l'initiale en blanc sur une teinte calculée d'après le nom
// (avatar_mixin.py). Ici, la teinte est l'une des couleurs d'enregistrement de l'application
// (utils/recordColors.ts, toutes lisibles sous un texte blanc), choisie de façon stable d'après le
// nom : une même personne garde sa couleur partout.
import { computed, ref } from 'vue';
import { RECORD_COLOR_PALETTE, readableTextOn } from '../utils/recordColors';

const props = withDefaults(defineProps<{
  // Adresse de la vignette (recordAvatarUrl), null sans photo.
  src?: string | null;
  name?: string;
  // Côté du carré, en pixels : 24 dans un champ ou une étiquette (la hauteur d'une ligne de
  // texte), 20 dans une liste de choix, 32 en vignette de liste.
  size?: number;
}>(), { size: 24 });

// Adresse en échec : les initiales la remplacent, jusqu'à ce que l'adresse change.
const failedSrc = ref<string | null>(null);
const shownSrc = computed(() => (props.src && props.src !== failedSrc.value ? props.src : null));

const initials = computed(() => (props.name || '')
  .split(/[\s-]+/)
  .filter(Boolean)
  .slice(0, 2)
  .map((part) => part[0]!.toUpperCase())
  .join(''));

/** Couleur stable d'un nom dans la palette (somme pondérée des caractères). */
function colorOf(name: string): string {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) >>> 0;
  return RECORD_COLOR_PALETTE[hash % RECORD_COLOR_PALETTE.length]!;
}

const boxStyle = computed(() => {
  const style: Record<string, string> = { width: `${props.size}px`, height: `${props.size}px`, fontSize: `${Math.round(props.size * 0.42)}px` };
  if (!shownSrc.value) {
    const color = colorOf(props.name || '?');
    style.backgroundColor = color;
    style.color = readableTextOn(color);
  }
  return style;
});
</script>

<style scoped>
.record-avatar {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-control);
  overflow: hidden;
  vertical-align: middle;
}

.record-avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.record-avatar-initials {
  font-weight: 600;
  line-height: 1;
  letter-spacing: 0.02em;
}
</style>
