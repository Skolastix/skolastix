/**
 * Erreurs de validation du serveur dans la fiche (architecture.md § 15.AX, « Erreurs renvoyées par le
 * serveur ») : un enregistrement refusé en `VALIDATION_ERROR` avec `details.fields` met chaque champ
 * affiché en erreur, avec le même rendu que les champs obligatoires (message dessous, aria-invalid,
 * aria-describedby), ouvre l'onglet ou le groupe repliable du premier et y place le focus ; l'erreur
 * d'un champ disparaît quand on le modifie. Un champ que la fiche n'affiche pas garde son message dans
 * la notification ; une erreur sans `fields` reste une notification.
 */
import { describe, it, expect } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import { ApiError } from '../services/apiError';
import { useNotificationStore } from '../stores/notifications';
import type { FieldDef, FormConfig } from './form/formTypes';

type Layout = NonNullable<FormConfig['fields']>;

const NOM: FieldDef = { key: 'nom', label: 'Nom', type: 'text' };
const CAPACITE: FieldDef = { key: 'capacite', label: 'Capacité', type: 'number' };
const ETAGE: FieldDef = { key: 'etage', label: 'Étage', type: 'number' };

const NOTEBOOK: Layout = [{ type: 'notebook', children: [
  { type: 'page', label: 'Général', children: ['nom'] },
  { type: 'page', label: 'Détails', children: ['capacite', 'etage'] },
] }];

function refus(fields: { field: string; label: string; message: string }[]) {
  return new ApiError(fields.map((f) => f.message).join('\n'), { status: 422, code: 'VALIDATION_ERROR', details: { fields } });
}

const ERREUR_CAPACITE = { field: 'capacite', label: 'Capacité', message: 'Le champ « Capacité » doit valoir au plus 500.' };
const ERREUR_ETAGE = { field: 'etage', label: 'Étage', message: 'Le champ « Étage » attend un nombre entier.' };

function monter(saveHandler: (value: Record<string, unknown>) => Promise<boolean>, fields: FieldDef[] = [NOM, CAPACITE, ETAGE], layout: Layout = NOTEBOOK) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: {
      title: 'Fiche', fields, inline: true, saveHandler,
      modelValue: { id: 1, nom: 'Salle B', capacite: 900, etage: 1 },
      formConfig: { fields: layout },
    },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
    attachTo: document.body,
  });
}

/** Champ de la fiche par son libellé (`for` du <label>). */
function champ(w: ReturnType<typeof monter>, libelle: string) {
  const label = w.findAll('label.form-label').find((l) => l.text().startsWith(libelle));
  if (!label) throw new Error(`Champ « ${libelle} » non affiché`);
  return w.find(`#${label.attributes('for')}`);
}

const messages = () => useNotificationStore().notifications.map((n) => n.message);

async function enregistrer(w: ReturnType<typeof monter>) {
  await w.find('form').trigger('submit');
  await flushPromises();
}

