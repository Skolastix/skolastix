<template>
  <thead ref="theadRef">
    <!-- En-tête(s) : une ligne par profondeur de sur-en-tête (voir listConfig.columnGroups /
         headerRows) — une seule ligne quand aucun groupe n'est déclaré. Chaque ligne colle sous les
         précédentes au défilement (`--header-row-top`, hauteurs mesurées) : à `top: 0` toutes, la
         ligne des libellés recouvrait celle des sur-en-têtes. -->
    <tr
      v-for="(row, rowIdx) in headerRows"
      :key="'header-row-' + rowIdx"
      class="header-tr"
      :style="{ '--header-row-top': (rowTops[rowIdx] || 0) + 'px' }"
    >
      <template v-for="cell in row" :key="cell.kind === 'group' ? cell.key : cell.kind === 'column' ? 'col-' + cell.column.key : cell.kind">
        <!-- Case à cocher de sélection groupée (toujours ligne 0, étirée sur toute la hauteur de l'en-tête) -->
        <th
          v-if="cell.kind === 'checkbox'"
          class="header-th checkbox-th"
          :class="{ 'column-frozen': frozenColumnCount > 0 }"
          :rowspan="cell.rowspan"
          :style="{ width: '40px', textAlign: 'center', padding: '8px 4px', ...(frozenColumnCount > 0 ? { position: 'sticky', left: '0px' } : {}) }"
        >
          <input
            type="checkbox"
            :checked="allSelected"
            :aria-label="$gettext('Tout sélectionner')"
            :ref="(el) => { selectAllCheckbox = el as HTMLInputElement | null }"
            @change="emit('toggle-select-all', ($event.target as HTMLInputElement).checked)"
          />
        </th>

        <!-- Colonne dépli/repli de la vue arbre (voir listConfig.treeBy) — purement visuelle,
             pas d'interaction en en-tête, symétrique de la colonne case-à-cocher. -->
        <th
          v-else-if="cell.kind === 'tree-toggle'"
          class="header-th"
          :rowspan="cell.rowspan"
          :style="{ width: '28px' }"
        ></th>

        <!-- Cellule de sur-en-tête (regroupement thématique, non interactive) -->
        <th v-else-if="cell.kind === 'group'" class="header-th header-group-th" :colspan="cell.colspan">
          <span class="th-label">{{ cell.label }}</span>
        </th>

        <!-- Cellule de colonne réelle : tri, redimension, glisser-déposer (désactivé si
             columnGroupsActive), positionnée à la ligne correspondant à la profondeur de son
             chemin de groupe et étirée jusqu'en bas via rowspan -->
        <th
          v-else-if="cell.kind === 'column'"
          :style="{ width: cell.column.width ? cell.column.width + 'px' : 'auto', ...(frozenLeftStyle(cell.index) || {}) }"
          class="header-th"
          :class="{ 'column-frozen': frozenLeftStyle(cell.index), 'column-frozen-last': isLastFrozenColumn(cell.index), 'is-numeric': isNumericColumn(cell.column.key), 'is-sorted': sortBy === cell.column.key }"
          :rowspan="cell.rowspan"
          :aria-sort="sortBy === cell.column.key ? (sortDesc ? 'descending' : 'ascending') : undefined"
          :draggable="!columnGroupsActive"
          @dragstart="emit('drag-start', $event, cell.index)"
          @dragover.prevent="emit('drag-over', $event)"
          @drop="emit('drop', cell.index)"
        >
          <!-- Tri (sauf si isColumnSortable renvoie false — voir FieldDef.sortable /
               ColumnConfig.sortable) : un vrai <button> pour le clavier et les lecteurs
               d'écran (audit RGAA § 2.2), annoncé « Nom, bouton, tri croissant » grâce à
               l'aria-sort du <th>. La souris passe par le <div> qui l'entoure (même
               toggleSort, qu'Entrée/Espace sur le bouton atteignent aussi par remontée du
               clic) : le bouton est en pointer-events: none, car Firefox ne démarre jamais un
               glisser-déposer depuis un <button> — le réordonnancement des colonnes au
               glisser (draggable du <th>) y serait sinon impossible depuis le libellé. -->
          <div
            class="th-content"
            :class="{ 'th-content-not-sortable': !isColumnSortable(cell.column.key) }"
            @click="emit('sort', cell.column.key)"
          >
            <component
              :is="isColumnSortable(cell.column.key) ? 'button' : 'span'"
              :type="isColumnSortable(cell.column.key) ? 'button' : undefined"
              class="th-sort-btn"
            >
              <span class="th-label">{{ cell.column.label }}</span>
              <span v-if="cell.column.help" class="help-tooltip-wrapper" @click.stop>
                <span class="help-icon" aria-hidden="true">?</span>
                <span class="help-tooltip tooltip-bottom" v-html="renderMarkdown(cell.column.help)"></span>
              </span>
              <!-- Flèche de tri : pleine sur la colonne triée ; sur une autre colonne triable,
                   au survol seulement (indice du clic possible), sans réserver sa place (la largeur
                   de la colonne, elle, prévoit déjà cette marge — voir
                   composables/screenFields.ts::buildColumnsConfig). -->
              <span class="sort-indicator" v-if="sortBy === cell.column.key">
                <BaseIcon :name="sortDesc ? 'arrow-down' : 'arrow-up'" />
              </span>
              <span class="sort-indicator sort-hint" v-else-if="isColumnSortable(cell.column.key)" aria-hidden="true">
                <BaseIcon name="arrow-up" />
              </span>
            </component>
            <!-- Entonnoir (architecture.md § 15.AO) : au survol de l'en-tête, ou au focus du
                 clavier, sans réserver sa place le reste du temps. Ouvre « Filtre personnalisé »
                 avec une condition sur cette colonne, en ET à la fin, curseur dans la valeur.
                 Le clic s'arrête ici : il ne trie pas la colonne. -->
            <button
              v-if="isColumnFilterable(cell.column.key)"
              type="button"
              class="th-filter-btn"
              :title="$gettext('Filtrer sur « %{label} »', { label: cell.column.label })"
              :aria-label="$gettext('Filtrer sur « %{label} »', { label: cell.column.label })"
              draggable="false"
              @click.stop="emit('filter', cell.column.key)"
              @mousedown.stop
            >
              <BaseIcon name="filter" />
            </button>
          </div>

          <!-- Poignée de redimensionnement manuel -->
          <div
            class="resize-handle"
            @mousedown.stop.prevent="emit('resize-start', $event, cell.column.key)"
          ></div>
        </th>

        <!-- Colonne Actions / sélecteur de colonnes (toujours ligne 0, étirée sur toute la
             hauteur de l'en-tête) -->
        <th v-else-if="cell.kind === 'actions'" class="header-th actions-th" :rowspan="cell.rowspan">
          <div class="actions-header-wrapper" style="justify-content: center;">
            <div class="column-selector-wrapper" :ref="(el) => { dropdownRef = el as HTMLElement | null }">
              <button
                type="button"
                class="btn-icon-only-flat"
                :title="$gettext('Gérer les colonnes')"
                :aria-label="$gettext('Gérer les colonnes')"
                :aria-expanded="showDropdown ? 'true' : 'false'"
                @click.stop="showDropdown = !showDropdown"
              >
                <svg xmlns="http://www.w3.org/2000/svg" class="icon-columns-settings" fill="none" viewBox="0 0 24 24" stroke="currentColor" width="16" height="16" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
                </svg>
              </button>

              <!-- Téléporté et positionné par Floating UI (voir architecture.md § 15.K) : resté
                   dans la table, il était coupé par la zone défilante qui l'entoure. Prend la
                   hauteur de son contenu, l'ascenseur n'apparaît que si la fenêtre est trop
                   basse (fitViewportHeight). Ref par fonction, comme dropdownRef : posé dans le
                   v-for de l'en-tête, un ref par nom y deviendrait un tableau. -->
              <Teleport to="body">
              <div v-if="showDropdown" class="column-dropdown glass-morphism" :style="columnDropdownStyle" :ref="(el) => { columnDropdownRef = el as HTMLElement | null }">
                <div class="dropdown-header">{{ $gettext('Affichage des colonnes') }}</div>
                <div class="dropdown-list">
                  <label v-for="col in allColumns" :key="col.key" class="dropdown-item">
                    <input
                      type="checkbox"
                      :checked="col.visible"
                      @change="emit('toggle-column', col.key)"
                    />
                    <span>{{ col.label }}</span>
                  </label>
                </div>
              </div>
              </Teleport>
            </div>
          </div>
        </th>
      </template>
    </tr>
  </thead>
</template>

<script setup lang="ts">
// En-tête de la liste générique (architecture.md § 15.AY) : sur-en-têtes, tri, entonnoir de filtre,
// redimensionnement et réordonnancement des colonnes, case « tout sélectionner » de la page,
// sélecteur de colonnes. Affichage seul, l'état vit dans GenericList.vue et ses composables.
// Sorti de GenericList.vue (audit d'architecture GEN-1, étape 3).
import { $gettext } from '../../i18n';
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import { renderMarkdown } from '../../utils/markdown';
import { useFloatingDropdown } from '../../composables/useFloatingDropdown';
import type { FrozenStyle } from './useListColumns';
import type { ListColumn } from './listTypes';

const props = defineProps<{
  // Colonnes affichées, et toutes les colonnes (sélecteur de colonnes).
  columns: ListColumn[];
  allColumns: ListColumn[];
  columnGroups?: Record<string, string[]>;
  columnGroupsActive: boolean;
  multiSelect: boolean;
  treeMode: boolean;
  allSelected: boolean;
  someSelected: boolean;
  frozenColumnCount: number;
  frozenLeftStyle: (index: number) => FrozenStyle | undefined;
  isLastFrozenColumn: (index: number) => boolean;
  sortBy: string | null;
  sortDesc: boolean;
  isColumnSortable: (key: string) => boolean;
  isColumnFilterable: (key: string) => boolean;
  isNumericColumn: (key: string) => boolean;
}>();

const emit = defineEmits<{
  (e: 'toggle-select-all', checked: boolean): void;
  (e: 'sort', key: string): void;
  (e: 'filter', key: string): void;
  (e: 'resize-start', event: MouseEvent, key: string): void;
  (e: 'drag-start', event: DragEvent, index: number): void;
  (e: 'drag-over', event: DragEvent): void;
  (e: 'drop', index: number): void;
  (e: 'toggle-column', key: string): void;
}>();

interface HeaderGroupCell { kind: 'group'; key: string; label: string; colspan: number; }
interface HeaderColumnCell { kind: 'column'; column: ListColumn; index: number; rowspan: number; }
interface HeaderCheckboxCell { kind: 'checkbox'; rowspan: number; }
interface HeaderTreeToggleCell { kind: 'tree-toggle'; rowspan: number; }
interface HeaderActionsCell { kind: 'actions'; rowspan: number; }
type HeaderCell = HeaderGroupCell | HeaderColumnCell | HeaderCheckboxCell | HeaderTreeToggleCell | HeaderActionsCell;

// Profondeur max des chemins de groupe parmi les colonnes VISIBLES (0 sans sur-en-tête, ou si aucune
// colonne visible n'a de chemin déclaré) — nombre de lignes de sur-en-tête au-dessus de la ligne
// d'en-tête profonde.
const maxGroupDepth = computed(() => {
  if (!props.columnGroupsActive) return 0;
  let max = 0;
  for (const col of props.columns) {
    const path = props.columnGroups?.[col.key] || [];
    if (path.length > max) max = path.length;
  }
  return max;
});

// Matrice des lignes d'en-tête (une ligne par profondeur 0..maxGroupDepth). Une cellule HTML avec
// rowspan doit démarrer sur la PREMIÈRE ligne qu'elle occupe (un rowspan ne s'étend que vers le
// bas) : une colonne dont le chemin de groupe est plus court que maxGroupDepth (ou absent) place
// donc sa cellule interactive réelle (tri, redimension, glisser-déposer) à la ligne correspondant
// à la profondeur de son chemin, étirée jusqu'en bas via rowspan — pas systématiquement sur la
// dernière ligne. Les cellules 'group' regroupent les colonnes visibles consécutives partageant le
// même préfixe de chemin à ce niveau ; leur colspan se recalcule automatiquement au masquage d'une
// colonne.
const headerRows = computed<HeaderCell[][]>(() => {
  const depth = maxGroupDepth.value;
  const rows: HeaderCell[][] = Array.from({ length: depth + 1 }, () => []);
  const pathOf = (key: string) => props.columnGroups?.[key] || [];

  function processSegment(seg: { col: ListColumn; index: number }[], level: number) {
    let i = 0;
    while (i < seg.length) {
      const path = pathOf(seg[i].col.key);
      if (level < path.length) {
        const label = path[level];
        const members: typeof seg = [];
        let j = i;
        while (j < seg.length) {
          const p2 = pathOf(seg[j].col.key);
          if (level < p2.length && p2[level] === label) {
            members.push(seg[j]);
            j++;
          } else {
            break;
          }
        }
        rows[level].push({ kind: 'group', key: `g-${level}-${members[0].index}`, label, colspan: members.length });
        processSegment(members, level + 1);
        i = j;
      } else {
        rows[level].push({ kind: 'column', column: seg[i].col, index: seg[i].index, rowspan: depth - level + 1 });
        i++;
      }
    }
  }

  processSegment(props.columns.map((col, index) => ({ col, index })), 0);

  if (props.treeMode) rows[0].unshift({ kind: 'tree-toggle', rowspan: depth + 1 });
  if (props.multiSelect) rows[0].unshift({ kind: 'checkbox', rowspan: depth + 1 });
  rows[0].push({ kind: 'actions', rowspan: depth + 1 });
  return rows;
});

// Case « tout sélectionner » indéterminée quand une partie seulement de la page est cochée.
const selectAllCheckbox = ref<HTMLInputElement | null>(null);
watch(() => props.someSelected, (value) => {
  if (selectAllCheckbox.value) selectAllCheckbox.value.indeterminate = value;
});

// Sélecteur de colonnes
const showDropdown = ref(false);
const dropdownRef = ref<HTMLElement | null>(null);
const columnDropdownRef = ref<HTMLElement | null>(null);
const { dropdownStyle: columnDropdownStyle } = useFloatingDropdown(dropdownRef, columnDropdownRef, showDropdown, {
  placement: 'bottom-end',
  matchAnchorWidth: false,
  fitViewportHeight: true,
});

// Clic à l'extérieur pour fermer le sélecteur
function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  // Le menu est téléporté hors de dropdownRef : un clic DANS le menu n'est pas un clic extérieur.
  if (dropdownRef.value && !dropdownRef.value.contains(target) && !columnDropdownRef.value?.contains(target)) {
    showDropdown.value = false;
  }
}

onMounted(() => document.addEventListener('mousedown', handleClickOutside));
onUnmounted(() => document.removeEventListener('mousedown', handleClickOutside));

// Décalage de chaque ligne d'en-tête collante : la somme des hauteurs des lignes au-dessus.
const theadRef = ref<HTMLElement | null>(null);
const rowTops = ref<number[]>([]);
function measureRowTops() {
  const rows = Array.from(theadRef.value?.querySelectorAll(':scope > tr') || []) as HTMLElement[];
  let top = 0;
  const tops = rows.map((row) => { const current = top; top += row.getBoundingClientRect().height; return current; });
  if (tops.join() !== rowTops.value.join()) rowTops.value = tops;
}
let headerObserver: ResizeObserver | null = null;
onMounted(() => {
  measureRowTops();
  if (typeof ResizeObserver !== 'undefined' && theadRef.value) {
    headerObserver = new ResizeObserver(() => measureRowTops());
    headerObserver.observe(theadRef.value);
  }
});
onUnmounted(() => headerObserver?.disconnect());
</script>

<style scoped>
.header-tr {
  background-color: var(--color-surface);
}

.header-th {
  /* position: sticky établit déjà un bloc de confinement pour les descendants absolus (comme
     position: relative, voir .resize-handle plus bas) — pas besoin des deux. Une redéclaration
     `position: relative` écrasait jadis silencieusement le sticky : la ligne d'en-tête entière
     défilait avec le corps du tableau. */
  position: sticky;
  top: var(--header-row-top, 0px);
  /* En-tête blanc comme la carte, libellés à l'encre du module (audit § 5, piste D) : sarcelle
     foncé dans Klepsydrix ; texte secondaire hors de la zone principale (fenêtre). */
  background-color: var(--color-surface);
  z-index: 10;
  color: var(--hue-ink, var(--color-text-secondary));
  font-size: var(--text-xs);
  font-weight: 700;
  padding: 9px 10px;
  user-select: none;
  /* box-shadow inset plutôt que border-right/border-bottom : sous border-collapse, une cellule à
     rowspan et une cellule à colspan voisines ne partagent pas le même "segment" de bordure au sens
     de l'algorithme de fusion des bordures — deux cellules déclarant pourtant la MÊME couleur peuvent
     alors se peindre avec un gris légèrement différent. Un box-shadow inset est peint par chaque
     cellule indépendamment, sans fusion ni conflit avec ses voisines. Un seul filet, en bas : plus de
     filets verticaux entre colonnes (la liste ne doit pas ressembler à un tableur ; la poignée de
     redimensionnement apparaît au survol). */
  box-shadow: inset 0 -1px 0 0 var(--color-border-strong);
}

.table-wrapper.is-scrolled .header-th {
  box-shadow: inset 0 -1px 0 0 var(--color-border-strong), var(--shadow-sm);
}

.header-th:hover {
  z-index: 100;
}

/* Cellule de sur-en-tête (voir listConfig.columnGroups) : non interactive, pas de hover/cursor. */
.header-group-th {
  text-align: center;
  cursor: default;
  user-select: none;
}

.th-content {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 6px;
  cursor: pointer;
  transition: color var(--transition-fast);
}

.th-content:hover {
  color: var(--color-text);
}

/* Bouton de tri (voir le template) : aucun habillage de bouton, toute la largeur de l'en-tête.
   pointer-events: none — la souris passe par .th-content, voir le commentaire du template ; la
   bulle d'aide, elle, doit continuer de réagir au survol. */
.th-sort-btn {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 6px;
  /* Largeur de son contenu : l'entonnoir de filtre se place juste après le libellé (le clic sur le
     reste de l'en-tête trie toujours, il passe par .th-content). */
  flex: 0 1 auto;
  min-width: 0;
  padding: 0;
  border: none;
  background: none;
  color: inherit;
  font: inherit;
  pointer-events: none;
}

.th-sort-btn .help-tooltip-wrapper {
  pointer-events: auto;
}

/* Colonne non triable (voir isColumnSortable) : le clic ne fait rien, l'en-tête ne doit donc pas se
   présenter comme cliquable. */
.th-content-not-sortable {
  cursor: default;
}

.th-content-not-sortable:hover {
  color: inherit;
}

.th-label {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sort-indicator {
  color: var(--color-accent);
  font-size: var(--text-xs);
}

.resize-handle {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 5px;
  cursor: col-resize;
  background-color: transparent;
  transition: background-color var(--transition-fast);
}

.resize-handle:hover {
  background-color: var(--color-accent);
}

/* Colonne numérique : libellé calé à droite, comme ses valeurs. */
.header-th.is-numeric .th-content,
.header-th.is-numeric .th-sort-btn {
  justify-content: flex-end;
}

/* Frontière entre colonnes : visible au survol de l'en-tête seulement, là où l'on redimensionne. */
.header-th:hover .resize-handle {
  background-color: var(--color-border-strong);
}

/* Entonnoir de filtre (voir le template) : masqué sans réserver sa place, comme la flèche de tri ;
   visible au survol de l'en-tête ou quand le focus du clavier y est. */
.th-filter-btn {
  --icon-size: 13px;
  display: none;
  flex: none;
  place-items: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
  border: none;
  border-radius: var(--radius-control);
  background: none;
  color: var(--color-text-muted);
  cursor: pointer;
}
.header-th:hover .th-filter-btn,
.header-th:focus-within .th-filter-btn {
  display: inline-grid;
}
.th-filter-btn:hover,
.th-filter-btn:focus-visible {
  color: var(--color-accent);
  background-color: var(--color-bg-subtle);
}

.sort-indicator.sort-hint {
  display: none;
  color: var(--color-text-muted);
}
.th-content:hover .sort-indicator.sort-hint {
  display: inline-flex;
}

.actions-th {
  width: 40px !important;
  min-width: 40px !important;
  max-width: 40px !important;
  padding: 8px 4px !important;
  text-align: center;
  position: sticky;
  right: 0;
  background-color: var(--color-surface);
  z-index: 11;
  border-left: 1px solid var(--color-border);
}

/* Colonnes figées à gauche (voir listConfig.frozenColumns) — même mécanisme sticky que la colonne
   Actions (déjà figée à droite), mais côté gauche ; le positionnement (left) est posé en inline via
   frozenLeftStyle. */
.header-th.column-frozen {
  z-index: 11;
}

/* Ligne de démarcation sur la dernière colonne figée (comme le "mur" entre volets figés/non figés
   d'un tableur). .header-th porte déjà sa bordure via box-shadow : les deux sont combinées ici dans
   une seule déclaration, sinon l'une écraserait l'autre. */
.header-th.column-frozen-last {
  box-shadow: inset -1px -1px 0 0 var(--color-border-strong);
}

/* Sélecteur de colonnes */
.actions-header-wrapper {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
}

.btn-icon-only-flat {
  background: transparent;
  border: none;
  cursor: pointer;
  color: var(--color-text-muted);
  padding: 4px;
  border-radius: var(--radius-control);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--transition-fast);
}

.btn-icon-only-flat:hover {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
}

.column-selector-wrapper {
  position: relative;
}

.column-dropdown {
  /* position/top/left/max-height posés par useFloatingDropdown (voir columnDropdownStyle). */
  width: 220px;
  box-sizing: border-box;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-lg);
  /* Même niveau que les autres menus téléportés (DropdownMenuButton.vue). */
  z-index: 1000;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  animation: fadeIn var(--transition-fast);
}

