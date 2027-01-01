import { describe, it, expect } from 'vitest';
import { compactHistory, executeToolCall, runTurn, serializeResult, validateArgs } from './harness';
import type { AppHost, LlmTool, LlmToolContext } from '../registry';
import type { ApiMessage } from './api';

const context = { host: {} as AppHost, readAll: async () => [], displayName: async () => null, budget: 2000 } as LlmToolContext;

const countTool: LlmTool<{ resource: string }, { count: number }> = {
  name: 'aggregate',
  description: 'compte',
  parameters: { type: 'object', properties: { resource: { type: 'string' } }, required: ['resource'] },
  execute: async (args) => ({ resource: args.resource, count: 3 }),
  summarize: (args, result) => `Calculé : ${args.resource} (${result.count})`,
};

function call(id: string, name: string, args: unknown) {
  return { id, type: 'function' as const, function: { name, arguments: typeof args === 'string' ? args : JSON.stringify(args) } };
}

describe('harnais de l\'assistant', () => {
  it('enchaîne appel d\'outil puis réponse, et garde tout l\'échange dans l\'historique', async () => {
    const sent: ApiMessage[][] = [];
    const replies: ApiMessage[] = [
      { role: 'assistant', content: null, tool_calls: [call('c1', 'aggregate', { resource: 'divisions' })] },
      { role: 'assistant', content: 'Il y a **3** classes.' },
    ];
    const history: ApiMessage[] = [{ role: 'user', content: 'Combien de classes ?' }];
    const traces: string[] = [];
    const answer = await runTurn({
      history, tools: [countTool], context,
      relay: async (messages, tools) => { sent.push(messages); expect(tools[0].function.name).toBe('aggregate'); return { message: replies.shift()! }; },
      events: { onTrace: (t) => traces.push(t) },
    });
    expect(answer).toBe('Il y a **3** classes.');
    expect(traces).toEqual(['Calculé : divisions (3)']);
    expect(sent).toHaveLength(2);
    // Aucun message « system » : le relais compose le prompt (backend llm_base/prompt.py).
    expect(sent[0]).toEqual([{ role: 'user', content: 'Combien de classes ?' }]);
    expect(sent[1].map((m) => m.role)).toEqual(['user', 'assistant', 'tool']);
    expect(JSON.parse(sent[1][2].content as string)).toEqual({ resource: 'divisions', count: 3 });
    expect(history.map((m) => m.role)).toEqual(['user', 'assistant', 'tool', 'assistant']);
  });

  it('s\'arrête après le nombre maximal d\'étapes', async () => {
    const history: ApiMessage[] = [{ role: 'user', content: 'boucle' }];
    let calls = 0;
    const answer = await runTurn({
      history, tools: [countTool], context, maxRounds: 3,
      relay: async () => { calls += 1; return { message: { role: 'assistant', content: null, tool_calls: [call(`c${calls}`, 'aggregate', { resource: 'x' })] } }; },
    });
    expect(calls).toBe(3);
    expect(answer).toContain('trop d\'étapes');
  });

  it('renvoie au modèle une erreur exploitable : outil inconnu, JSON invalide, paramètre manquant, échec', async () => {
    const tools = new Map([[countTool.name, countTool], ['boom', { ...countTool, name: 'boom', execute: async () => { throw new Error('Droit refusé sur courses.'); } }]]);
    expect(JSON.parse((await executeToolCall(call('1', 'nope', {}), tools, context)).content).error).toContain('Outil inconnu');
    expect(JSON.parse((await executeToolCall(call('2', 'aggregate', '{pas du json'), tools, context)).content).error).toContain('JSON');
    expect(JSON.parse((await executeToolCall(call('3', 'aggregate', {}), tools, context)).content).error).toContain('resource');
    expect(JSON.parse((await executeToolCall(call('4', 'boom', { resource: 'x' }), tools, context)).content).error).toBe('Droit refusé sur courses.');
  });

  it('vérifie types et valeurs admises', () => {
    const schema = { type: 'object', properties: { n: { type: 'integer' }, op: { type: 'string', enum: ['sum', 'count'] } }, required: ['op'] };
    expect(validateArgs(schema, { op: 'sum', n: 3 })).toBeNull();
    expect(validateArgs(schema, { op: 'avg' })).toContain('op');
    expect(validateArgs(schema, { op: 'sum', n: 1.5 })).toContain('integer');
    expect(validateArgs(schema, [])).not.toBeNull();
  });

  it('un résultat hors budget devient une consigne, pas une coupure muette', () => {
    expect(serializeResult({ a: 1 }, 100)).toBe('{"a":1}');
    const big = serializeResult({ rows: 'x'.repeat(500) }, 100);
    expect(JSON.parse(big).error).toContain('trop volumineux');
  });

  it('allège l\'historique : d\'abord les anciens résultats d\'outils, jamais la question en cours', () => {
    const history: ApiMessage[] = [
      { role: 'user', content: 'q1' },
      { role: 'assistant', content: null, tool_calls: [call('a', 'aggregate', {})] },
      { role: 'tool', tool_call_id: 'a', content: 'x'.repeat(5000) },
      { role: 'assistant', content: 'r1' },
      { role: 'user', content: 'q2' },
    ];
    compactHistory(history, 2000);
    expect(history[2].content).toContain('retiré');
    expect(history[history.length - 1].content).toBe('q2');
    compactHistory(history, 50);
    expect(history.map((m) => m.content)).toEqual(['q2']);
  });
});
