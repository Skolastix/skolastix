<template>
  <!-- Avatar d'un enregistrement (widget « many2one_avatar », comme Odoo) : sa photo en rond, sinon
       ses initiales sur un fond neutre. Décoratif (aria-hidden) : le nom est toujours écrit à côté. -->
  <span class="record-avatar" :class="{ 'is-small': size === 'small' }" aria-hidden="true">
    <img v-if="src" :src="src" alt="" class="record-avatar-img" />
    <span v-else class="record-avatar-initials">{{ initials }}</span>
  </span>
</template>

<script setup lang="ts">
// La photo est la valeur générique d'un champ binaire ({ filename, mime_type, data_base64 }, voir
// ImageField.vue), lue dans l'enregistrement complet de l'option (rawData) : les listes de
// relation la chargent déjà, aucune requête de plus.
import { computed } from 'vue';

const props = withDefaults(defineProps<{
  image?: { mime_type?: string; data_base64?: string } | null;
  name?: string;
  size?: 'normal' | 'small';
}>(), { size: 'normal' });

const src = computed(() => (props.image?.data_base64
  ? `data:${props.image.mime_type || 'image/jpeg'};base64,${props.image.data_base64}`
  : null));

const initials = computed(() => (props.name || '')
  .split(/[\s-]+/)
  .filter(Boolean)
  .slice(0, 2)
  .map((part) => part[0]!.toUpperCase())
  .join(''));
</script>

<style scoped>
.record-avatar {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  overflow: hidden;
  background-color: var(--color-bg-subtle);
  border: 1px solid var(--color-border);
}

.record-avatar.is-small {
  width: 20px;
  height: 20px;
}

.record-avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.record-avatar-initials {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-muted);
  line-height: 1;
}
</style>
