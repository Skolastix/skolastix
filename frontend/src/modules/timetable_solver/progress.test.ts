// Suivi d'un calcul (architecture.md § 26.N) : mise en forme des chiffres de l'écran de calcul.
import { describe, it, expect } from 'vitest';
import { formatDuration, formatGap, progressShares, qualityRows, stopRuleText, type ProgressMetrics } from './progress';

const metrics = (over: Partial<ProgressMetrics> = {}): ProgressMetrics => ({
  to_place: 451, pinned: 10, placed: 388, conflicting: 9, avoided_slots: 22,
  teacher_gap_minutes: 98, student_gap_minutes: 81, ...over,
});

describe('formatGap / formatDuration', () => {
  it('écrit les trous en heures et minutes', () => {
    expect(formatGap(105)).toBe('1 h 45');
    expect(formatGap(40)).toBe('40 min');
    expect(formatGap(120)).toBe('2 h');
    expect(formatGap(65)).toBe('1 h 05');
  });

  it('écrit les durées en secondes, minutes, heures', () => {
    expect(formatDuration(5)).toBe('5 s');
    expect(formatDuration(72)).toBe('1 min 12 s');
    expect(formatDuration(300)).toBe('5 min');
    expect(formatDuration(3900)).toBe('1 h 05 min');
  });
});

describe('progressShares', () => {
  it('sépare placés sans conflit, en conflit et non placés', () => {
    const shares = progressShares(metrics({ to_place: 100, placed: 80, conflicting: 5 }));
    expect(shares).toEqual({ placed: 75, conflicting: 5, unplaced: 20 });
  });

  it('sans cours à placer, une barre vide', () => {
    expect(progressShares(metrics({ to_place: 0, placed: 0, conflicting: 0 }))).toEqual({ placed: 0, conflicting: 0, unplaced: 0 });
  });
});

describe('qualityRows', () => {
  it('placement : valeur actuelle seule, sans les créneaux à éviter', () => {
    const rows = qualityRows(metrics(), metrics({ student_gap_minutes: 0 }), false, false);
    expect(rows.map((r) => [r.label, r.initial, r.current, r.improved])).toEqual([
      ['Trous moyens par élève, par semaine', null, '1 h 21', false],
      ['Trous moyens par enseignant, par semaine', null, '1 h 38', false],
    ]);
  });

  it('optimisation : au départ et maintenant, amélioration signalée', () => {
    const rows = qualityRows(metrics(), metrics({ student_gap_minutes: 112, teacher_gap_minutes: 98, avoided_slots: 37 }), true, true);
    expect(rows.map((r) => [r.initial, r.current, r.improved])).toEqual([
      ['1 h 52', '1 h 21', true],
      ['1 h 38', '1 h 38', false],
      ['37', '22', true],
    ]);
  });

  it('sans profil d\'élèves, pas de ligne par élève', () => {
    expect(qualityRows(metrics({ student_gap_minutes: null }), null, false, false)).toHaveLength(1);
  });
});

describe('stopRuleText', () => {
  it('dit la ou les règles d\'arrêt', () => {
    expect(stopRuleText({ until_feasible: true, unimproved_seconds: null }, false)).toBe('S\'arrête dès que tous les cours sont placés sans conflit.');
    expect(stopRuleText({ until_feasible: false, unimproved_seconds: 60 }, false)).toBe('S\'arrête après 1 min sans amélioration.');
    expect(stopRuleText({ until_feasible: true, unimproved_seconds: 30 }, false)).toContain('30 s sans amélioration');
    expect(stopRuleText({ until_feasible: false, unimproved_seconds: null }, true)).toBeNull();
    expect(stopRuleText(null, false)).toBeNull();
  });
});
