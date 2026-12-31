import { describe, it, expect, vi } from 'vitest';

const calls: Array<{ messages: unknown; context: unknown }> = [];
vi.mock('../../services/api', () => ({
  apiFetch: async (_url: string, init: { body: string }) => {
    calls.push(JSON.parse(init.body));
    return { ok: true, json: async () => ({ message: { role: 'assistant', content: 'ok' } }) };
  },
}));

const { relayChat } = await import('./api');

describe('relais de l\'assistant', () => {
  it('n\'envoie jamais l\'identifiant de tour, propre au navigateur', async () => {
    await relayChat([{ role: 'user', content: 'Bonjour', turn: 't-1' }], [], { language: 'fr' });
    expect(calls[0].messages).toEqual([{ role: 'user', content: 'Bonjour' }]);
    expect(calls[0].context).toEqual({ language: 'fr' });
  });
});
