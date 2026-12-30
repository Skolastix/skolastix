<template>
  <!-- Fichier dans une cellule de liste (variante de cellule du widget `binary`, registre) : jamais
       le contenu, un badge de présence ; le détail et l'édition se font dans la fiche
       (BinaryFileField). Une liste ne renvoie aucune colonne binaire (architecture.md § 15.AR) :
       le badge ne voit le fichier que dans une ligne déjà complétée par la fiche. -->
  <span class="inline-binary-badge" :title="modelValue?.filename || ''"><template v-if="modelValue?.data_base64"><BaseIcon name="paperclip" /> {{ $gettext('Fichier') }}</template><template v-else>—</template></span>
</template>

<script setup lang="ts">
import BaseIcon from '../../BaseIcon.vue';
import { $gettext } from '../../../i18n';
import type { FieldWidgetProps } from './fieldWidget';

defineProps<FieldWidgetProps>();
</script>

<style scoped>
.inline-binary-badge {
  display: inline-block;
  width: 100%;
  padding: 6px 10px;
  box-sizing: border-box;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  --icon-size: 13px;
}
</style>
