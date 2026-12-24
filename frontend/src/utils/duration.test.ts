/**
 * Durées proposées (utils/duration.ts) : multiples du pas horaire, jusqu'à la durée maximale d'un
 * cours (8 h) par défaut, ou jusqu'au maximum déclaré par le champ (architecture.md § 33.H : heures
 * hebdomadaires d'accompagnement notifiées).
 */
import { describe, it, expect } from 'vitest';
import { getDurationOptions, MAX_DURATION_MINUTES } from './duration';

describe('getDurationOptions', () => {
  it('s’arrête par défaut à la durée maximale d’un cours', () => {
    const options = getDurationOptions(30);
    expect(options[0].value).toBe(30);
    expect(options[options.length - 1].value).toBe(MAX_DURATION_MINUTES);
  });

  it('va jusqu’au maximum déclaré par le champ', () => {
    const options = getDurationOptions(30, false, 2400);
    expect(options[options.length - 1].value).toBe(2400);
    expect(options.some(o => o.value === 720)).toBe(true);
  });

  it('ajoute « Aucune » en tête sur demande', () => {
    expect(getDurationOptions(60, true, 120).map(o => o.value)).toEqual([0, 60, 120]);
  });
});
