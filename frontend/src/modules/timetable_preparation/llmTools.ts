// Outils de l'assistant fournis par le module timetable_preparation (point d'extension `llmTools`,
// voir specs/reflexion_integration_llm.md §6.E) : la synthèse du TRMD par discipline, calculée par le
// serveur (objet trmd_syntheses), rendue en heures.
import type { LlmTool } from '../registry';

const hours = (minutes: number | null | undefined) => (typeof minutes === 'number' ? Math.round((minutes / 60) * 100) / 100 : null);

const getTrmdSummary: LlmTool = {
  name: 'get_trmd_summary',
  description: 'Synthèse du TRMD par discipline, en heures hebdomadaires : besoins (heures enseignées, pondérées, ARE), moyens (enseignants définitifs et provisoires, heures données à un autre établissement), écart, heures supplémentaires (HSA) nécessaires.',
  parameters: { type: 'object', properties: { discipline_id: { type: 'integer', description: 'Une seule discipline (facultatif)' } } },
  async execute(args, context) {
    const lines = (await context.readAll('trmd_syntheses')).filter((line) => args.discipline_id === undefined || line.discipline_id === args.discipline_id);
    const rows = [];
    for (const line of lines) {
      rows.push({
        discipline: await context.displayName('disciplines', line.discipline_id),
        needs_taught: hours(line.need_raw_duration_minutes),
        needs_weighted: hours(line.need_weighted_duration_minutes),
        are: hours(line.are_duration_minutes),
        total_needs: hours(line.total_needs),
        permanent_teachers: line.def_teacher_count,
        permanent_hours: hours(line.def_teached_duration_minutes),
        temporary_teachers: line.temp_teacher_count,
        temporary_hours: hours(line.temp_teached_duration_minutes),
        given_to_other_schools: hours((line.def_given_duration_minutes || 0) + (line.temp_given_duration_minutes || 0)),
        total_resources: hours(line.total_ressource_duration_minutes),
        surplus: hours(line.total_gap_duration_minutes),
        hsa_needed: hours(line.total_hsa_duration_minutes),
        imp: hours(line.imp_duration_minutes),
      });
    }
    return { unit: 'heures par semaine', disciplines: rows };
  },
  summarize: (_args, result) => `Calculé : TRMD (${result?.disciplines?.length ?? 0} disciplines)`,
};

export default [getTrmdSummary] satisfies LlmTool[];
