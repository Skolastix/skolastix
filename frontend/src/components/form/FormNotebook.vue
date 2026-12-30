<template>
  <!-- Mise en page à onglets (notebook / page, voir architecture.md) : la barre d'onglets, puis la
       page active, rendue par FormLayoutGrid (emplacement `page`). Motif « onglets » de WAI-ARIA
       (RGAA 7.1) : un seul arrêt de tabulation (l'onglet actif), les flèches, Début et Fin changent
       d'onglet ; l'onglet actif est annoncé « sélectionné ». -->
  <div
    class="form-notebook"
    :class="{ 'form-notebook--panel-page': isPanelPage }"
    :style="{ gridColumn: '1 / -1', width: '100%' }"
  >
    <div class="form-notebook-tabs" role="tablist" @keydown="onTabsKeydown">
      <!-- Badge : nombre de réglages actifs de l'onglet (groupes `highlightActive`) — on voit, sans
           l'ouvrir, quel onglet porte effectivement quelque chose. -->
      <button
        v-for="(page, i) in pages"
        :id="`${tabUid}-tab-${i}`"
        :key="i"
        type="button"
        role="tab"
        :aria-selected="i === activeIndex ? 'true' : 'false'"
        :aria-controls="`${tabUid}-panel`"
        :tabindex="i === activeIndex ? 0 : -1"
        class="form-notebook-tab"
        :class="{ 'form-notebook-tab-active': i === activeIndex }"
        @click.prevent="activeIndex = i"
      >{{ page.string || $gettext('Onglet %{number}', { number: i + 1 }) }}<span
        v-if="activeCounts[i] > 0"
        class="form-notebook-tab-count"
        :aria-label="$ngettext('%{count} réglage actif', '%{count} réglages actifs', activeCounts[i], { count: activeCounts[i] })"
      >{{ activeCounts[i] }}</span></button>
    </div>
    <div
      :id="`${tabUid}-panel`"
      class="form-notebook-page"
      role="tabpanel"
      :aria-labelledby="`${tabUid}-tab-${activeIndex}`"
      :style="isPanelPage ? { display: 'flex', flexDirection: 'column', width: '100%' } : {
        display: 'grid',
        gridTemplateColumns: inline ? 'max-content 1fr' : 'max-content 1fr max-content 1fr',
        gap: '10px',
        alignItems: 'center',
        width: '100%',
      }"
    >
      <slot v-if="activePage" name="page" :page="activePage" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, inject, nextTick, useId, watch } from 'vue';
import { $gettext, $ngettext } from '../../i18n';
import { countActiveFields } from './formLayout';
import { FORM_CONTEXT } from './formContext';
import type { FormRecord, LayoutElement } from './formTypes';

const props = defineProps<{
  notebookId: string;
  pages: LayoutElement[];
  localModel: FormRecord;
  inline?: boolean;
}>();

defineSlots<{ page(props: { page: LayoutElement }): unknown }>();

const form = inject(FORM_CONTEXT)!;

// Onglet actif : tenu par la fiche (FormContext.notebookActiveIndex, clé = notebookId) plutôt
// qu'ici — la validation des champs requis bascule sur l'onglet d'un champ resté vide, y compris un
// onglet qui n'est pas affiché (une page non active n'est pas rendue dans le DOM).
const activeIndex = computed({
  get: () => {
    const index = form.notebookActiveIndex[props.notebookId] ?? 0;
    return index < props.pages.length ? index : 0;
  },
  set: (value: number) => { form.notebookActiveIndex[props.notebookId] = value; },
});
const activePage = computed(() => props.pages[activeIndex.value]);

// Onglet occupé uniquement par un (ou des) panneau(x) de module (nœud 'panel') : le panneau prend
// toute la place de l'onglet, sans marge (voir .form-notebook--panel-page, main.css).
const isPanelPage = computed(() => !!activePage.value?.children?.length
  && activePage.value.children.every((child) => child.type === 'panel'));

const activeCounts = computed(() => props.pages.map((page) =>
  countActiveFields(page.children || [], props.localModel, form.neutralValues(), !!page.highlightActive)));

// Onglets à réglages mis en évidence (highlightActive) : à l'ouverture d'un autre enregistrement,
// afficher le premier onglet qui porte un réglage actif plutôt que de rester sur l'onglet
// précédent, peut-être vide pour celui-ci. Sans effet sur les autres notebooks.
watch(() => props.localModel?.id, () => {
  if (!props.pages.some((page) => page.highlightActive)) return;
  const first = activeCounts.value.findIndex((count) => count > 0);
  if (first >= 0) activeIndex.value = first;
}, { immediate: true });

const tabUid = `${form.formId}-nb-${useId()}`;

function onTabsKeydown(event: KeyboardEvent) {
  const count = props.pages.length;
  const moves: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1 };
  let next = -1;
  if (event.key in moves) next = (activeIndex.value + moves[event.key] + count) % count;
  else if (event.key === 'Home') next = 0;
  else if (event.key === 'End') next = count - 1;
  if (next < 0) return;
  event.preventDefault();
  activeIndex.value = next;
  nextTick(() => document.getElementById(`${tabUid}-tab-${next}`)?.focus());
}
</script>

<style scoped>
.form-notebook {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.form-notebook-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 12px;
}

.form-notebook-tab {
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  padding: 8px 12px;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-muted);
  cursor: pointer;
  white-space: nowrap;
}

.form-notebook-tab:hover {
  color: var(--color-text);
}

.form-notebook-tab-active {
  color: var(--color-text);
  font-weight: 600;
  /* Teinte du module de l'écran (audit § 5, piste D) ; l'accent dans une fenêtre hors de la zone
     principale. */
  border-bottom-color: var(--hue, var(--color-accent));
}

.form-notebook-tab-count {
  display: inline-block;
  margin-left: 6px;
  min-width: 18px;
  padding: 0 5px;
  border-radius: var(--radius-pill);
  background-color: var(--color-bg-muted);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
  text-align: center;
}

/* Onglet occupé par un panneau de module : la barre d'onglets garde sa marge, la page remplit tout
   l'espace jusqu'en bas (c'est le panneau qui défile, pas la fiche ; suite dans main.css). */
.form-notebook--panel-page {
  align-self: stretch;
  min-height: 0;
}
.form-notebook--panel-page > .form-notebook-tabs {
  margin-bottom: 0;
  padding: 10px 10px 0;
}
.form-notebook--panel-page > .form-notebook-page {
  flex: 1 1 auto;
  min-height: 0;
}
</style>
