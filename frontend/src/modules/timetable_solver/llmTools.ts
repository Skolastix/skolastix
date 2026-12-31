// Outils de l'assistant fournis par le module timetable_solver (point d'extension `llmTools`, voir
// specs/archive/reflexion_integration_llm.md §6.E) : ils réutilisent ce que l'écran calcule déjà — le score
// (fetchScore) et l'aide au placement (fetchHeatmap), tous deux dans le navigateur en mode client — sans ouvrir
// d'autre accès aux données. L'explication d'un placement vient du moteur, jamais d'une déduction du
// modèle (§8).
import { getModuleHooks, type LlmTool } from '../registry';
import * as api from './api';
import type { Timeslot } from '../timetable_base/types';
import { isRecord } from '../../utils/records';

/** Champ d'un résultat d'outil, pour sa trace (`summarize`). */
const resultField = (result: unknown, key: string): unknown => (isRecord(result) ? result[key] : undefined);

const DAY_NAMES = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
const hhmm = (minutes: number) => `${Math.floor(minutes / 60)}h${String(minutes % 60).padStart(2, '0')}`;

const getScore: LlmTool = {
  name: 'get_score',
  description: 'Score de l\'emploi du temps : contraintes dures (interdites), moyennes et souples (pénalités), et nombre d\'infractions par contrainte.',
  parameters: { type: 'object', properties: {} },
  async execute() {
    // Branchement `fetchScore` (solver.ts) : calculé dans le navigateur en mode client.
    const [fetchScore] = getModuleHooks('fetchScore');
    const score = fetchScore ? await fetchScore() : await api.fetchTimetableScore();
    if (!score) return { error: 'Score indisponible.' };
    const matches = Object.entries(score.matches || {})
      .map(([constraint, impact]) => ({ constraint, ...impact }))
      .filter((entry) => entry.hard || entry.medium || entry.soft)
      .sort((a, b) => a.hard - b.hard || a.medium - b.medium || a.soft - b.soft);
    return { hard: score.hard_score, medium: score.medium_score, soft: score.soft_score, summary: score.summary, constraints: matches };
  },
  summarize: (_args, result) => `Calculé : score (${resultField(result, 'hard') ?? '?'}H / ${resultField(result, 'medium') ?? '?'}M / ${resultField(result, 'soft') ?? '?'}S)`,
};

const explainPlacement: LlmTool<{ course_id: number; timeslot_id?: number }> = {
  name: 'explain_placement',
  description: 'Pourquoi un cours peut ou non aller sur chaque créneau, d\'après le moteur de calcul (aide au placement) : créneaux possibles, créneaux bloqués regroupés par contrainte dure en cause, meilleurs créneaux ; ou le détail d\'un créneau donné. Seule source admise pour expliquer un placement.',
  parameters: {
    type: 'object',
    properties: {
      course_id: { type: 'integer' },
      timeslot_id: { type: 'integer', description: 'Détailler ce créneau (facultatif)' },
    },
    required: ['course_id'],
  },
  async execute(args, context) {
    const [fetchHeatmap] = getModuleHooks('fetchHeatmap');
    const heatmap = fetchHeatmap ? await fetchHeatmap(args.course_id) : null;
    if (!heatmap) return { error: 'Aide au placement indisponible pour ce cours.' };
    // Créneaux tels que la route générique les lit (schéma de lecture `timeslots`).
    const slots = new Map(((await context.readAll('timeslots')) as Timeslot[]).map((slot) => [slot.id, slot]));
    const label = (id: string) => {
      const slot = slots.get(Number(id));
      return slot ? `${DAY_NAMES[slot.day_of_week % 7]} ${hhmm(slot.minutes_from_midnight)}` : `créneau ${id}`;
    };
    const entries = Object.entries(heatmap).filter(([, value]) => value && typeof value === 'object');
    if (args.timeslot_id !== undefined) {
      const detail = heatmap[String(args.timeslot_id)];
      if (!detail) return { error: `Créneau ${args.timeslot_id} absent de l'aide au placement.` };
      return { course_id: args.course_id, timeslot: label(String(args.timeslot_id)), hard: detail.hard, medium: detail.medium, soft: detail.soft, reasons: detail.reasons };
    }
    const possible = entries.filter(([, value]) => (value.hard ?? 0) >= 0);
    const blockedBy = new Map<string, string[]>();
    for (const [id, value] of entries) {
      if ((value.hard ?? 0) >= 0) continue;
      for (const reason of value.reasons || []) {
        if ((reason.impact_hard ?? 0) < 0) {
          const list = blockedBy.get(reason.name) || [];
          list.push(label(id));
          blockedBy.set(reason.name, list);
        }
      }
    }
    const best = [...possible]
      .sort(([, a], [, b]) => (b.medium ?? 0) - (a.medium ?? 0) || (b.soft ?? 0) - (a.soft ?? 0))
      .slice(0, 5)
      .map(([id, value]) => ({ timeslot_id: Number(id), timeslot: label(id), medium: value.medium, soft: value.soft, reasons: (value.reasons || []).filter((r) => r.impact_medium || r.impact_soft) }));
    return {
      course_id: args.course_id,
      timeslots: entries.length,
      possible: possible.length,
      blocked: entries.length - possible.length,
      blocking_constraints: [...blockedBy.entries()]
        .map(([constraint, where]) => ({ constraint, timeslots: where.length, examples: where.slice(0, 6) }))
        .sort((a, b) => b.timeslots - a.timeslots),
      best,
    };
  },
  summarize: (args, result) => `Calculé : aide au placement du cours ${args.course_id}${resultField(result, 'possible') !== undefined ? ` (${resultField(result, 'possible')} créneaux possibles)` : ''}`,
};

const getSolverStatus: LlmTool = {
  name: 'get_solver_status',
  description: 'État du calcul automatique : en cours ou non, progression, file d\'attente.',
  parameters: { type: 'object', properties: {} },
  async execute() {
    return api.fetchTimetableStatus();
  },
  summarize: (_args, result) => `Lu : état du calcul (${resultField(result, 'status') ?? '?'})`,
};

const tools: LlmTool[] = [getScore, explainPlacement, getSolverStatus];
export default tools;
