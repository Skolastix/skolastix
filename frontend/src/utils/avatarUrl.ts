// Adresse de l'avatar d'un enregistrement : la vignette de sa photo, servie à part (audit
// d'architecture FRONT-7, architecture.md § 15.AR ; backend/app/core/api/avatar_endpoints.py).
//
// Une ligne de liste — donc une option de liste de choix — ne porte jamais la photo : seulement
// l'empreinte de sa vignette, dans le champ de support `<champ>_128_version` (vide sans photo).
// L'adresse contient la base (une balise <img> n'envoie pas l'en-tête X-Skolastix-Database) et
// l'empreinte : quand la photo change, l'adresse change, et le navigateur garde chaque vignette
// sans jamais la redemander (`Cache-Control: immutable`).
import { getSelectedDatabase } from '../services/dbSession';

/** Champ de support qui porte l'empreinte de la vignette d'un champ image (core/images.py). */
export function thumbnailVersionKey(field: string): string {
  return `${field}_128_version`;
}

/** Adresse de la vignette, ou null sans photo (l'avatar montre alors les initiales). */
export function avatarUrl(
  resource: string | undefined | null,
  id: number | string | undefined | null,
  field: string,
  version: string | undefined | null,
): string | null {
  const database = getSelectedDatabase();
  if (!resource || id === undefined || id === null || id === '' || !version || !database) return null;
  const path = [database, resource, String(id), field].map(encodeURIComponent).join('/');
  return `/api/avatar/${path}?v=${encodeURIComponent(version)}`;
}

/** Adresse de la vignette d'un enregistrement tel qu'une liste le renvoie (`id`, empreinte). */
export function recordAvatarUrl(
  resource: string | undefined | null,
  record: Record<string, unknown> | undefined | null,
  field: string,
): string | null {
  if (!record) return null;
  return avatarUrl(resource, record.id as number | string | undefined, field, record[thumbnailVersionKey(field)] as string | null | undefined);
}