.dropdown-header {
  font-size: var(--text-xs);
  font-weight: 700;
  text-transform: uppercase;
  color: var(--color-text-muted);
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--color-border);
  padding-bottom: 6px;
}

.dropdown-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  /* La liste prend la hauteur de toutes ses lignes, et défile seulement quand le menu atteint la
     hauteur disponible dans la fenêtre (max-height posé par useFloatingDropdown, fitViewportHeight). */
  min-height: 0;
  overflow-y: auto;
}

.dropdown-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--color-text);
  cursor: pointer;
  padding: 4px;
  border-radius: var(--radius-control);
  transition: background-color var(--transition-fast);
}

.dropdown-item:hover {
  background-color: var(--color-bg-subtle);
}

.dropdown-item input[type="checkbox"] {
  accent-color: var(--color-accent);
  width: 15px;
  height: 15px;
}

.glass-morphism {
  background: var(--color-surface);
  backdrop-filter: blur(12px);
}

/* Bulle d'aide (tooltip help) */
.help-tooltip-wrapper {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-left: 4px;
  cursor: help;
}

.help-icon {
  color: var(--color-accent);
  background: var(--color-accent-subtle);
  border-radius: 50%;
  width: 14px;
  height: 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-style: normal;
  font-size: var(--text-xs);
  font-weight: bold;
  transition: all var(--transition-fast);
}

