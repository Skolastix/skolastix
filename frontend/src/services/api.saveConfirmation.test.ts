/**
 * Confirmation à l'enregistrement (architecture.md § 33.F) : sur un 409 `confirmation_required`,
 * updateGenericItem ouvre la boîte (composables/useSaveConfirmation.ts), puis rejoue le même
 * enregistrement avec les choix dans `?confirmations=` ; annuler lève une erreur sans rejouer.
 */
import { afterEach, describe, expect, it, vi } from 'vitest';

function mockResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    clone() { return this; },
    json: async () => body,
  } as Response;
}

const SPEC = {
  title: 'Changement de dates du projet',
  items: [{ key: 'staff:1', label: 'Accompagnant Nora', choices: [{ value: 'shrink', label: 'Raccourcir' }, { value: 'delete', label: 'Supprimer' }], default: 'shrink' }],
};

async function fresh() {
  vi.resetModules();
  const api = await import('./api');
  const confirmation = await import('../composables/useSaveConfirmation');
  return { api, confirmation };
}

afterEach(() => { vi.unstubAllGlobals(); });

describe('updateGenericItem — confirmation à l’enregistrement', () => {
  it('ouvre la boîte avec le choix proposé, puis rejoue avec les choix', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse(409, { detail: { confirmation_required: SPEC } }))
      .mockResolvedValueOnce(mockResponse(200, { id: 2, end_date: '2027-03-01' }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.updateGenericItem('student_accompaniment_projects', 2, { end_date: '2027-03-01' });
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    expect(confirmation.saveConfirmationState.answers).toEqual({ 'staff:1': 'shrink' });
    confirmation.saveConfirmationState.answers['staff:1'] = 'delete';
    confirmation.answerSaveConfirmation(true);

    await expect(pending).resolves.toEqual({ id: 2, end_date: '2027-03-01' });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const retried = fetchMock.mock.calls[1][0] as string;
    expect(decodeURIComponent(retried.split('?confirmations=')[1])).toBe(JSON.stringify({ 'staff:1': 'delete' }));
    expect(fetchMock.mock.calls[1][1].body).toBe(JSON.stringify({ end_date: '2027-03-01' }));
    expect(confirmation.saveConfirmationState.open).toBe(false);
  });

  it('annuler lève une erreur et ne rejoue rien', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(mockResponse(409, { detail: { confirmation_required: SPEC } }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.updateGenericItem('student_accompaniment_projects', 2, { end_date: '2027-03-01' });
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    confirmation.answerSaveConfirmation(false);

    await expect(pending).rejects.toThrow('Enregistrement annulé.');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('un 409 ordinaire (sans effets à confirmer) reste une erreur', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(mockResponse(409, { detail: 'Conflit' })));
    const { api, confirmation } = await fresh();
    await expect(api.updateGenericItem('courses', 1, { timeslot_id: 3 })).rejects.toThrow('Conflit');
    expect(confirmation.saveConfirmationState.open).toBe(false);
  });
});

// Suppression avec impact (audit SEP-4, architecture.md § 15.AJ) : même mécanisme, sur DELETE et
// bulk_delete ; un effet seulement annoncé n'a pas de choix.
const DELETE_SPEC = {
  title: 'Cours retirés de la grille',
  items: [{ key: 'course:7', label: 'Maths - 6e A', detail: 'Lundi 08h00', choices: [] }],
  confirmLabel: 'Supprimer et retirer de la grille',
  danger: true,
};

describe('deleteGenericItem(s) — confirmation à la suppression', () => {
  it('ouvre la boîte, puis rejoue la même suppression confirmée (une seule requête d\'écriture effective)', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse(409, { detail: { confirmation_required: DELETE_SPEC } }))
      .mockResolvedValueOnce(mockResponse(200, { status: 'success' }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.deleteGenericItem('teachers', 3);
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    expect(confirmation.saveConfirmationState.answers).toEqual({});
    confirmation.answerSaveConfirmation(true);

    await expect(pending).resolves.toEqual({ status: 'success', confirmed: true });
    expect(fetchMock.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ['/api/generic/teachers/3', 'DELETE'],
      [`/api/generic/teachers/3?confirmations=${encodeURIComponent('{}')}`, 'DELETE'],
    ]);
  });

  it('sélection : bulk_delete rejoué avec les mêmes identifiants', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse(409, { detail: { confirmation_required: DELETE_SPEC } }))
      .mockResolvedValueOnce(mockResponse(200, { status: 'success', deleted: 2 }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.deleteGenericItems('teachers', [3, 4]);
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    confirmation.answerSaveConfirmation(true);

    await expect(pending).resolves.toEqual({ status: 'success', deleted: 2, confirmed: true });
    expect(fetchMock.mock.calls[1][0]).toBe(`/api/generic/teachers/bulk_delete?confirmations=${encodeURIComponent('{}')}`);
    expect(fetchMock.mock.calls[1][1].body).toBe(JSON.stringify({ ids: [3, 4] }));
  });

  it('annuler lève ConfirmationCancelledError et ne supprime rien', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(mockResponse(409, { detail: { confirmation_required: DELETE_SPEC } }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.deleteGenericItem('teachers', 3);
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    confirmation.answerSaveConfirmation(false);

    await expect(pending).rejects.toBeInstanceOf(api.ConfirmationCancelledError);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('sans impact : supprimé du premier coup, sans boîte', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(mockResponse(200, { status: 'success' })));
    const { api, confirmation } = await fresh();
    await expect(api.deleteGenericItem('teachers', 3)).resolves.toEqual({ status: 'success' });
    expect(confirmation.saveConfirmationState.open).toBe(false);
  });
});
