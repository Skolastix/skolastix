/**
 * Sélecteur de créneau (TimeslotPickerField.vue, audit § 3.7) : la journée entière par défaut, ou
 * la seule plage [min, max] lue sur deux champs frères (widgetParams.{minField, maxField}). Une
 * valeur hors plage reste affichée au lieu d'être effacée en silence.
 */
import { describe, it, expect, vi } from 'vitest';
import { ref } from 'vue';
import { mount } from '@vue/test-utils';

vi.mock('../../composables/useTimeslotGrid', () => ({
  useTimeslotGrid: () => ({ currentStandardDuration: ref(30) }),
}));

import TimeslotPickerField from './TimeslotPickerField.vue';

const PARAMS = { includeEmpty: true, minField: 'earliest', maxField: 'latest' };

function valeurs(w: ReturnType<typeof mount>) {
  return w.findAll('option').map((o) => o.attributes('value'));
}

describe('TimeslotPickerField — plage proposée', () => {
  it('propose toute la journée sans bornes', () => {
    const w = mount(TimeslotPickerField, { props: { modelValue: null } });
    expect(w.findAll('option')).toHaveLength(48);
  });

  it('se limite à la plage [min, max], bornes incluses', () => {
    const w = mount(TimeslotPickerField, {
      props: { modelValue: null, widgetParams: PARAMS, parentRecord: { earliest: 510, latest: 1050 } },
    });
    const values = valeurs(w);
    expect(values[0]).toBe(''); // « Aucune »
    expect(values[1]).toBe('510');
    expect(values.at(-1)).toBe('1050');
    expect(values).toHaveLength(1 + (1050 - 510) / 30 + 1);
  });

  it('arrondit une borne basse hors pas au créneau suivant', () => {
    const w = mount(TimeslotPickerField, {
      props: { modelValue: null, widgetParams: PARAMS, parentRecord: { earliest: 500, latest: 600 } },
    });
    expect(valeurs(w).slice(1)).toEqual(['510', '540', '570', '600']);
  });

  it('garde affichée une valeur hors plage', () => {
    const w = mount(TimeslotPickerField, {
      props: { modelValue: 420, widgetParams: PARAMS, parentRecord: { earliest: 510, latest: 600 } },
    });
    expect(valeurs(w).slice(1)).toEqual(['420', '510', '540', '570', '600']);
    expect((w.find('select').element as HTMLSelectElement).value).toBe('420');
  });

  it('retombe sur la journée entière quand les bornes sont absentes', () => {
    const w = mount(TimeslotPickerField, {
      props: { modelValue: null, widgetParams: PARAMS, parentRecord: { earliest: null, latest: null } },
    });
    expect(w.findAll('option')).toHaveLength(1 + 48);
  });
});
