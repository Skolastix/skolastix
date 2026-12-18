// Formats d'affichage (utils/format.ts) : français inchangé, autres langues au format standard.
import { afterEach, describe, expect, it } from 'vitest';
import { setMessages } from '../i18n';
import { formatDate, formatDateTime, formatDuration, formatMinutes, formatNumber, formatTime } from './format';

describe('formats en français (conventions actuelles de l’application)', () => {
  it('heures', () => {
    expect(formatTime(510)).toBe('08h30');
    expect(formatTime(480, { padHour: false })).toBe('8h00');
    expect(formatTime(null)).toBe('');
  });
  it('durées', () => {
    expect(formatDuration(90)).toBe('1h30');
    expect(formatDuration(120)).toBe('2h');
    expect(formatDuration(120, { showZeroMinutes: true })).toBe('2h00');
    expect(formatDuration(630)).toBe('10h30');
    expect(formatMinutes(45)).toBe('45 min');
  });
  it('dates et nombres', () => {
    expect(formatDate(new Date(2026, 11, 17))).toBe('17/12/2026');
    expect(formatDateTime(new Date(2026, 11, 17, 15, 47))).toBe('17/12/2026 à 15h47');
    expect(formatNumber(1234.5)).toBe('1234.5');
  });
});

describe('formats en anglais (britannique)', () => {
  afterEach(() => setMessages('fr', {}));

  it('suivent les formats standard et le modèle traduit des durées', () => {
    setMessages('en', { '%{h}h': '%{h}h', '%{h}h%{m}': '%{h}h %{m}m', '%{m} min': '%{m} min' });
    expect(formatTime(510)).toBe('08:30');
    expect(formatTime(480, { padHour: false })).toBe('8:00');
    expect(formatDuration(90)).toBe('1h 30m');
    expect(formatDuration(120)).toBe('2h');
    expect(formatDate(new Date(2026, 11, 17))).toBe('17/12/2026');
    expect(formatDateTime(new Date(2026, 11, 17, 15, 47))).toBe('17/12/2026, 15:47');
    expect(formatNumber(1234.5)).toBe('1,234.5');
  });
});
