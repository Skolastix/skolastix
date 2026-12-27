// Arbre du menu latéral (GET /api/ui/menus) : type d'un nœud, parcours à n'importe quelle profondeur
// et contexte partagé entre NotebooksTree.vue et ses branches récursives (MenuBranch.vue).
//
// Aucune profondeur n'est supposée : une rubrique (`children`) peut contenir des écrans ou d'autres
// rubriques, à tous les niveaux (architecture.md, « Menu latéral récursif »). Le serveur parcourt
// déjà l'arbre récursivement (assemblage des ui.json, validation des ids, filtrage par droits).
import type { InjectionKey, Ref } from 'vue';
import type { Panel } from '../types';
import type { ScreenBadge, StepState } from '../utils/tiles';

export interface NotebookNode {
  id: string;
  title: string;
  icon?: string;
  backgroundColor?: string;
  // Teinte du module, sur une racine du menu : nom de la palette contrôlée (teal, slate, violet,
  // raspberry), voir hueClass.
  borderColor?: string;
  children?: NotebookNode[];
  layout?: 'VERTICAL' | 'HORIZONTAL';
  panels?: Panel[];
  // Feuille "action pure" (pas de navigation) : au lieu de devenir la feuille active et de changer
  // le contenu affiché, un clic déclenche uniquement trigger-action — le contenu déjà à l'écran
  // reste inchangé derrière la popin ouverte par cette action (voir App.vue, onTriggerAction).
  action?: { resourceKey: string; actionId: string };
  // Rubrique guidée (racine) et étape du tableau de bord d'un de ses sous-groupes : pastilles
  // d'état et compteurs (useMenuGuidance, architecture.md § 28.Q).
  guided?: boolean;
  step?: string;
  // Entrée réservée aux écrans d'au moins 640 px (ex. lancer un calcul) : masquée sur téléphone par
  // une seule règle CSS (spec.md, « Tablette et téléphone »).
  wideScreenOnly?: boolean;
  // Page du guide en ligne (et ancre) qui traite cet écran, ouverte par le menu « Aide »
  // (`school-head-guide#52-classes`) ; héritée de la rubrique parente si l'écran n'en a pas.
  guide?: string;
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
