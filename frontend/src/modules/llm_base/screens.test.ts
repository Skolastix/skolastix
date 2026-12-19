import { describe, it, expect } from 'vitest';
import { resolveInternalLink, screenIcon, type Screen } from './screens';

const screen = (id: string, component?: string): Screen => ({ id, path: ['root', id], title: id, resources: ['courses'], component });

describe('liens de l\'assistant vers les écrans', () => {
  it('donne à chaque lien l\'icône de ce qu\'il ouvre', () => {
    expect(screenIcon(screen('courses_list_tab', 'GenericList'))).toBe('list');
    expect(screenIcon(screen('courses_list_tab', 'GenericList'), true)).toBe('file-text');
    expect(screenIcon(screen('timetable_viewer', 'TimetableGrid'))).toBe('grid');
    expect(screenIcon(screen('teachers_preferences_tab', 'PreferenceGrid'))).toBe('grid');
    expect(screenIcon(screen('services_by_discipline_mef', 'GenericPivot'))).toBe('bar-chart-2');
    expect(screenIcon(screen('school_form', 'GenericForm'))).toBe('file-text');
    expect(screenIcon(screen('periods', 'PeriodTransitionManager'))).toBe('arrow-right');
  });

  it('signale un lien ouvert sur des enregistrements précis', () => {
    const screens = [screen('courses_list_tab', 'GenericList')];
    expect(resolveInternalLink('klepsydrix:courses_list_tab?id=3,4', screens)?.hasIds).toBe(true);
    expect(resolveInternalLink('klepsydrix:courses_list_tab', screens)?.hasIds).toBe(false);
    expect(resolveInternalLink('klepsydrix:inconnu', screens)).toBeNull();
  });
});
