// Arbre du menu latéral (GET /api/ui/menus) : type d'un nœud, parcours à n'importe quelle profondeur
// et contexte partagé entre NotebooksTree.vue et ses branches récursives (MenuBranch.vue).
//
// Aucune profondeur n'est supposée : une rubrique (`children`) peut contenir des écrans ou d'autres
// rubriques, à tous les niveaux (architecture.md, « Menu latéral récursif »). Le serveur parcourt
// déjà l'arbre récursivement (assemblage des ui.json, validation des ids, filtrage par droits).
import type { InjectionKey, Ref } from 'vue';
import type { Panel } from '../types';
import type { MenuNode } from '../types/ui';
import type { ScreenBadge, StepState } from '../utils/tiles';

/**
 * Nœud du menu tel que `/api/ui/menus` le renvoie : celui du ui.json (`MenuNode`, une seule
 * définition, types/ui.ts — rubrique `children`, écran `panels`, action `action`, teinte
 * `borderColor`, rubrique guidée `guided` et étape `step`, `wideScreenOnly`, page du guide `guide`…),
 * dont les panneaux portent les droits ajoutés par le serveur (`Panel`).
 */
export type NotebookNode = Omit<MenuNode, 'children' | 'panels'> & {
  children?: NotebookNode[];
  panels?: Panel[];
};

/**
 * Feuilles « action » qui demandent à s'ouvrir d'elles-mêmes tant qu'une ressource est vide
 * (`action.autoOpenWhenEmpty`, déclaré dans ui.json — ex. l'assistant « Grille horaire » du module
 * timetable_base tant qu'aucun créneau n'existe), dans l'ordre du menu. Mécanisme déclaratif : le
 * menu ne connaît ni l'assistant ni la ressource (audit d'architecture MOD-2). L'arbre reçu de
 * /api/ui/menus est déjà filtré par droits (filter_menu_for_user) : une action n'y survit que si
 * l'utilisateur a le droit d'ÉCRITURE sur son resourceKey.
 */
export function autoOpenActionNodes(nodes: NotebookNode[], found: NotebookNode[] = []): NotebookNode[] {
  for (const node of nodes) {
    if (node.action?.autoOpenWhenEmpty) found.push(node);
    if (node.children) autoOpenActionNodes(node.children, found);
  }
  return found;
}

/** Une feuille et ses ancêtres, de la racine du menu à son parent direct. */
export interface MenuLocation {
  leaf: NotebookNode;
  ancestors: NotebookNode[];
}

/** Rubrique : un nœud qui a des enfants (le serveur retire toute rubrique restée vide). */
export function isGroup(node: NotebookNode): boolean {
  return !!node.children && node.children.length > 0;
}

/** Chemin d'ids racine → feuille, celui de l'URL (architecture.md, « URLs profondes »). */
export function pathIds(location: MenuLocation): string[] {
  return [...location.ancestors, location.leaf].map((node) => node.id);
}

/** Premier écran sous un nœud : lui-même s'il n'est pas une rubrique, sinon le premier de son premier enfant. */
export function firstLeaf(node: NotebookNode, ancestors: NotebookNode[] = []): MenuLocation {
  let leaf = node;
  const path = [...ancestors];
  while (isGroup(leaf)) {
    path.push(leaf);
    leaf = leaf.children![0];
  }
  return { leaf, ancestors: path };
}

/**
 * Résout un chemin d'ids (ex. ['settings_root', 'referentiels_root', 'ref_teaching_root', 'disciplines_setting']) dans
 * l'arbre. Un chemin qui s'arrête sur une rubrique mène à son premier écran : une rubrique n'a pas de
 * contenu propre. `null` si un id du chemin n'existe pas à son niveau.
 */
export function findLocation(roots: NotebookNode[], path: string[]): MenuLocation | null {
  if (!path || path.length === 0) return null;
  let siblings = roots;
  const ancestors: NotebookNode[] = [];
  let node: NotebookNode | undefined;
  for (const [index, id] of path.entries()) {
    node = siblings.find((candidate) => candidate.id === id);
    if (!node) return null;
    if (index < path.length - 1) {
      ancestors.push(node);
      siblings = node.children || [];
    }
  }
  return firstLeaf(node!, ancestors);
}

/** Contexte fourni par NotebooksTree.vue à chaque branche du menu, quelle que soit sa profondeur. */
export interface MenuTreeContext {
  activeLeafId: Ref<string>;
  groupStates: Ref<Record<string, StepState>>;
  leafBadges: Ref<Record<string, ScreenBadge>>;
  isGroupOpen: (id: string) => boolean;
  toggleGroup: (id: string) => void;
  leafHref: (leaf: NotebookNode, ancestors: NotebookNode[]) => string | undefined;
  onLeafClick: (event: MouseEvent, leaf: NotebookNode, ancestors: NotebookNode[]) => void;
  selectLeaf: (leaf: NotebookNode, ancestors: NotebookNode[]) => void;
}

export const MENU_TREE_KEY: InjectionKey<MenuTreeContext> = Symbol('menuTree');