.help-icon:hover {
  background: var(--color-accent-subtle-hover);
  transform: scale(1.1);
}

.help-tooltip {
  visibility: hidden;
  opacity: 0;
  width: 250px;
  background-color: var(--color-bg-subtle);
  color: var(--color-text);
  text-align: left;
  border-radius: var(--radius-container);
  padding: 10px 12px;
  position: absolute;
  z-index: 1000;
  bottom: 125%; /* Position the tooltip above the text */
  left: 50%;
  transform: translateX(-50%);
  box-shadow: var(--shadow-lg);
  border: 1px solid var(--color-border);
  font-size: var(--text-xs);
  font-weight: normal;
  line-height: 1.5;
  pointer-events: none;
  transition: opacity 0.2s ease, visibility 0.2s ease;
  white-space: normal;
}

/* Tooltip arrow */
.help-tooltip::after {
  content: "";
  position: absolute;
  top: 100%; /* At the bottom of the tooltip */
  left: 50%;
  margin-left: -5px;
  border-width: 5px;
  border-style: solid;
  border-color: var(--color-bg-subtle) transparent transparent transparent;
}

.help-tooltip-wrapper:hover .help-tooltip {
  visibility: visible;
  opacity: 1;
}

/* Mise en forme du Markdown de l'aide : ce HTML est injecté par v-html, les styles limités au
   composant ne l'atteignent qu'à travers :deep() (sans lui, ces règles restaient sans effet). */
.help-tooltip :deep(strong) {
  font-weight: bold;
  color: var(--color-text);
}

.help-tooltip :deep(em) {
  font-style: italic;
}

.help-tooltip :deep(code) {
  background-color: var(--color-bg-muted);
  color: var(--color-accent);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.help-tooltip :deep(ul) {
  margin: 6px 0 0 0;
  padding-left: 16px;
  list-style-type: disc;
}

.help-tooltip :deep(li) {
  margin-bottom: 4px;
}

/* Positionnement vers le bas pour éviter la troncature par le bord supérieur du conteneur */
.help-tooltip.tooltip-bottom {
  bottom: auto;
  top: 125%;
}

.help-tooltip.tooltip-bottom::after {
  bottom: 100%;
  top: auto;
  border-color: transparent transparent var(--color-bg-subtle) transparent;
}

/* Icônes du jeu commun (BaseIcon, R5) */
.sort-indicator { --icon-size: 12px; display: inline-flex; color: var(--hue, var(--color-accent)); }
</style>
