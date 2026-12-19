import { describe, it, expect, beforeEach } from 'vitest';
import { nextTick } from 'vue';
import { appendTrace, assistant, bindStorage, clearConversation, mergeTrace, newTurn, pushEntry, truncateFromTurn } from './state';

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

  it('efface la conversation à partir d\'une question, bulles et historique, et la conserve au rechargement', () => {
    bindStorage('k-turns');
    const [t1, t2, t3] = [newTurn(), newTurn(), newTurn()];
    pushEntry('user', 'Q1', t1); pushEntry('assistant', 'R1');
    pushEntry('user', 'Q2', t2); pushEntry('trace', 'Lu : cours (3)'); pushEntry('assistant', 'R2');
    pushEntry('user', 'Q3', t3); pushEntry('error', 'Le fournisseur ne répond pas.', t3);
    // Q3 a échoué : son message n'est plus dans l'historique.
    assistant.history.push(
      { role: 'user', content: 'Q1', turn: t1 }, { role: 'assistant', content: 'R1' },
      { role: 'user', content: 'Q2', turn: t2 }, { role: 'assistant', content: null, tool_calls: [] }, { role: 'tool', tool_call_id: 'c', content: '{}' }, { role: 'assistant', content: 'R2' },
    );
    expect(truncateFromTurn(t3)).toBe('Q3');
    expect(assistant.entries.map((e) => e.text)).toEqual(['Q1', 'R1', 'Q2', 'Lu : cours (3)', 'R2']);
    expect(assistant.history).toHaveLength(6);
    expect(truncateFromTurn(t2)).toBe('Q2');
    expect(assistant.entries.map((e) => e.text)).toEqual(['Q1', 'R1']);
    expect(assistant.history.map((m) => m.content)).toEqual(['Q1', 'R1']);
    expect(truncateFromTurn('inconnu')).toBeNull();
    const saved = JSON.parse(sessionStorage.getItem('k-turns')!);
    expect(saved.entries[0]).toEqual({ kind: 'user', text: 'Q1', turn: t1 });
  });
});
