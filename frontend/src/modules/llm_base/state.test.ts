import { describe, it, expect, beforeEach } from 'vitest';
import { nextTick } from 'vue';
import { assistant, bindStorage, clearConversation, pushEntry } from './state';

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
});
