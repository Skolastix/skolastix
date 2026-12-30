/**
 * Pas du champ générique « durée » (audit d'architecture MOD-2) : fourni par un module (branchement
 * `durationStep`), sinon 30 minutes — le socle ne lit plus le réglage de la grille horaire.
 */
import { afterEach, describe, expect, it } from 'vitest';
import { activateModules, resetModuleRegistry, setAppHost, type AppHost } from '../modules/registry';
import { DEFAULT_DURATION_STEP_MINUTES, useDurationStep } from './useDurationStep';

afterEach(() => resetModuleRegistry());

describe('pas des durées', () => {
  it('30 minutes sans module, puis le pas du module dès son activation', async () => {
    const step = useDurationStep();
    expect(step.value).toBe(DEFAULT_DURATION_STEP_MINUTES);
    setAppHost({} as AppHost);
    await activateModules(['grid'], { './grid/index.ts': async () => ({ default: { setup: () => ({ durationStep: () => 15 }) } }) });
    expect(step.value).toBe(15);
  });

  it('un pas pas encore connu (null) ou invalide laisse le défaut', async () => {
    setAppHost({} as AppHost);
    await activateModules(['grid'], { './grid/index.ts': async () => ({ default: { setup: () => ({ durationStep: () => null }) } }) });
    expect(useDurationStep().value).toBe(DEFAULT_DURATION_STEP_MINUTES);
  });
});
