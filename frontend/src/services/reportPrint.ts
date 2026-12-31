import { useNotificationStore } from '../stores/notifications';
import * as api from './api';
import { errorMessage } from './apiError';
import { $gettext } from '../i18n';

/**
 * Lance un rapport PDF (action `report`, voir architecture.md § 22.D) sur les ids donnés et signale
 * l'échec éventuel. Partagé par ReportPrintMenu.vue (bouton « Imprimer » des listes) et le menu
 * « Actions » de l'en-tête de GenericForm.vue, qui range l'impression parmi les autres actions.
 */
export async function runReportAction(action: { report: string }, ids: number[]): Promise<void> {
  try {
    await api.downloadReport(action.report, ids);
  } catch (error: unknown) {
    // File d'impression pleine (503) : passager, présenté comme une information qui disparaît
    // seule — pas une erreur rouge à fermer à la main pour un simple « réessayez ».
    const type = error instanceof api.PrintBusyError ? 'info' : 'error';
    useNotificationStore().showNotification(type, errorMessage(error, $gettext("Erreur lors de la génération du document.")));
  }
}
