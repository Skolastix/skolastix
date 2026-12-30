// Types du socle du front. Les types métier de l'emploi du temps sont dans le module qui les porte
// (modules/timetable_base/types.ts, audit d'architecture MOD-2) ; ceux des écrans (ui.json) dans
// types/ui.ts, ceux de l'API dans types/api.ts — générés depuis le serveur (audit SEP-3 et GEN-4).
import type { PanelConfig } from './ui';

/**
 * Panneau d'un écran tel que `/api/ui/menus` le renvoie : celui du ui.json (`PanelConfig`, une seule
 * définition, types/ui.ts), avec les droits que le serveur y ajoute pour l'utilisateur (ressource en
 * lecture seule, création permise — ui_endpoints.py::filter_menu_for_user).
 */
export type Panel = PanelConfig & { access?: { readOnly?: boolean; create?: boolean } };
