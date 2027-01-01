// Bilan d'un placement de sélection (spec.md, « Placer une sélection de cours ») : combien de cours
// sélectionnés n'ont pas pu être placés, et — gel souple — combien de cours non sélectionnés ont
// été déplacés pour leur faire de la place. Calculé ici, dans l'interface, de la même façon que le
// calcul ait tourné sur le serveur ou dans le navigateur : une photo des cours avant le lancement
// (takePlacementSnapshot), comparée aux cours relus une fois le calcul terminé.
import { fetchAllGenericItems } from '../../services/api';
import { $gettext, $ngettext } from '../../i18n';

export interface PlacementSnapshot {
  /** Les ids cochés dans la liste (un cours enfant suit son parent : son créneau aussi). */
  selectedIds: number[];
  softFreeze: boolean;
  /** Créneau et semaine de chaque cours de premier niveau avant le calcul (`null` : non placé). */
  before: Map<number, string | null>;
}

interface CourseLike {
  id: number;
  parent_id?: number | null;
  timeslot_id?: number | null;
  week_type?: string | null;
}

function position(course: CourseLike): string | null {
  return course.timeslot_id == null ? null : `${course.timeslot_id}/${course.week_type ?? ''}`;
}

function topLevelPositions(courses: CourseLike[]): Map<number, string | null> {
  return new Map(courses.filter((course) => course.parent_id == null).map((course) => [Number(course.id), position(course)]));
}

async function fetchCourses(): Promise<CourseLike[]> {
  return (await fetchAllGenericItems<CourseLike>('courses')).items;
}

export async function takePlacementSnapshot(selectedIds: number[], softFreeze: boolean): Promise<PlacementSnapshot> {
  return { selectedIds: selectedIds.map(Number), softFreeze, before: topLevelPositions(await fetchCourses()) };
}

/** Message du bilan, `null` quand il n'y a rien à signaler (tout placé, rien d'autre déplacé). */
export function placementReportMessage(snapshot: PlacementSnapshot, coursesAfter: CourseLike[]): string | null {
  const byId = new Map(coursesAfter.map((course) => [Number(course.id), course]));
  const selected = new Set(snapshot.selectedIds);
  const unplaced = snapshot.selectedIds.filter((id) => byId.has(id) && byId.get(id)!.timeslot_id == null).length;
  let moved = 0;
  if (snapshot.softFreeze) {
    for (const [id, now] of topLevelPositions(coursesAfter)) {
      const before = snapshot.before.get(id);
      if (!selected.has(id) && before != null && before !== now) moved += 1;
    }
  }
  const parts: string[] = [];
  if (unplaced) {
    parts.push($ngettext(
      '%{unplaced} cours sélectionné sur %{total} n\'a pas pu être placé.',
      '%{unplaced} cours sélectionnés sur %{total} n\'ont pas pu être placés.',
      unplaced, { unplaced, total: snapshot.selectedIds.length },
    ));
    parts.push(snapshot.softFreeze
      ? $gettext('Même en déplaçant d\'autres cours, il n\'y avait pas de place : lancez un placement complet, ou vérifiez leurs contraintes.')
      : $gettext('Relancez en autorisant à déplacer d\'autres cours, ou lancez un placement complet.'));
  }
  if (moved) {
    parts.push($ngettext(
      '%{moved} cours non sélectionné a été déplacé pour faire de la place.',
      '%{moved} cours non sélectionnés ont été déplacés pour faire de la place.',
      moved, { moved },
    ));
  }
  return parts.length ? parts.join(' ') : null;
}

/** Relit les cours et affiche le bilan ; silencieux en cas d'échec de lecture (le calcul, lui, a
 *  bien eu lieu, et le volet « Cours à placer » reste à jour). */
export async function reportPlacement(snapshot: PlacementSnapshot, notify: (type: 'info', message: string) => void): Promise<void> {
  try {
    const message = placementReportMessage(snapshot, await fetchCourses());
    if (message) notify('info', message);
  } catch {
    // Rien : voir ci-dessus.
  }
}
