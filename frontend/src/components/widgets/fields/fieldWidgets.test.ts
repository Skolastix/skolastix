/**
 * Éditeurs des types simples du registre (widgets/fields/, audit GEN-3) : un seul composant par type,
 * pour la fiche et pour la cellule de liste (`inline`). Ce qui est vérifié : la valeur remontée (à
 * chaque frappe en fiche, à la validation en cellule), les conversions (nombre et son unité, liste de
 * choix), le contrat d'accessibilité, et l'afficheur commun (fieldDisplay.ts).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { resolveWidget } from '../registry';
import { formatFieldValue } from '../fieldDisplay';
import { DEFAULT_RECORD_COLOR } from '../../../utils/recordColors';

function monter(field: Record<string, unknown>, context: 'form' | 'list', props: Record<string, unknown> = {}, widget?: string) {
  const resolved = resolveWidget(widget, field, context)!;
  return mount(resolved.component, {
    props: { field, ...(context === 'list' ? { inline: true } : {}), ...props },
    global: { stubs: { SearchableSelect: true, SearchableMultiSelect: true } },
  });
}

const lastValue = (w: ReturnType<typeof mount>) => {
  const emitted = w.emitted('update:modelValue') as unknown[][] | undefined;
  return emitted?.[emitted.length - 1]?.[0];
};

describe('texte', () => {
  it('fiche : remonte chaque frappe, porte le contrat d\'accessibilité', async () => {
    const w = monter({ key: 'name', type: 'text' }, 'form', {
      modelValue: 'A', inputId: 'f-name', describedBy: 'f-name-help', invalid: true, required: true,
    });
    const input = w.find('input.form-input');
    expect(input.attributes()).toMatchObject({ id: 'f-name', 'aria-describedby': 'f-name-help', 'aria-invalid': 'true', 'aria-required': 'true' });
    await input.setValue('AB');
    expect(lastValue(w)).toBe('AB');
  });

  it('cellule : nommée par sa colonne, remonte à la validation seulement', async () => {
    const w = monter({ key: 'name', type: 'text' }, 'list', { modelValue: 'A', ariaLabel: 'Nom' });
    const input = w.find('input.inline-input');
    expect(input.attributes('aria-label')).toBe('Nom');
    (input.element as HTMLInputElement).value = 'AB';
    await input.trigger('input');
    expect(w.emitted('update:modelValue')).toBeUndefined();
    await input.trigger('change');
    expect(lastValue(w)).toBe('AB');
  });

  it('texte long : une zone sur plusieurs lignes en fiche, d\'une ligne en cellule', () => {
    expect(monter({ key: 'c', type: 'text', multiline: true }, 'form', { modelValue: 'a\nb' }).find('textarea.form-textarea').exists()).toBe(true);
    expect(monter({ key: 'c', type: 'text', multiline: true }, 'list', { modelValue: 'a\nb' }).find('textarea.inline-textarea').exists()).toBe(true);
  });

  it('édition groupée : invite et classe des valeurs différentes', () => {
    const input = monter({ key: 'name', type: 'text' }, 'form', { modelValue: undefined, divergent: true }).find('input');
    expect(input.classes()).toContain('form-input-divergent');
    expect(input.attributes('placeholder')).toBe('(Valeurs multiples - Saisir pour modifier)');
  });
});

describe('nombre', () => {
  const minutes = { key: 'limit', type: 'number', unitLabel: 'min', unitFactor: 60, min: 60, max: 3600 };

  it('fiche : unité dans le cadre, saisie et bornes converties', async () => {
    const w = monter(minutes, 'form', { modelValue: 3600, inputId: 'f-limit' });
    const input = w.find('input[type="number"]');
    expect((input.element as HTMLInputElement).value).toBe('60');
    expect(input.attributes()).toMatchObject({ min: '1', max: '60', 'aria-describedby': 'f-limit-unit' });
    expect(w.find('.form-input-unit').text()).toBe('min');
    await input.setValue('15');
    expect(lastValue(w)).toBe(900);
  });

  it('cellule : calée à droite, même conversion, vide → null', async () => {
    const w = monter({ key: 'hours', type: 'number' }, 'list', { modelValue: 4 });
    const input = w.find('input.inline-number');
    expect((input.element as HTMLInputElement).value).toBe('4');
    await input.setValue('');
    await input.trigger('change');
    expect(lastValue(w)).toBeNull();
  });
});

describe('liste de choix et booléen', () => {
  const mode = { key: 'mode', type: 'select', options: [{ value: 1, label: 'Un' }, { value: 'B', label: 'Bé' }] };

  it('fiche : liste native, option vide → null, nombre reconnu', async () => {
    const w = monter(mode, 'form', { modelValue: null });
    const select = w.find('select.form-select');
    expect(select.findAll('option').map((o) => o.text())).toEqual(['-- Choisir --', 'Un', 'Bé']);
    await select.setValue('1');
    expect(lastValue(w)).toBe(1);
    await select.setValue('B');
    expect(lastValue(w)).toBe('B');
    await select.setValue('');
    expect(lastValue(w)).toBeNull();
  });

  it('cellule : la liste avec recherche, compacte', () => {
    const w = monter(mode, 'list', { modelValue: 1, ariaLabel: 'Mode' });
    const select = w.findComponent({ name: 'SearchableSelect' });
    expect(select.props()).toMatchObject({ inline: true, modelValue: 1, ariaLabel: 'Mode' });
  });

  it('booléen : case par défaut, interrupteur par `boolean_toggle` avec « Oui » / « Non » en fiche', () => {
    const flag = { key: 'active', type: 'boolean' };
    expect(monter(flag, 'form', { modelValue: true }).find('input[type="checkbox"]:not([role="switch"])').exists()).toBe(true);
    const toggle = monter(flag, 'form', { modelValue: true }, 'boolean_toggle');
    expect(toggle.find('input[role="switch"]').exists()).toBe(true);
    expect(toggle.find('.toggle-status').text()).toBe('Oui');
    const cell = monter(flag, 'list', { modelValue: false, ariaLabel: 'Actif' }, 'boolean_toggle');
    expect(cell.find('.inline-checkbox-wrapper input[role="switch"]').attributes('aria-label')).toBe('Actif');
  });
});

describe('couleur, fichier, texte mis en forme en cellule', () => {
  it('couleur : la couleur par défaut dans une cellule vide', () => {
    const w = monter({ key: 'color', type: 'color' }, 'list', { modelValue: null });
    expect(w.findComponent({ name: 'ColorSwatchPicker' }).props('modelValue')).toBe(DEFAULT_RECORD_COLOR);
  });

  it('fichier : un badge de présence', () => {
    const w = monter({ key: 'file', type: 'binary' }, 'list', { modelValue: { filename: 'a.pdf', data_base64: 'eA==' } });
    expect(w.find('.inline-binary-badge').attributes('title')).toBe('a.pdf');
    expect(w.text()).toContain('Fichier');
  });

  it('texte mis en forme : son texte brut, en lecture seule', () => {
    const w = monter({ key: 'notes', type: 'richtext' }, 'list', { modelValue: '<p><strong>PPS</strong> validé</p>' });
    expect(w.find('.inline-text-readonly').text()).toBe('PPS validé');
  });
});

describe('afficheur commun (fieldDisplay.ts)', () => {
  it('libellé d\'option, Oui/Non, nom d\'une relation, nombre dans son unité, listes', () => {
    expect(formatFieldValue({ type: 'select', options: [{ value: 'A', label: 'Alpha' }] }, 'A')).toBe('Alpha');
    expect(formatFieldValue({ type: 'boolean' }, false)).toBe('Non');
    expect(formatFieldValue(undefined, true)).toBe('Oui');
    const record = { relation_names: { teacher_ids: [[3, 'DUPONT Jean'], [4, 'MARTIN Léa']] } };
    expect(formatFieldValue({ key: 'teacher_ids', resource: 'teachers' }, [3, 4], record)).toBe('DUPONT Jean, MARTIN Léa');
    expect(formatFieldValue({ key: 'teacher_ids', resource: 'teachers' }, 9, record)).toBe('9');
    expect(formatFieldValue({ type: 'number', unitLabel: 'min', unitFactor: 60 }, 3600)).toBe('60 min');
    expect(formatFieldValue(undefined, ['a', 'b'])).toBe('a, b');
    expect(formatFieldValue(undefined, null)).toBe('');
  });
});
