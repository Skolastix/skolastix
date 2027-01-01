<template>
  <!-- Photo dans une cellule de liste (variante de cellule du widget `image`, registre) : une
       vignette ronde, la photo ou les initiales de la ligne (RecordAvatar.vue, comme le widget
       « image » d'une liste d'Odoo) ; elle s'agrandit et se change dans la fiche. Nommée par la
       colonne et la ligne. La ligne ne porte jamais la photo, seulement l'empreinte de sa vignette,
       servie à part (utils/avatarUrl.ts, architecture.md § 15.AR). -->
  <span
    class="inline-photo"
    role="img"
    :aria-label="parentRecord?.[thumbnailVersionKey(fieldKey)] ? $gettext('%{field} de « %{name} »', { field: ariaLabel ?? '', name: recordLabel ?? '' }) : $gettext('Aucune photo')"
  ><RecordAvatar :src="recordAvatarUrl(parentResource, parentRecord, fieldKey)" :name="recordLabel ?? ''" :size="32" /></span>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import RecordAvatar from '../../RecordAvatar.vue';
import { $gettext } from '../../../i18n';
import { recordAvatarUrl, thumbnailVersionKey } from '../../../utils/avatarUrl';
import type { FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps>();
const fieldKey = computed<string>(() => props.field?.key ?? '');
</script>

<style scoped>
/* Vignette centrée verticalement dans la ligne. */
.inline-photo {
  display: inline-flex;
  align-items: center;
  vertical-align: middle;
}
</style>
