<template>
  <!-- Entrées d'une rubrique du menu latéral, à N'IMPORTE QUELLE profondeur : une sous-rubrique se
       déplie et affiche ses propres entrées par ce même composant (architecture.md, « Menu latéral
       récursif »). Deux présentations : le menu déplié (`tree`) et la fenêtre du menu replié
       (`popup`), où les sous-rubriques sont des intertitres toujours ouverts. -->
  <template v-for="node in nodes" :key="node.id">
    <template v-if="isGroup(node)">
      <template v-if="variant === 'tree'">
        <div
          class="menu-row menu-group"
          :class="{ open: menu.isGroupOpen(node.id), 'is-top': depth === 1 }"
          :style="rowStyle"
          role="button"
          tabindex="0"
          :aria-expanded="menu.isGroupOpen(node.id) ? 'true' : 'false'"
          @click="menu.toggleGroup(node.id)"
          @keydown.enter.prevent="menu.toggleGroup(node.id)"
          @keydown.space.prevent="menu.toggleGroup(node.id)"
        >
          <MenuEntry :node="node" :state="menu.groupStates.value[node.id]" />
          <BaseIcon name="chevron-right" class="menu-chevron" />
        </div>
        <MenuCollapse :open="menu.isGroupOpen(node.id)">
          <MenuBranch :nodes="node.children!" :ancestors="[...ancestors, node]" :depth="depth + 1" variant="tree" />
        </MenuCollapse>
      </template>
      <template v-else>
        <div class="popup-row popup-group" :class="{ 'is-top': depth === 1 }" :style="rowStyle">
          <BaseIcon name="chevron-right" class="popup-chevron" />
          <MenuEntry :node="node" :state="menu.groupStates.value[node.id]" />
        </div>
        <MenuBranch :nodes="node.children!" :ancestors="[...ancestors, node]" :depth="depth + 1" variant="popup" />
      </template>
    </template>
    <a
      v-else
      :class="[variant === 'tree' ? 'menu-row menu-leaf' : 'popup-row popup-leaf', { active: menu.activeLeafId.value === node.id, 'wide-screen-only': node.wideScreenOnly, 'is-top': depth === 1 }]"
      :style="rowStyle"
      :href="menu.leafHref(node, ancestors)"
      tabindex="0"
      @click="menu.onLeafClick($event, node, ancestors)"
      @keydown.enter="menu.selectLeaf(node, ancestors)"
    >
      <MenuEntry :node="node" :badge="menu.leafBadges.value[node.id]" />
    </a>
  </template>
</template>

<script setup lang="ts">
import { computed, inject } from 'vue';
import BaseIcon from './BaseIcon.vue';
import MenuEntry from './MenuEntry.vue';
import MenuCollapse from './MenuCollapse.vue';
import { MENU_TREE_KEY, isGroup, type NotebookNode } from './menuTree';

defineOptions({ name: 'MenuBranch' });

const props = defineProps<{
  nodes: NotebookNode[];
  // Ancêtres des entrées affichées, de la racine du menu à la rubrique qui les contient.
  ancestors: NotebookNode[];
  // 1 pour les entrées d'une racine du menu, puis +1 par sous-rubrique.
  depth: number;
  variant: 'tree' | 'popup';
}>();

const menu = inject(MENU_TREE_KEY)!;

// Retrait selon la profondeur, sans limite : 16 px de plus par niveau dans le menu déplié, 10 px dans
// la fenêtre du menu replié. La puce (point au premier niveau, tiret ensuite) suit le retrait.
const rowStyle = computed(() => {
  const indent = 50 + 16 * (props.depth - 1);
  const bullet = props.depth === 1 ? 25 : indent - 16;
  return {
    '--menu-indent': `${indent}px`,
    '--menu-bullet-left': `${bullet}px`,
    '--menu-icon-left': `${props.depth === 1 ? 21 : bullet - 3}px`,
    '--popup-indent': `${12 + 10 * (props.depth - 1)}px`,
  };
});
</script>

<style scoped>
/* ── Menu déplié ── */
/* Les entrées sont de vrais <a href> (NotebooksTree.vue, leafHref) : pas de soulignement. */
.menu-row { display: flex; align-items: center; gap: 6px; padding: 7px 14px 7px var(--menu-indent); cursor: pointer; color: var(--color-text-secondary); font-size: var(--text-sm); white-space: nowrap; transition: background 0.12s; position: relative; user-select: none; text-decoration: none; }
.menu-row:hover { background: var(--color-hover); color: var(--color-text); }
.menu-leaf.active { color: var(--hue-ink); font-weight: 600; background: var(--hue-subtle); box-shadow: inset 3px 0 0 var(--hue); }
/* Puce d'un écran : point sous une racine, tiret plus bas. */
.menu-leaf::before { content: '–'; position: absolute; left: var(--menu-bullet-left); font-size: var(--text-xs); color: currentColor; opacity: 0.5; }
.menu-row.is-top { padding-top: 8px; padding-bottom: 8px; }
.menu-leaf.is-top::before { content: ''; top: 50%; width: 5px; height: 5px; border-radius: 50%; background: currentColor; transform: translateY(-50%); opacity: 0.4; }
.menu-leaf.active::before { opacity: 1; }
.menu-group.open { color: var(--color-text); font-weight: 600; }
.menu-chevron { width: 14px; height: 14px; stroke: currentColor; flex-shrink: 0; margin-left: auto; transition: transform 0.18s; }
.menu-group.open .menu-chevron { transform: rotate(90deg); }
/* Feuille « action » : l'icône « lancer » de MenuEntry prend la place de la puce. */
.menu-leaf:has(.menu-wizard-icon)::before { display: none; }
.menu-leaf :deep(.menu-wizard-icon) { position: absolute; left: var(--menu-icon-left); }

/* ── Fenêtre du menu replié ── */
.popup-row { display: flex; align-items: center; gap: 8px; padding: 8px 12px 8px var(--popup-indent); color: var(--color-text); font-size: var(--text-sm); white-space: nowrap; text-decoration: none; }
.popup-group { font-weight: 500; cursor: default; gap: 4px; }
.popup-leaf { cursor: pointer; transition: background 0.1s; }
.popup-leaf:hover { background: var(--color-hover); }
.popup-leaf.active { color: var(--color-on-accent-subtle); background: var(--color-accent-subtle); font-weight: 600; }
.popup-leaf::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: currentColor; opacity: 0.4; flex-shrink: 0; }
.popup-leaf.active::before { opacity: 1; }
.popup-leaf:has(.menu-wizard-icon)::before { display: none; }
.popup-leaf :deep(.menu-wizard-icon) { margin: 0 -1px 0 -3px; }
.popup-chevron { --icon-size: 12px; color: var(--color-text-muted); }
/* Sous une sous-rubrique : écrans en plus petit. */
.popup-leaf:not(.is-top) { font-size: var(--text-xs); color: var(--color-text-secondary); }
.popup-leaf:not(.is-top):hover { color: var(--color-text); }

@media (max-width: 639px) {
  .wide-screen-only { display: none !important; }
}
</style>
