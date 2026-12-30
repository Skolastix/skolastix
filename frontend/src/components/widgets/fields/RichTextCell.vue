<template>
  <!-- Texte mis en forme dans une cellule de liste (variante de cellule du widget `richtext`,
       registre) : son texte brut sur une ligne, entier au survol ; jamais modifié dans la liste — la
       mise en forme se fait dans la fiche (RichTextField). -->
  <InlineTextArea
    :modelValue="richTextToPlain(modelValue)"
    disabled
    :ariaLabel="ariaLabel"
  />
</template>

<script setup lang="ts">
import InlineTextArea from '../../InlineTextArea.vue';
import { richTextToPlain } from '../../../utils/richText';
import type { FieldWidgetProps } from './fieldWidget';

defineProps<FieldWidgetProps>();
</script>
