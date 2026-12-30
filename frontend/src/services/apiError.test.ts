/**
 * Tests de contrat de la lecture des erreurs (audit d'architecture SEP-6 point 4) : `ApiError` lit
 * l'enveloppe du serveur (`{code, message, details}`) et chacune des anciennes formes ; les
 * comportements par code sont lancés une fois, et `showError` n'affiche rien pour une erreur prise
 * en charge.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';
import { ApiError, codeForStatus, errorMessage, isApiError } from './apiError';
import { registerErrorBehavior, resetErrorBehaviors, runErrorBehavior } from './errorBehaviors';
import { useNotificationStore } from '../stores/notifications';

describe('ApiError.fromBody', () => {
  it("lit l'enveloppe du serveur", () => {
    const error = ApiError.fromBody(409, {
      code: 'PLACEMENT_CONFLICT', message: 'Conflit : salle occupée', details: { conflicts: [{ course_id: 4 }] }, detail: 'Conflit : salle occupée',
    });
    expect(error).toBeInstanceOf(Error);
    expect(error).toMatchObject({ status: 409, code: 'PLACEMENT_CONFLICT', message: 'Conflit : salle occupée', details: { conflicts: [{ course_id: 4 }] } });
    expect(isApiError(error, 'PLACEMENT_CONFLICT')).toBe(true);
    expect(isApiError(error, 'NOT_FOUND')).toBe(false);
  });

  it('lit les champs refusés par la validation', () => {
    const fields = [{ field: 'name', label: 'Nom du site', message: 'Le champ « Nom du site » est obligatoire.' }];
    const error = ApiError.fromBody(422, { code: 'VALIDATION_ERROR', message: fields[0].message, details: { fields } });
    expect(error.fields).toEqual(fields);
    expect(error.message).toBe('Le champ « Nom du site » est obligatoire.');
  });

  it('ancienne forme : `detail` texte, code dérivé du statut', () => {
    expect(ApiError.fromBody(404, { detail: 'Cours non trouvé' })).toMatchObject({ code: 'NOT_FOUND', message: 'Cours non trouvé', details: {} });
    expect(ApiError.fromBody(400, { detail: 'Invalide' }).code).toBe('BAD_REQUEST');
  });

  it('ancienne forme : `detail` objet avec son code, ses autres clés en détails', () => {
    const error = ApiError.fromBody(409, { detail: { code: 'SOLVE_LEASE_LOST', message: 'Repris', taken_by_name: 'Claire Martin' } });
    expect(error).toMatchObject({ code: 'SOLVE_LEASE_LOST', message: 'Repris', details: { taken_by_name: 'Claire Martin' } });
  });

  it('ancienne forme : `detail.confirmation_required`', () => {
    const spec = { title: 'Cours retirés de la grille', items: [] };
    expect(ApiError.fromBody(409, { detail: { confirmation_required: spec } })).toMatchObject({
      code: 'CONFIRMATION_REQUIRED', message: 'Cours retirés de la grille', details: { confirmation_required: spec },
    });
  });

  it('ancienne forme : liste de Pydantic', () => {
    const error = ApiError.fromBody(422, { detail: [{ loc: ['body', 'name'], msg: 'Field required' }, { loc: ['body', 'code'], msg: 'Too long' }] });
    expect(error.code).toBe('VALIDATION_ERROR');
    expect(error.message).toBe('Field required\nToo long');
    expect(error.fields.map(f => f.field)).toEqual(['name', 'code']);
  });

  it('ancienne forme : placement refusé `{detail, conflicts}`', () => {
    expect(ApiError.fromBody(409, { detail: 'Conflit', conflicts: [{ course_id: 2 }] })).toMatchObject({
      code: 'PLACEMENT_CONFLICT', message: 'Conflit', details: { conflicts: [{ course_id: 2 }] },
    });
  });

  it('corps vide ou illisible : message par défaut, code du statut', () => {
    expect(ApiError.fromBody(503, null)).toMatchObject({ code: 'SERVICE_UNAVAILABLE', message: 'La requête a échoué (503).' });
    expect(ApiError.fromBody(500, 'texte', 'Impossible.')).toMatchObject({ code: 'INTERNAL_ERROR', message: 'Impossible.' });
    expect(codeForStatus(418)).toBe('BAD_REQUEST');
  });
});

describe('ApiError.fromResponse', () => {
  it('lit le corps sur une copie, sans consommer la réponse', async () => {
    const response = new Response(JSON.stringify({ code: 'NOT_FOUND', message: 'Introuvable', details: {} }), { status: 404 });
    const error = await ApiError.fromResponse(response);
    expect(error).toMatchObject({ status: 404, code: 'NOT_FOUND', message: 'Introuvable' });
    expect(response.bodyUsed).toBe(false);
  });

  it('corps non JSON (page du serveur web) : texte du statut', async () => {
    const error = await ApiError.fromResponse(new Response('<html>', { status: 502, statusText: 'Bad Gateway' }));
    expect(error).toMatchObject({ status: 502, code: 'BAD_GATEWAY', message: 'Bad Gateway' });
  });
});

describe('comportements par code et showError', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    resetErrorBehaviors();
  });

  it('le comportement du code prend l’erreur en charge, une seule fois', () => {
    const behavior = vi.fn();
    registerErrorBehavior('PLACEMENT_CONFLICT', behavior);
    const error = new ApiError('Conflit', { status: 409, code: 'PLACEMENT_CONFLICT' });
    expect(runErrorBehavior(error)).toBe(true);
    expect(runErrorBehavior(error)).toBe(true);
    expect(behavior).toHaveBeenCalledTimes(1);
    expect(error.handled).toBe(true);
  });

  it('un comportement peut refuser (rend faux) : le message reste affiché', () => {
    registerErrorBehavior('PLACEMENT_CONFLICT', () => false);
    const store = useNotificationStore();
    store.showError(new ApiError('Conflit', { status: 409, code: 'PLACEMENT_CONFLICT' }), 'Échec.');
    expect(store.notifications.map(n => [n.type, n.message])).toEqual([['error', 'Conflit']]);
  });

  it('showError : rien à afficher pour une erreur prise en charge ; sinon le message, ou le texte de repli', () => {
    registerErrorBehavior('WRITE_TOKEN_STALE', () => {});
    const store = useNotificationStore();
    expect(store.showError(new ApiError('Rechargez', { status: 409, code: 'WRITE_TOKEN_STALE' }), 'Échec.')).toBeNull();
    store.showError(new ApiError('Interdit', { status: 403, code: 'ACCESS_DENIED' }), 'Échec.');
    store.showError(new Error(''), 'Échec.');
    store.showError('autre chose', 'Échec.');
    expect(store.notifications.map(n => n.message)).toEqual(['Interdit', 'Échec.', 'Échec.']);
    expect(errorMessage(new Error('x'), 'y')).toBe('x');
  });
});
