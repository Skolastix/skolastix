/**
 * Menu latéral récursif (menuTree.ts, MenuBranch.vue) : aucune profondeur n'est supposée. Un arbre à
 * quatre niveaux s'affiche, se déplie et se résout depuis l'URL comme un arbre à deux ou trois.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { defineComponent, h, ref } from 'vue';
import MenuBranch from './MenuBranch.vue';
import { MENU_TREE_KEY, findLocation, firstLeaf, pathIds, type MenuTreeContext, type NotebookNode } from './menuTree';

// Paramètres > Référentiels > Personnels > Corps : quatre niveaux, un écran en tête de rubrique.
const TREE: NotebookNode[] = [
  { id: 'dashboard', title: 'Tableau de bord', panels: [] },
  {
    id: 'settings_root',
    title: 'Paramètres',
    children: [
      { id: 'grid_setting', title: 'Grille horaire', panels: [] },
      {
        id: 'referentiels_root',
        title: 'Référentiels',
        children: [
          { id: 'disciplines_setting', title: 'Disciplines', panels: [] },
          {
            id: 'staff_root',
            title: 'Personnels',
            children: [
              { id: 'corps_setting', title: 'Corps', panels: [] },
              { id: 'ranks_setting', title: 'Grades', panels: [] },
            ],
          },
        ],
      },
    ],
  },
];
const settings = TREE[1];

describe('menuTree', () => {
  it('résout un chemin de quatre ids jusqu\'à l\'écran, avec tous ses ancêtres', () => {
    const location = findLocation(TREE, ['settings_root', 'referentiels_root', 'staff_root', 'ranks_setting'])!;
    expect(location.leaf.title).toBe('Grades');
    expect(location.ancestors.map((node) => node.id)).toEqual(['settings_root', 'referentiels_root', 'staff_root']);
    expect(pathIds(location)).toEqual(['settings_root', 'referentiels_root', 'staff_root', 'ranks_setting']);
  });

  it('mène un chemin qui s\'arrête sur une rubrique à son premier écran, jamais à une page vide', () => {
    expect(pathIds(findLocation(TREE, ['settings_root', 'referentiels_root'])!))
      .toEqual(['settings_root', 'referentiels_root', 'disciplines_setting']);
    expect(pathIds(findLocation(TREE, ['settings_root', 'referentiels_root', 'staff_root'])!))
      .toEqual(['settings_root', 'referentiels_root', 'staff_root', 'corps_setting']);
  });

  it('refuse un chemin dont un id n\'existe pas à son niveau, ou qui continue sous un écran', () => {
    expect(findLocation(TREE, ['settings_root', 'staff_root'])).toBeNull();
    expect(findLocation(TREE, ['dashboard', 'anything'])).toBeNull();
    expect(findLocation(TREE, [])).toBeNull();
  });

  it('trouve le premier écran sous un nœud, à toute profondeur', () => {
    expect(pathIds(firstLeaf(TREE[0]))).toEqual(['dashboard']);
    expect(pathIds(firstLeaf(settings.children![1], [settings]))).toEqual(['settings_root', 'referentiels_root', 'disciplines_setting']);
  });
});

function mountBranch(variant: 'tree' | 'popup', open: string[] = []) {
  const openIds = ref(new Set(open));
  const context: MenuTreeContext = {
    activeLeafId: ref('ranks_setting'),
    groupStates: ref({}),
    leafBadges: ref({}),
    isGroupOpen: (id) => openIds.value.has(id),
    toggleGroup: vi.fn((id: string) => {
      const next = new Set(openIds.value);
      if (next.has(id)) next.delete(id); else next.add(id);
      openIds.value = next;
    }),
    leafHref: (leaf, ancestors) => '/' + pathIds({ leaf, ancestors }).join('/'),
    onLeafClick: vi.fn((event: MouseEvent) => event.preventDefault()),
    selectLeaf: vi.fn(),
  };
  const Host = defineComponent({
    provide: { [MENU_TREE_KEY as symbol]: context },
    render: () => h(MenuBranch, { nodes: settings.children!, ancestors: [settings], depth: 1, variant }),
  });
  return { wrapper: mount(Host), context };
}

describe('MenuBranch', () => {
  it('affiche un écran du quatrième niveau, avec le chemin complet pour lien', () => {
    const { wrapper } = mountBranch('tree', ['referentiels_root', 'staff_root']);
    const grades = wrapper.findAll('a.menu-leaf').find((a) => a.text() === 'Grades')!;
    expect(grades.attributes('href')).toBe('/settings_root/referentiels_root/staff_root/ranks_setting');
    expect(grades.classes()).toContain('active');
  });

  it('déplie une sous-rubrique de n\'importe quel niveau au clic, et la rend inerte repliée', async () => {
    const { wrapper, context } = mountBranch('tree', ['referentiels_root']);
    const staff = wrapper.findAll('.menu-group').find((row) => row.text() === 'Personnels')!;
    expect(staff.attributes('aria-expanded')).toBe('false');
    expect(staff.element.nextElementSibling!.hasAttribute('inert')).toBe(true);
    await staff.trigger('click');
    expect(context.toggleGroup).toHaveBeenCalledWith('staff_root');
    expect(staff.attributes('aria-expanded')).toBe('true');
    expect(staff.element.nextElementSibling!.hasAttribute('inert')).toBe(false);
  });

  it('retire chaque niveau un peu plus que le précédent, sans limite', () => {
    const { wrapper } = mountBranch('tree', ['referentiels_root', 'staff_root']);
    const indent = (title: string) => wrapper.findAll('.menu-row').find((row) => row.text() === title)!
      .attributes('style')!.match(/--menu-indent: (\d+)px/)![1];
    expect(Number(indent('Référentiels'))).toBeLessThan(Number(indent('Personnels')));
    expect(Number(indent('Personnels'))).toBeLessThan(Number(indent('Corps')));
  });

  it('montre tout l\'arbre dans la fenêtre du menu replié, sous-rubriques en intertitres', async () => {
    const { wrapper, context } = mountBranch('popup');
    expect(wrapper.findAll('.popup-group').map((row) => row.text())).toEqual(['Référentiels', 'Personnels']);
    const corps = wrapper.findAll('a.popup-leaf').find((a) => a.text() === 'Corps')!;
    expect(corps.attributes('href')).toBe('/settings_root/referentiels_root/staff_root/corps_setting');
    await corps.trigger('click');
    expect(context.onLeafClick).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ id: 'corps_setting' }),
      [settings, settings.children![1], settings.children![1].children![1]]);
  });
});
