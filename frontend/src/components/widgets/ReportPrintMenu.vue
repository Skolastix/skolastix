<!--
  Point d'entrée unique "Imprimer" pour les actions __actions__ de type "report" (voir
  architecture.md §22.D) — un seul bouton, quelle que soit la vue (GenericList.vue, GenericForm.vue)
  qui le pose, déroulant la liste des rapports disponibles pour l'objet. Absent du DOM tant que
  `actions` est vide (porté par le `v-if` de l'appelant), donc sans effet sur une ressource qui ne
  déclare aucun rapport.

  La résolution des ids imprimés dépend du CONTEXTE d'appel (sélection de liste, enregistrement de
  formulaire...), pas de l'action elle-même (qui n'a plus de `scope`, voir course.py) — d'où
  `resolveIds`, fourni par l'appelant plutôt que codé ici.
-->
<template>
  <DropdownMenuButton
    :items="menuItems"
    :tooltip="tooltip"
    :loading="pending"
    @select="runAction"
  >
    <template #icon>
      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
        <path stroke-linecap="round" stroke-linejoin="round" d="M6.72 13.829c-.24.03-.48.062-.72.096m.72-.096a42.415 42.415 0 0110.56 0m-10.56 0L6.34 18m10.94-4.171c.24.03.48.062.72.096m-.72-.096L17.66 18m0 0l.229 2.523a1.125 1.125 0 01-1.12 1.227H7.231c-.662 0-1.18-.568-1.12-1.227L6.34 18m11.318 0h1.091A2.25 2.25 0 0021 15.75V9.456c0-1.081-.768-2.015-1.837-2.175a48.055 48.055 0 00-1.913-.247M6.34 18H5.25A2.25 2.25 0 013 15.75V9.456c0-1.081.768-2.015 1.837-2.175a48.041 48.041 0 011.913-.247m10.5 0a48.536 48.536 0 00-10.5 0m10.5 0V3.375c0-.621-.504-1.125-1.125-1.125h-8.25c-.621 0-1.125.504-1.125 1.125v3.659M18 10.5h.008v.008H18V10.5zm-3 0h.008v.008H15V10.5z" />
      </svg>
    </template>
    {{ $gettext('Imprimer') }}<span v-if="badge">{{ ` (${badge})` }}</span>
  </DropdownMenuButton>
</template>

<script setup lang="ts">
// Le menu déroulant lui-même (bouton, positionnement, clic extérieur) vit dans
// DropdownMenuButton.vue, partagé avec le menu « Importer / Exporter » de GenericList.vue (export, import).
import { computed, ref } from 'vue';
import DropdownMenuButton, { type DropdownMenuItem } from '../DropdownMenuButton.vue';
import { useNotificationStore } from '../../stores/notifications';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';

const props = defineProps<{
  actions: any[];
  resolveIds: () => number[];
  // Optionnels, réservés à GenericList.vue (badge du nombre de lignes sélectionnées + infobulle
  // explicitant le comportement "sélection sinon toute la liste") — GenericForm.vue n'en a pas
  // besoin, sa cible est toujours sans ambiguïté (l'enregistrement affiché, ou l'édition groupée).
  badge?: number | string;
  tooltip?: string;
}>();

const notificationStore = useNotificationStore();

// Génération PDF potentiellement longue (plusieurs secondes, voire plusieurs dizaines pour les
// grilles de tout un établissement — voir architecture.md §22.I — plus l'attente dans la file du
// pool d'impression, §22.J) : sans indicateur, un clic sans effet visible immédiat lit comme un
// bouton cassé. Réutilise le sablier déjà porté par BaseButton (voir son prop `loading`).
const pending = ref(false);

const menuItems = computed<DropdownMenuItem[]>(() =>
  props.actions.map((action: any) => ({ id: String(action.id), label: action.label || action.name }))
);

async function runAction(item: DropdownMenuItem) {
  const action = props.actions.find((candidate: any) => String(candidate.id) === item.id);
  if (!action) return;
  pending.value = true;
  try {
    await api.downloadReport(action.report, props.resolveIds());
  } catch (error: any) {
    // File d'impression pleine (503) : passager, présenté comme une information qui disparaît
    // seule — pas une erreur rouge à fermer à la main pour un simple « réessayez ».
    const type = error instanceof api.PrintBusyError ? 'info' : 'error';
    notificationStore.showNotification(type, error?.message || $gettext("Erreur lors de la génération du document."));
  } finally {
    pending.value = false;
  }
}
</script>
