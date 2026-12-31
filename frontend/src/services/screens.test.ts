/**
 * Écran d'une ressource (screenForResource, architecture.md § 33.E) : celui que le ui.json désigne
 * (`defaultFor`), sinon une liste avant un tableau croisé, quel que soit l'ordre du menu.
 */
import { describe, it, expect } from 'vitest';
import { screenForResource, type Screen } from './screens';

const screen = (id: string, resources: string[], component: string, defaultFor?: string[]): Screen => ({
  id, path: [id], title: id, resources, component, defaultFor,
});

const pivot = screen('heures_par_mef', ['services'], 'GenericPivot');
const list = screen('tous_les_services', ['services'], 'GenericList');
const byClass = screen('services_par_classe', ['divisions', 'services'], 'GenericList');

describe('screenForResource', () => {
  it('préfère une liste à un tableau croisé placé avant elle dans le menu', () => {
    expect(screenForResource([pivot, list], 'services')?.id).toBe('tous_les_services');
  });

  it('sans liste, le premier écran qui montre la ressource dans son premier panneau, puis ailleurs', () => {
    expect(screenForResource([byClass, pivot], 'services')?.id).toBe('heures_par_mef');
    expect(screenForResource([byClass], 'services')?.id).toBe('services_par_classe');
    expect(screenForResource([byClass], 'teachers')).toBeUndefined();
  });

  it('l’écran désigné par le ui.json (`defaultFor`) l’emporte sur tout le reste', () => {
    const designated = screen('reference', ['divisions', 'services'], 'GenericList', ['services']);
    expect(screenForResource([list, pivot, designated], 'services')?.id).toBe('reference');
    expect(screenForResource([list, pivot, designated], 'divisions')?.id).toBe('reference');
  });
});
