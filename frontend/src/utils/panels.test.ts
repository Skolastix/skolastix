import { describe, expect, it } from 'vitest';
import { flattenPanels, isPanelContainer } from './panels';
import type { PanelConfig } from '../types/ui';

describe('flattenPanels', () => {
  it('remplace chaque conteneur par ses panneaux, dans l\'ordre, à toute profondeur', () => {
    const panels: PanelConfig[] = [
      { id: 'top', layout: 'VERTICAL', panels: [
        { id: 'list', component: 'GenericList' },
        { id: 'inner', panels: [{ id: 'form', component: 'GenericForm' }] },
      ] },
      { id: 'detail', component: 'GenericList', role: 'detail' },
    ];
    expect(flattenPanels(panels).map((p) => p.id)).toEqual(['list', 'form', 'detail']);
  });

  it('laisse tel quel un écran sans conteneur, et supporte une liste absente', () => {
    const panels = [{ id: 'a', component: 'GenericList' }, { id: 'b', component: 'GenericForm' }];
    expect(flattenPanels(panels)).toEqual(panels);
    expect(flattenPanels(undefined)).toEqual([]);
  });

  it('reconnaît un conteneur à ses panneaux', () => {
    expect(isPanelContainer({ panels: [] })).toBe(true);
    expect(isPanelContainer({ id: 'x', component: 'GenericList' })).toBe(false);
  });
});
