/**
 * Actions qui s'ouvrent d'elles-mêmes tant qu'une ressource est vide (audit d'architecture MOD-2) :
 * déclarées dans ui.json (`action.autoOpenWhenEmpty`), le menu ne connaît plus l'assistant
 * « Grille horaire » par son nom.
 */
import { describe, expect, it } from 'vitest';
import { autoOpenActionNodes, type NotebookNode } from './menuTree';

describe('actions ouvertes d\'office', () => {
  it('trouve les actions déclarées, à toute profondeur et dans l\'ordre du menu', () => {
    const tree: NotebookNode[] = [
      { id: 'settings', title: 'Paramètres', children: [
        { id: 'grid', title: 'Grille horaire', action: { resourceKey: 'wizard_grid_settings', actionId: 'configure_grid', autoOpenWhenEmpty: 'timeslots' } },
        { id: 'plain', title: 'Autre assistant', action: { resourceKey: 'wizard_other', actionId: 'run' } },
        { id: 'deeper', title: 'Rubrique', children: [
          { id: 'second', title: 'Second', action: { resourceKey: 'wizard_b', actionId: 'run', autoOpenWhenEmpty: 'rooms' } },
        ] },
      ] },
      { id: 'teachers', title: 'Enseignants', panels: [] },
    ];
    expect(autoOpenActionNodes(tree).map((node) => node.id)).toEqual(['grid', 'second']);
  });
});
