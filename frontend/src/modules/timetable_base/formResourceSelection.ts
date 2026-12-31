// Ressource d'une fiche, pour la grille de son onglet « Emploi du temps » (TimetableView.vue, spec.md
// « Grille temporelle » § 12) : `panel.context` (fourni par GenericForm, nœud « panel ») traduit en
// listes de sélection, une par type de ressource de la grille. Seul le type de la fiche est rempli.
import { computed } from 'vue';
import type { ComputedRef } from 'vue';
import type { Panel } from '../../types';

export type FormResourceType = 'teacher' | 'non_teaching_staff' | 'division' | 'classroom' | 'group' | 'student';

// Ressource (clé de l'API générique) de la fiche → type de ressource de la grille.
export const FORM_RESOURCE_TYPES: Record<string, FormResourceType> = {
  teachers: 'teacher',
  non_teaching_staffs: 'non_teaching_staff',
  divisions: 'division',
  classrooms: 'classroom',
  groups: 'group',
  students: 'student',
};

export interface FormPanelContext {
  resourceKey: string;
  recordIds: number[];
}

/** Panneau du module, réduit à ce qu'il lit : celui d'un écran, ou celui d'une fiche (nœud « panel »),
 *  qui lui passe sa ressource et l'enregistrement ouvert (`context`, components/form/FormLayoutGrid.vue). */
export type ModulePanel = Pick<Panel, 'component' | 'gridConfig'> & { context?: FormPanelContext };

export type FormResourceSelection = Record<FormResourceType, ComputedRef<number[]>> & {
  /** La ressource de la fiche quand il n'y en a qu'une (création en dessinant). */
  single: ComputedRef<{ type: FormResourceType; id: number } | null>;
};

export function useFormResourceSelection(context: ComputedRef<FormPanelContext | undefined | null>): FormResourceSelection {
  const type = computed<FormResourceType | null>(() => FORM_RESOURCE_TYPES[context.value?.resourceKey ?? ''] ?? null);
  const ids = computed<number[]>(() => (context.value?.recordIds || []).filter((id): id is number => typeof id === 'number'));
  const of = (t: FormResourceType) => computed(() => (type.value === t ? ids.value : []));
  return {
    teacher: of('teacher'),
    non_teaching_staff: of('non_teaching_staff'),
    division: of('division'),
    classroom: of('classroom'),
    group: of('group'),
    student: of('student'),
    single: computed(() => (type.value && ids.value.length === 1 ? { type: type.value, id: ids.value[0] } : null)),
  };
}
