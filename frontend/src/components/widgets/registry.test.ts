/**
 * Registre typé des widgets (registry.ts, proposition_widgets_relationnels.md § 3.3) : une seule
 * règle — le widget déclaré s'il accepte la nature du champ, sinon le défaut de sa nature.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { fieldKind, listCellType, resolveWidget } from './registry';

const many2one = { key: 'subject_id', type: 'select', resource: 'subjects' };
const many2many = { key: 'teacher_ids', type: 'multiselect', resource: 'teachers' };
const one2many = { key: 'line_ids', type: 'multiselect', resource: 'lines', parentField: 'teacher_id' };
const fixed = { key: 'mode', type: 'select', options: [{ value: 'A', label: 'A' }] };

describe('fieldKind', () => {
  it('lit la nature relationnelle dans le schéma, sinon le type', () => {
    expect(fieldKind(many2one)).toBe('many2one');
    expect(fieldKind(many2many)).toBe('many2many');
    expect(fieldKind(one2many)).toBe('one2many');
    expect(fieldKind(fixed)).toBe('select');
  });
});

describe('resolveWidget', () => {
  it('donne le défaut de chaque nature, par contexte', () => {
    expect(resolveWidget(undefined, many2one, 'form')?.name).toBe('many2one');
    expect(resolveWidget(undefined, many2many, 'list')?.name).toBe('many2many_tags');
    expect(resolveWidget(undefined, one2many, 'form')?.name).toBe('one2many');
    expect(resolveWidget(undefined, one2many, 'list')?.name).toBe('one2many_tags');
  });

  it("donne à un champ qui n'est pas une relation le widget de son type (audit GEN-3)", () => {
    expect(resolveWidget(undefined, fixed, 'form')?.name).toBe('select');
    expect(resolveWidget(undefined, fixed, 'list')?.name).toBe('select');
    for (const type of ['text', 'number', 'date', 'boolean', 'multiselect', 'color', 'duration', 'json', 'binary', 'richtext', 'html']) {
      expect(resolveWidget(undefined, { key: 'f', type }, 'form')?.name).toBe(type);
    }
    // Un type inconnu : rien dans la fiche.
    expect(resolveWidget(undefined, { key: 'f', type: 'inconnu' }, 'form')).toBeNull();
  });

  it('garde le widget déclaré qui accepte la nature du champ', () => {
    expect(resolveWidget('many2many', many2many, 'form')?.name).toBe('many2many');
    expect(resolveWidget('relation_browser', one2many, 'list')?.name).toBe('relation_browser');
    expect(resolveWidget('radio', fixed, 'form')?.name).toBe('radio');
  });

  it('remplace par le défaut, avec un avertissement, un widget qui refuse la nature du champ', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(resolveWidget('one2many', many2many, 'form')?.name).toBe('many2many_tags');
    expect(warn).toHaveBeenCalledWith(expect.stringContaining('« one2many » sur « teacher_ids »'));
    warn.mockRestore();
  });

  it("revient au défaut, sans avertissement, quand le widget déclaré n'existe pas dans ce contexte", () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(resolveWidget('many2many', many2many, 'list')?.name).toBe('many2many_tags');
    expect(warn).not.toHaveBeenCalled();
    warn.mockRestore();
  });
});

describe('enveloppe many2one : domain, context, avatar', () => {
  const projects = [
    { value: 1, label: 'P1', rawData: { id: 1, student_id: 10 } },
    { value: 2, label: 'P2', rawData: { id: 2, student_id: 11 } },
    { value: 3, label: 'P3', rawData: { id: 3, student_id: 10 } },
  ];
  const field = { key: 'project_id', label: 'Dispositif', type: 'select', resource: 'projects', options: projects };

  function monter(name: string, attrs: Record<string, unknown>) {
    const component = resolveWidget(name, field, 'form')!.component;
    return mount(component, { attrs, global: { stubs: { SearchableSelect: true } } });
  }

  it('limite les options au domaine (la valeur choisie reste) et le passe à « Rechercher plus… »', () => {
    const w = monter('many2one', {
      field: { ...field, domain: [['student_id', '=', { expr: 'parent.id' }]], relationParent: { id: 10, last_name: 'Martin' } },
      modelValue: 2,
      parentRecord: { id: 99 },
    });
    const select = w.findComponent({ name: 'SearchableSelect' });
    // P2 n'est pas de l'élève, mais c'est la valeur : elle reste affichée.
    expect(select.props('options').map((o: { value: unknown }) => o.value)).toEqual([1, 2, 3]);
    expect(select.props('relation').allowedIds).toEqual([1, 3]);
  });

  it('retire du choix les options hors domaine qui ne sont pas la valeur', () => {
    const w = monter('many2one', {
      field,
      widgetParams: { domain: [['student_id', '=', { expr: 'model.student_id' }]], context: { default_student_id: { expr: 'model.student_id' } } },
      modelValue: null,
      parentRecord: { student_id: 11 },
    });
    const select = w.findComponent({ name: 'SearchableSelect' });
    expect(select.props('options').map((o: { value: unknown }) => o.value)).toEqual([2]);
    expect(select.props('relation').defaults).toEqual({ student_id: 11 });
  });

  it('passe au widget le nom de la valeur lu dans la fiche (`relation_names`)', () => {
    const w = monter('many2one', {
      field,
      modelValue: 42,
      parentRecord: { id: 99, project_id: 42, relation_names: { project_id: [42, 'PAP — MARTIN Léa'], other_id: [5, 'Autre'] } },
    });
    expect(w.findComponent({ name: 'SearchableSelect' }).props('relation').labels).toEqual({ '42': 'PAP — MARTIN Léa' });
  });

  it('many2many : le nom de chaque valeur, lu dans la ligne', () => {
    const m2m = { key: 'teacher_ids', label: 'Enseignants', type: 'multiselect', resource: 'teachers', options: [] };
    const component = resolveWidget('many2many_tags', m2m, 'list')!.component;
    const w = mount(component, {
      attrs: { field: m2m, modelValue: [3, 4], parentRecord: { relation_names: { teacher_ids: [[3, 'DUPONT Jean'], [4, 'MARTIN Léa']] } } },
      global: { stubs: { SearchableMultiSelect: true } },
    });
    expect(w.findComponent({ name: 'SearchableMultiSelect' }).props('relation').labels).toEqual({ '3': 'DUPONT Jean', '4': 'MARTIN Léa' });
  });

  it('many2one_avatar montre la photo du champ `photo` (ou celui de widgetParams.avatarField)', () => {
    expect(monter('many2one_avatar', { field, modelValue: 1 }).findComponent({ name: 'SearchableSelect' }).props('avatarField')).toBe('photo');
    expect(monter('many2one_avatar', { field, widgetParams: { avatarField: 'picture' }, modelValue: 1 }).findComponent({ name: 'SearchableSelect' }).props('avatarField')).toBe('picture');
  });

  it('many2many_tags_avatar passe le champ photo aux étiquettes, en fiche comme en cellule', () => {
    const m2m = { key: 'teacher_ids', label: 'Enseignants', type: 'multiselect', resource: 'teachers', options: [] };
    expect(resolveWidget('many2many_tags_avatar', m2m, 'list')?.name).toBe('many2many_tags_avatar');
    const component = resolveWidget('many2many_tags_avatar', m2m, 'form')!.component;
    const w = mount(component, { attrs: { field: m2m, modelValue: [1] }, global: { stubs: { SearchableMultiSelect: true } } });
    expect(w.findComponent({ name: 'SearchableMultiSelect' }).props('avatarField')).toBe('photo');
  });

  it('inscrit many2many_checkboxes pour les many2many, en fiche seulement', () => {
    expect(resolveWidget('many2many_checkboxes', many2many, 'form')?.name).toBe('many2many_checkboxes');
    expect(resolveWidget('many2many_checkboxes', many2many, 'list')?.name).toBe('many2many_tags');
  });
});

describe('types simples en cellule de liste (audit GEN-3)', () => {
  it('le même éditeur qu\'en fiche, ou sa variante de cellule', () => {
    const text = { key: 'name', type: 'text' };
    expect(resolveWidget(undefined, text, 'list')?.component).toBe(resolveWidget(undefined, text, 'form')?.component);
    expect(resolveWidget(undefined, text, 'list')?.fieldState).toBe(true);
    // Fichier, texte mis en forme, photo : une variante de cellule, qui reçoit aussi le nom de la ligne.
    const binary = { key: 'file', type: 'binary' };
    expect(resolveWidget(undefined, binary, 'list')?.component).not.toBe(resolveWidget(undefined, binary, 'form')?.component);
    expect(resolveWidget(undefined, binary, 'list')?.cell).toBe(true);
    expect(resolveWidget(undefined, { key: 'notes', type: 'richtext' }, 'list')?.cell).toBe(true);
    expect(resolveWidget('image', { key: 'photo', type: 'binary' }, 'list')).toMatchObject({ name: 'image', cell: true });
    expect(resolveWidget('image', { key: 'photo', type: 'binary' }, 'form')).toMatchObject({ name: 'image', cell: false, fieldState: false });
    // HTML du serveur : fiche seulement ; un texte en cellule. Type inconnu : un texte en cellule.
    expect(resolveWidget(undefined, { key: 'msg', type: 'html' }, 'list')?.name).toBe('text');
    expect(resolveWidget(undefined, { key: 'x', type: 'inconnu' }, 'list')?.name).toBe('text');
    expect(resolveWidget(undefined, undefined, 'list')?.name).toBe('text');
  });

  it('une colonne sans type prend le widget que sa valeur indique', () => {
    expect(listCellType(undefined, true)).toBe('boolean');
    expect(listCellType(undefined, 3)).toBe('number');
    expect(listCellType('duration', 90)).toBe('duration');
    expect(listCellType('text', 'abc')).toBe('text');
    expect(resolveWidget(undefined, { key: 'active' }, 'list', true)?.name).toBe('boolean');
    expect(resolveWidget(undefined, undefined, 'list', 12)?.name).toBe('number');
  });

  it('interrupteur par `boolean_toggle`, en fiche comme en cellule ; refusé hors booléen', () => {
    const flag = { key: 'active', type: 'boolean' };
    expect(resolveWidget('boolean_toggle', flag, 'form')?.name).toBe('boolean_toggle');
    expect(resolveWidget('boolean_toggle', flag, 'list')?.name).toBe('boolean_toggle');
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(resolveWidget('boolean_toggle', { key: 'label_x', type: 'text' }, 'form')?.name).toBe('text');
    warn.mockRestore();
  });

  it('libellé en haut pour un texte mis en forme et une liste de boutons radio', () => {
    expect(resolveWidget(undefined, { key: 'notes', type: 'richtext' }, 'form')?.labelAlignTop).toBe(true);
    expect(resolveWidget('radio', fixed, 'form')?.labelAlignTop).toBe(true);
    expect(resolveWidget(undefined, fixed, 'form')?.labelAlignTop).toBe(false);
  });
});
