// Vue arbre parent/enfant de la liste générique (listConfig.treeBy, architecture.md § 15.AY) :
// activation (bouton « Vue arbre » / « Vue liste ») et nœuds dépliés. Racines, enfants et
// métadonnées de chaque ligne viennent de la source de données (composables/listData.ts) — en
// mémoire, une ligne dont le parent n'est pas dans le jeu filtré devient une racine ; au serveur, les
// enfants d'un nœud se chargent quand on le déplie. Sorti de GenericList.vue (audit d'architecture
// GEN-1, étape 3) sans changement de comportement.
import { computed, ref, type ComputedRef } from 'vue';
import type { ListConfig } from './listTypes';

export interface ListTreeSource {
  listConfig?: ListConfig;
}

export interface ListTreeOptions {
  isGrouped: ComputedRef<boolean>;
  autoExpandLevel: ComputedRef<number>;
  // Appelé avant de déplier ou replier un nœud (envoi des éditions en attente, useInlineEdit.ts).
  beforeToggle: () => void;
}

export function useListTree(props: ListTreeSource, options: ListTreeOptions) {
  const { isGrouped, autoExpandLevel, beforeToggle } = options;

  // Bascule utilisateur "Vue arbre" / "Vue liste" (bouton de la barre d'outils) — treeBy configure
  // la CAPACITÉ, ce booléen l'ACTIVATION effective ; true par défaut (l'intérêt de déclarer treeBy
  // est de voir l'arbre au chargement), réversible sans perdre la config du panneau.
  const treeModeEnabled = ref(true);

  // isGrouped prévaut : si l'utilisateur choisit explicitement un regroupement par valeur via le
  // picker (GenericListGroupByPicker.vue) pendant que treeBy est configuré, le regroupement gagne —
  // jamais les deux rendus en même temps (voir ListConfig.treeBy).
  const isTreeMode = computed(() => !!props.listConfig?.treeBy && treeModeEnabled.value && !isGrouped.value);

  // État de dépli/repli par id de ligne (pas par path comme le regroupement : un id de ligne réelle
  // est déjà une clé stable à travers les reconstructions, contrairement à un groupe). Un clic
  // utilisateur inverse le défaut (autoExpandLevel) pour CE nœud.
  const treeExpandedIds = ref<Set<unknown>>(new Set());

  // Même seuil que le regroupement (autoExpandLevel) — un seul paramètre "profondeur dépliée par
  // défaut" pour les deux modes : les deux ont une notion de niveau 0-based comparable
  // (ListGroupNode.level / TreeMeta.level, racine = 0).
  function isTreeNodeExpanded(id: unknown, level: number): boolean {
    const manuallyToggled = treeExpandedIds.value.has(id);
    const defaultExpanded = level < autoExpandLevel.value;
    return manuallyToggled ? !defaultExpanded : defaultExpanded;
  }

  function toggleTreeNode(id: unknown) {
    // Envoi des éditions AVANT de réorganiser l'arbre, jamais après : déplier/replier change la liste
    // de lignes affichées autour de CETTE ligne (ses enfants apparaissent/disparaissent juste en
    // dessous d'elle), un remaniement de structure de la même famille que le démontage du composant —
    // sur lequel focusout seul n'est déjà pas fiable à 100 %. Un brouillon d'édition en attente sur
    // N'IMPORTE QUELLE ligne affichée ne doit jamais dépendre de l'ordre exact entre ce clic et un
    // éventuel focusout, donc envoi total plutôt que limité à la seule ligne basculée.
    beforeToggle();
    const next = new Set(treeExpandedIds.value);
    if (next.has(id)) next.delete(id); else next.add(id);
    treeExpandedIds.value = next;
  }

  function toggleTreeMode() {
    treeModeEnabled.value = !treeModeEnabled.value;
  }

  return { isTreeMode, isTreeNodeExpanded, toggleTreeNode, toggleTreeMode };
}

export type ListTree = ReturnType<typeof useListTree>;
