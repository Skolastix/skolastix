/**
 * Registre typé des widgets (registry.ts, proposition_widgets_relationnels.md § 3.3) : une seule
 * règle — le widget déclaré s'il accepte la nature du champ, sinon le défaut de sa nature.
 */
import { describe, it, expect, vi } from 'vitest';
import { fieldKind, resolveWidget } from './registry';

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

  it("ne donne rien pour un champ qui n'est pas une relation et n'a pas de widget", () => {
    expect(resolveWidget(undefined, fixed, 'form')).toBeNull();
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
