// Outils de navigation et de connaissance de l'assistant (spec §6.E, §6.F, §6.H, §6.K) : écrans
// accessibles, rapports imprimables, skills, documentation.
import type { LlmTool } from '../../registry';
import { fetchJson, postJson } from '../api';
import { loadScreens } from '../screens';

const listScreens: LlmTool<{ resource?: string }> = {
  name: 'list_screens',
  description: 'Écrans de l\'application accessibles à l\'utilisateur, avec les objets qu\'ils affichent. Sert à construire un lien vers un écran : [libellé](skolastix:<id>?id=<ids>&domain=<domaine JSON>).',
  parameters: { type: 'object', properties: { resource: { type: 'string', description: 'Ne garder que les écrans qui affichent cet objet' } } },
  async execute(args) {
    const screens = await loadScreens();
    return screens
      .filter((screen) => !args.resource || screen.resources.includes(args.resource))
      .map((screen) => ({ id: screen.id, title: screen.title, resources: screen.resources }));
  },
  summarize: (_args, result) => `Lu : écrans (${Array.isArray(result) ? result.length : 0})`,
};

const listReports: LlmTool = {
  name: 'list_reports',
  description: 'Rapports imprimables (PDF) disponibles. Lien de téléchargement : [libellé](skolastix-report:<name>?ids=<ids>).',
  parameters: { type: 'object', properties: {} },
  async execute() {
    return fetchJson<unknown[]>('/api/report/registry');
  },
  summarize: (_args, result) => `Lu : rapports (${Array.isArray(result) ? result.length : 0})`,
};

const loadSkill: LlmTool<{ name: string }> = {
  name: 'load_skill',
  description: 'Charge la procédure complète d\'un skill de la liste du prompt système, à suivre ensuite avec les outils.',
  parameters: { type: 'object', properties: { name: { type: 'string' } }, required: ['name'] },
  async execute(args) {
    return fetchJson<unknown>(`/api/llm/skills/${encodeURIComponent(args.name)}`);
  },
  summarize: (args) => `Procédure : ${args.name}`,
};

const searchDocumentation: LlmTool<{ query: string }, { passages?: unknown[] }> = {
  name: 'search_documentation',
  description: 'Cherche dans la documentation utilisateur de Skolastix (fonctionnement des écrans, règles de calcul). Renvoie les passages les plus pertinents, avec leur titre et leur page, à citer.',
  parameters: { type: 'object', properties: { query: { type: 'string', description: 'Mots-clés de la question' } }, required: ['query'] },
  async execute(args) {
    // Corps de requête, jamais l'URL : la recherche reprend la question (journaux d'accès).
    return postJson<{ passages?: unknown[] }>('/api/llm/docs/search', { query: args.query });
  },
  summarize: (args, result) => `Documentation : « ${args.query} » (${Array.isArray(result.passages) ? result.passages.length : 0})`,
};

export const navigationTools: LlmTool[] = [listScreens, listReports, loadSkill, searchDocumentation];
