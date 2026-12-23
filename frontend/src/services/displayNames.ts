import { apiFetch } from './api';
import { $gettext } from '../i18n';

// Libellé d'un enregistrement lié absent de la liste d'options d'un widget de relation (voir
// architecture.md § 31.E, « valeurs hors liste ») : source filtrée qui ne le propose plus, droit
// de lecture restreint, options pas encore chargées. Lu par GET /{resource}/{id}/display_name
// (core/api/generic.py::make_display_name_endpoint), qui ne révèle que le nom. Repli :
// « Élément n° 12 ».
const cache = new Map<string, Promise<string>>();

export function fallbackDisplayName(id: string | number): string {
  return $gettext('Élément n° %{id}', { id: String(id) });
}

export function fetchDisplayName(resource: string, id: string | number): Promise<string> {
  const key = `${resource}/${id}`;
  let pending = cache.get(key);
  if (!pending) {
    pending = apiFetch(`/api/generic/${resource}/${encodeURIComponent(String(id))}/display_name`)
      .then(r => (r.ok ? r.json() : null))
      .then((data: { display_name?: string } | null) => data?.display_name || fallbackDisplayName(id))
      .catch(() => fallbackDisplayName(id));
    cache.set(key, pending);
  }
  return pending;
}

export function resetDisplayNamesForTests(): void {
  cache.clear();
}