describe('GenericForm — erreurs de validation du serveur', () => {
  it('met le champ en erreur, ouvre son onglet et y place le focus', async () => {
    const w = monter(async () => { throw refus([ERREUR_CAPACITE]); });
    expect(w.findAll('[role="tab"]').map((t) => t.attributes('aria-selected'))).toEqual(['true', 'false']);
    await enregistrer(w);

    expect(w.findAll('[role="tab"]').map((t) => t.attributes('aria-selected'))).toEqual(['false', 'true']);
    const input = champ(w, 'Capacité');
    const error = w.find('.form-field-error');
    expect(error.text()).toBe('Le champ « Capacité » doit valoir au plus 500.');
    // Même rendu et même accessibilité qu'un champ obligatoire resté vide.
    expect(w.find('.form-field-error-wrap').exists()).toBe(true);
    expect(input.attributes('aria-invalid')).toBe('true');
    expect(input.attributes('aria-describedby')).toContain(error.attributes('id'));
    expect(document.activeElement).toBe(input.element);
    // Le message est sous le champ : la notification ne le répète pas.
    expect(messages()).toEqual(['Enregistrement refusé : un champ est à corriger.']);
    w.unmount();
  });

  it('efface l’erreur d’un champ dès qu’on le modifie, sans toucher aux autres', async () => {
    const w = monter(async () => { throw refus([ERREUR_CAPACITE, ERREUR_ETAGE]); });
    await enregistrer(w);
    expect(w.findAll('.form-field-error').map((e) => e.text())).toEqual([ERREUR_CAPACITE.message, ERREUR_ETAGE.message]);
    expect(messages()).toEqual(['Enregistrement refusé : 2 champs sont à corriger.']);
    // Le focus va au premier champ en erreur, dans l'ordre de la fiche.
    expect(document.activeElement).toBe(champ(w, 'Capacité').element);

    await champ(w, 'Capacité').setValue('400');
    await flushPromises();
    expect(w.findAll('.form-field-error').map((e) => e.text())).toEqual([ERREUR_ETAGE.message]);
    expect(champ(w, 'Capacité').attributes('aria-invalid')).toBeUndefined();
    expect(champ(w, 'Étage').attributes('aria-invalid')).toBe('true');
    w.unmount();
  });

  it('ouvre le groupe repliable du premier champ en erreur', async () => {
    const layout: Layout = [{ type: 'group', label: 'Avancé', foldable: true, col: 1, children: ['capacite'] }, 'nom'];
    const w = monter(async () => { throw refus([ERREUR_CAPACITE]); }, [NOM, CAPACITE], layout);
    expect(w.find('button.form-fold-toggle').attributes('aria-expanded')).toBe('false');
    await enregistrer(w);
    expect(w.find('button.form-fold-toggle').attributes('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(champ(w, 'Capacité').element);
    w.unmount();
  });

  it('laisse dans la notification le message d’un champ que la fiche n’affiche pas', async () => {
    const absent = { field: 'code_uai', label: 'Code UAI', message: 'Le champ « Code UAI » ne peut pas dépasser 8 caractères.' };
    const w = monter(async () => { throw refus([ERREUR_CAPACITE, absent]); });
    await enregistrer(w);
    expect(w.findAll('.form-field-error').map((e) => e.text())).toEqual([ERREUR_CAPACITE.message]);
    expect(messages()).toEqual([`Enregistrement refusé : un champ est à corriger.\n${absent.message}`]);
    w.unmount();
  });

  it('un champ masqué par sa condition compte comme absent ; aucun champ affiché : message complet', async () => {
    const layout: Layout = ['nom', { key: 'capacite', invisibleExpr: [['nom', '=', 'Salle B']] }];
    const erreur = refus([ERREUR_CAPACITE]);
    const w = monter(async () => { throw erreur; }, [NOM, CAPACITE], layout);
    await enregistrer(w);
    expect(w.find('.form-field-error').exists()).toBe(false);
    expect(messages()).toEqual([erreur.message]);
    w.unmount();
  });

  it('une erreur sans champ (doublon, chevauchement, @constrains) reste une notification', async () => {
    const doublon = new ApiError('Une salle porte déjà ce nom.', { status: 400, code: 'UNIQUE_VIOLATION', details: { constraint: null, columns: ['nom'] } });
    const w = monter(async () => { throw doublon; });
    await enregistrer(w);
    expect(w.find('.form-field-error').exists()).toBe(false);
    expect(messages()).toEqual(['Une salle porte déjà ce nom.']);
    expect(w.findAll('[role="tab"]').map((t) => t.attributes('aria-selected'))).toEqual(['true', 'false']);
    w.unmount();
  });

  it('un nouvel enregistrement chargé efface les erreurs', async () => {
    const w = monter(async () => { throw refus([ERREUR_CAPACITE]); });
    await enregistrer(w);
    expect(w.find('.form-field-error').exists()).toBe(true);
    await w.setProps({ modelValue: { id: 2, nom: 'Salle C', capacite: 30, etage: 0 } });
    await flushPromises();
    expect(w.find('.form-field-error').exists()).toBe(false);
    w.unmount();
  });
});
