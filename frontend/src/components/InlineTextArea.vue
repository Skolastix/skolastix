<template>
  <!-- Texte long dans une cellule de liste (FormField.multiline, colonne `Text`, GenericListRow) :
       au repos, la première ligne, le texte entier au survol (title) ; en saisie, la zone s'agrandit
       sur place jusqu'à son contenu, et la ligne du tableau avec elle. Entrée valide (comme les
       autres cellules), Maj+Entrée va à la ligne. En lecture seule, un texte d'une ligne terminé par
       « … » : une zone désactivée ne recevrait pas le survol, donc pas l'infobulle. Un
       <input type="text"> ne convenait pas : il retire les retours à la ligne de sa valeur, et les
       aurait perdus au premier enregistrement. -->
  <span
    v-if="disabled"
    class="inline-text-readonly"
    :title="modelValue || undefined"
  >{{ modelValue || '' }}</span>
  <textarea
    v-else
    ref="area"
    rows="1"
    class="inline-input inline-textarea"
    :class="{ 'is-editing': editing }"
    :value="modelValue ?? ''"
    :title="editing ? undefined : (modelValue || undefined)"
    :required="required"
    :aria-label="ariaLabel"
    @focus="onFocus"
    @input="fit"
    @blur="onBlur"
    @keydown.enter="onEnter"
    @change="emit('change', ($event.target as HTMLTextAreaElement).value)"
  ></textarea>
</template>

<script setup lang="ts">
import { nextTick, ref } from 'vue';

defineProps<{
  modelValue?: string | null;
  disabled?: boolean;
  required?: boolean;
  ariaLabel?: string;
}>();

const emit = defineEmits<{ (e: 'change', value: string): void }>();

const area = ref<HTMLTextAreaElement | null>(null);
const editing = ref(false);

// Hauteur au plus juste du contenu, plafonnée par la CSS (max-height) au-delà de laquelle la zone défile.
function fit() {
  const el = area.value;
  if (!el || !editing.value) return;
  el.style.height = 'auto';
  el.style.height = `${el.scrollHeight + 2}px`;
}

function onFocus() {
  editing.value = true;
  nextTick(fit);
}

function onBlur() {
  editing.value = false;
  if (area.value) area.value.style.height = '';
}

// Entrée seule : valider la cellule (blur déclenche `change`) ; Maj+Entrée : retour à la ligne natif.
function onEnter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing) return;
  event.preventDefault();
  area.value?.blur();
}
</script>

<style scoped>
/* Même habillage que les autres cellules (.inline-input, GenericListRow.vue) ; au repos, une seule
   ligne, le reste masqué. */
.inline-textarea {
  display: block;
  box-sizing: border-box;
  resize: none;
  overflow: hidden;
  white-space: nowrap;
  line-height: 1.45;
  height: calc(1.45em + 14px);
}

.inline-textarea.is-editing {
  white-space: pre-wrap;
  overflow-y: auto;
  max-height: calc(8 * 1.45em + 14px);
}

/* Lecture seule : une ligne, « … » en bout, retours à la ligne lus comme des espaces ; même place
   que le texte d'une cellule (.inline-input), sans son effet de survol de champ éditable. */
.inline-text-readonly {
  display: block;
  box-sizing: border-box;
  padding: 6px 10px;
  border: 1px solid transparent;
  color: var(--color-text);
  font-size: var(--text-sm);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
