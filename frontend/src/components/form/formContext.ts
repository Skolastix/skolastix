// Contexte d'une fiche générique, fourni par GenericForm.vue à ses composants de mise en page
// (FormLayoutGrid, FormNotebook, FormFieldCells — architecture.md § 15.AX), à tous les niveaux de
// groupes et d'onglets sans passer par chacun. Une fiche ouverte dans une autre (fenêtre d'une
// relation possédée) fournit le sien : chaque composant lit celui de la fiche la plus proche.
import type { InjectionKey } from 'vue';
import type { FormRecord, LayoutElement } from './formTypes';

export interface FormContext {
  // Préfixe des identifiants du DOM de cette fiche (unique dans la page).
  formId: string;
  // Ressource de la fiche (champ qui désigne sa propre ressource, panneaux de la fiche).
  resourceKey: () => string | undefined;
  // Enregistrement(s) affiché(s) : celui de la fiche, ou ceux de l'édition groupée (panneaux).
  currentRecordIds: () => number[];
  // Valeurs « neutres » de la mise en évidence des réglages (FormConfig.neutralValues).
  neutralValues: () => readonly unknown[];
  // Badge « Modifié » hors édition groupée (FormConfig.showModifiedBadges) : l'état enregistré de la
  // fiche, ou null si l'option est absente.
  modifiedReference: () => FormRecord | null;
  // Écrit la saisie d'un champ dans le brouillon de la fiche (useFormState.ts).
  setFieldValue: (key: string, value: unknown) => void;
  // Messages d'erreur affichés sous les champs, par clé de champ (réactif).
  fieldErrors: Record<string, string>;
  // Groupes repliables ouverts (par foldId) et onglet actif de chaque notebook (par notebookId),
  // réactifs : la validation rouvre le conteneur qui cache un champ en défaut.
  foldOpen: Record<string, boolean>;
  notebookActiveIndex: Record<string, number>;
  // Identifiants du DOM : d'un champ (relié à son libellé, son aide, son erreur), du titre d'un groupe.
  fieldDomId: (key: string) => string;
  groupDomId: (elem: LayoutElement) => string;
}

export const FORM_CONTEXT: InjectionKey<FormContext> = Symbol('FormContext');
