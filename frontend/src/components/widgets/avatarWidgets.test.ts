/**
 * Widgets many2one_avatar et many2many_tags_avatar (registry.ts) : l'avatar est la vignette servie
 * à part, d'après l'empreinte que porte l'option (`photo_128_version`) ; jamais une photo lue dans
 * la liste de choix (audit d'architecture FRONT-7, architecture.md § 15.AR).
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { resolveWidget } from './registry';
import { clearSelectedDatabase, resetTabDatabaseForTests, setSelectedDatabase } from '../../services/dbSession';

vi.mock('../../modules/registry', () => ({ getAppHost: () => ({ openRecordForm: vi.fn(), navigate: vi.fn(), notify: vi.fn() }) }));
vi.mock('../../services/screens', () => ({ loadScreens: vi.fn(async () => []), screenForResource: () => undefined, screenUrl: () => '' }));
vi.mock('../../services/api', () => ({
  fetchGenericList: vi.fn(),
  createGenericItem: vi.fn(),
  apiFetch: vi.fn(async () => ({ ok: true, json: async () => ({ teachers: { read: true, write: true, create: false, unlink: false } }) })),
}));

// Une ancienne ligne qui porterait encore la photo : elle ne doit jamais être affichée telle quelle.
const LEGACY_PHOTO = { filename: 'a.jpg', mime_type: 'image/jpeg', data_base64: 'AAAA' };
const OPTIONS = [
  { value: 1, label: 'DUPONT Jean', rawData: { id: 1, photo_128_version: 'abc123abc123', photo: LEGACY_PHOTO } },
  { value: 2, label: 'MARTIN Léa', rawData: { id: 2, photo_128_version: null } },
];

let w: VueWrapper | null = null;
beforeEach(() => {
  resetTabDatabaseForTests();
  setSelectedDatabase('college');
});
afterEach(() => {
  w?.unmount();
  w = null;
  clearSelectedDatabase();
  resetTabDatabaseForTests();
});

function monter(widget: string, field: Record<string, unknown>, modelValue: unknown) {
  const component = resolveWidget(widget, field, 'form')!.component;
  w = mount(component, { attrs: { field, modelValue }, global: { stubs: { GenericListModal: true } }, attachTo: document.body });
  return w;
}
const sources = () => Array.from(document.body.querySelectorAll('img')).map(img => img.getAttribute('src'));

describe('avatars des relations', () => {
  it('many2one_avatar : la vignette de la valeur et des options, par leur adresse, chargée à la demande', async () => {
    const field = { key: 'tutor_id', label: 'Tuteur', type: 'select', resource: 'teachers', options: OPTIONS };
    monter('many2one_avatar', field, 1);
    await flushPromises();
    expect(sources()).toEqual(['/api/avatar/college/teachers/1/photo?v=abc123abc123']);
    expect(document.body.querySelector('img')!.getAttribute('loading')).toBe('lazy');

    // Liste des choix ouverte : la vignette de l'option qui en a une, les initiales de l'autre.
    await w!.find('input').trigger('focus');
    await w!.find('input').trigger('click');
    await flushPromises();
    expect(sources()).toEqual(['/api/avatar/college/teachers/1/photo?v=abc123abc123', '/api/avatar/college/teachers/1/photo?v=abc123abc123']);
    expect(sources().some(src => src?.startsWith('data:'))).toBe(false);
  });

  it('many2many_tags_avatar : une vignette par étiquette qui a une photo, les initiales sinon', async () => {
    const field = { key: 'teacher_ids', label: 'Enseignants', type: 'multiselect', resource: 'teachers', options: OPTIONS };
    monter('many2many_tags_avatar', field, [1, 2]);
    await flushPromises();
    expect(sources()).toEqual(['/api/avatar/college/teachers/1/photo?v=abc123abc123']);
    expect(document.body.textContent).toContain('ML');
  });
});
