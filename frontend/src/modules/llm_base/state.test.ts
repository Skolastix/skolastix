import { describe, it, expect, beforeEach } from 'vitest';
import { nextTick } from 'vue';
import { appendTrace, assistant, bindStorage, clearConversation, mergeTrace, pushEntry } from './state';

describe('conversation de l\'assistant (sessionStorage)', () => {
  beforeEach(() => {
    sessionStorage.clear();
    assistant.storageKey = '';
    clearConversation();
  });

  it('restaure la conversation de la base et du compte', async () => {
    sessionStorage.setItem('k', JSON.stringify({ entries: [{ kind: 'user', text: 'Bonjour' }], history: [{ role: 'user', content: 'Bonjour' }] }));
    bindStorage('k');
    expect(assistant.entries.map((e) => e.text)).toEqual(['Bonjour']);
    pushEntry('assistant', 'Salut');
    await nextTick();
    expect(JSON.parse(sessionStorage.getItem('k')!).entries).toHaveLength(2);
  });

  it('garde une question posée avant que l\'identité soit connue', async () => {
    sessionStorage.setItem('k', JSON.stringify({ entries: [{ kind: 'user', text: 'ancienne' }], history: [] }));
    pushEntry('user', 'nouvelle');
    assistant.history.push({ role: 'user', content: 'nouvelle' });
    bindStorage('k');
    expect(assistant.entries.map((e) => e.text)).toEqual(['nouvelle']);
    expect(assistant.history).toHaveLength(1);
    expect(JSON.parse(sessionStorage.getItem('k')!).entries[0].text).toBe('nouvelle');
  });

  it('regroupe les traces d\'une question sur une ligne, sans répéter le verbe', () => {
    pushEntry('user', 'Quels cours ne sont pas placés ?');
    appendTrace('Lu : cours de 6eB (28)');
    appendTrace('Lu : matières (12)');
    appendTrace('Calculé : TRMD (9 disciplines)');
    expect(assistant.entries.map((e) => [e.kind, e.text])).toEqual([
      ['user', 'Quels cours ne sont pas placés ?'],
      ['trace', 'Lu : cours de 6eB (28) · matières (12) · Calculé : TRMD (9 disciplines)'],
    ]);
    pushEntry('assistant', 'Quatre cours.');
    appendTrace('Lu : salles (3)');
    expect(assistant.entries).toHaveLength(4);
    expect(mergeTrace('emploi du temps', 'Lu : salles (3)')).toBe('emploi du temps · Lu : salles (3)');
  });
});
