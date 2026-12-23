/**
 * Garde des modifications non enregistrées (architecture.md § 15.AI) : confirmLeave() ne demande
 * rien tant qu'aucune fiche n'est modifiée ; sinon la réponse de l'utilisateur décide (rester,
 * abandonner, enregistrer — et rester si l'enregistrement échoue).
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { nextTick } from 'vue';
import {
  answerLeave,
  confirmLeave,
  discardUnsavedChanges,
  hasUnsavedChanges,
  registerUnsavedChanges,
  resetUnsavedChangesForTests,
  unsavedDialogState,
} from './useUnsavedChanges';

function source(dirty: boolean, saveResult = true) {
  const state = { dirty };
  const src = {
    isDirty: () => state.dirty,
    save: vi.fn(async () => { if (saveResult) state.dirty = false; return saveResult; }),
    discard: vi.fn(() => { state.dirty = false; }),
  };
  return { src, state };
}

describe('useUnsavedChanges', () => {
  beforeEach(() => resetUnsavedChangesForTests());

  it('laisse partir sans rien demander quand rien n’est modifié', async () => {
    registerUnsavedChanges(source(false).src);
    await expect(confirmLeave()).resolves.toBe(true);
    expect(unsavedDialogState.open).toBe(false);
  });

  it('« Rester » : on ne part pas, la saisie est conservée', async () => {
    const { src } = source(true);
    registerUnsavedChanges(src);
    const leave = confirmLeave();
    await nextTick();
    expect(unsavedDialogState.open).toBe(true);
    answerLeave('stay');
    await expect(leave).resolves.toBe(false);
    expect(src.discard).not.toHaveBeenCalled();
    expect(unsavedDialogState.open).toBe(false);
  });

  it('« Abandonner » : la saisie est abandonnée et on part', async () => {
    const { src } = source(true);
    registerUnsavedChanges(src);
    const leave = confirmLeave();
    answerLeave('discard');
    await expect(leave).resolves.toBe(true);
    expect(src.discard).toHaveBeenCalledOnce();
  });

  it('« Enregistrer » : on part si l’enregistrement aboutit', async () => {
    const { src } = source(true);
    registerUnsavedChanges(src);
    const leave = confirmLeave();
    answerLeave('save');
    await expect(leave).resolves.toBe(true);
    expect(src.save).toHaveBeenCalledOnce();
  });

  it('« Enregistrer » qui échoue (champ obligatoire vide…) : on reste', async () => {
    const { src } = source(true, false);
    registerUnsavedChanges(src);
    const leave = confirmLeave();
    answerLeave('save');
    await expect(leave).resolves.toBe(false);
    expect(hasUnsavedChanges()).toBe(true);
  });

  it('deux demandes simultanées partagent la même question', async () => {
    const { src } = source(true);
    registerUnsavedChanges(src);
    const first = confirmLeave();
    const second = confirmLeave();
    answerLeave('discard');
    await expect(Promise.all([first, second])).resolves.toEqual([true, true]);
    expect(src.discard).toHaveBeenCalledOnce();
  });

  it('une source désinscrite ne compte plus, discardUnsavedChanges abandonne tout', () => {
    const a = source(true);
    const b = source(true);
    const unregister = registerUnsavedChanges(a.src);
    registerUnsavedChanges(b.src);
    unregister();
    discardUnsavedChanges();
    expect(a.src.discard).not.toHaveBeenCalled();
    expect(b.src.discard).toHaveBeenCalledOnce();
    expect(hasUnsavedChanges()).toBe(false);
  });
});
