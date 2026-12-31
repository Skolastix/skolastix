/**
 * Champ binaire générique (BinaryFileField.vue) : ordre et lisibilité des actions, puis les
 * corrections de l'audit RGAA § 3.10 (zone de dépôt, erreur de taille dans la page, effacement
 * annulable, boutons nommés d'après le fichier).
 *
 * Le premier point vérifié n'est pas décoratif : « Parcourir… » est la seule action toujours
 * disponible, et la seule qui ait un sens quand le champ est encore vide. Elle doit donc précéder
 * le nom de fichier, dont le `flex: 1` rejetait jusque-là toutes les actions à l'extrême droite.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import BinaryFileField, { type BinaryValue } from './BinaryFileField.vue';
import { useNotificationStore } from '../../stores/notifications';

// Limite d'envoi pilotée par chaque test (servie par whoami dans l'application).
const limite = vi.hoisted(() => ({ mb: null as number | null }));
vi.mock('../../services/api', () => ({ getMaxUploadMb: () => limite.mb }));

const FICHIER = { filename: 'rapport.pdf', mime_type: 'application/pdf', data_base64: 'AAAA' };

beforeEach(() => {
  setActivePinia(createPinia());
  limite.mb = null;
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function monter(props: Partial<InstanceType<typeof BinaryFileField>['$props']> = {}) {
  return mount(BinaryFileField, { props: { modelValue: null, ...props } });
}

/** Tags et textes des enfants directs de la ligne, dans l'ordre du DOM. */
function sequence(wrapper: VueWrapper) {
  return Array.from(wrapper.find('.binary-field-row').element.children)
    .filter((e) => e.className !== 'binary-field-input')
    .map((e) => e.getAttribute('aria-label') || (e.textContent || '').trim());
}

/** Un fichier dont la taille annoncée est fixée, sans en allouer le contenu. */
function fichier(nom: string, taille: number, contenu = 'abc') {
  const f = new File([contenu], nom, { type: 'text/csv' });
  Object.defineProperty(f, 'size', { value: taille });
  return f;
}

/** Simule un dépôt par glisser sur la zone. */
async function deposer(w: VueWrapper, f: File) {
  const row = w.find('.binary-field-row');
  await row.trigger('dragenter');
  await row.trigger('drop', { dataTransfer: { files: [f] } });
  await new Promise(r => setTimeout(r, 0));   // FileReader est asynchrone
  await flushPromises();
}

describe('BinaryFileField — disposition des actions', () => {
  it('place Parcourir avant le nom de fichier', () => {
    expect(sequence(monter())[0]).toBe('Parcourir…');
  });

  it('garde Télécharger et Effacer à droite du nom, une fois un fichier présent', () => {
    expect(sequence(monter({ modelValue: FICHIER }))).toEqual([
      'Parcourir…', 'rapport.pdf', 'Télécharger rapport.pdf', 'Effacer rapport.pdf',
    ]);
  });

  it('nomme le bouton en toutes lettres plutôt que par une icône de dossier', () => {
    const w = monter();
    expect(w.text()).toContain('Parcourir…');
    expect(w.text()).not.toContain('📁');
  });

  it('ouvre le sélecteur de fichier au clic', async () => {
    const w = monter();
    const input = w.find('input[type="file"]').element as HTMLInputElement;
    const clic = vi.spyOn(input, 'click');
    await w.find('.btn-binary-browse').trigger('click');
    expect(clic).toHaveBeenCalled();
  });

  it('disparaît quand le champ est en lecture seule', () => {
    const w = monter({ modelValue: FICHIER, disabled: true });
    expect(w.find('.btn-binary-browse').exists()).toBe(false);
    // Télécharger reste : consulter un fichier n'est pas le modifier.
    expect(sequence(w)).toEqual(['rapport.pdf', 'Télécharger rapport.pdf']);
  });

  it('se contente de « Télécharger » quand le fichier n\'a pas de nom', () => {
    const w = monter({ modelValue: { ...FICHIER, filename: '' } });
    expect(sequence(w).slice(-2)).toEqual(['Télécharger', 'Effacer']);
  });
});

describe('BinaryFileField — zone de dépôt', () => {
  it('invite à déposer un fichier quand le champ est vide, avec la limite connue', () => {
    limite.mb = 10;
    const w = monter();
    expect(w.find('.binary-field-name').text()).toContain('Déposez un fichier ici');
    expect(w.find('.binary-field-name').text()).toContain('10 Mo au plus');
  });

  it('dit « Aucun fichier » en lecture seule, où l\'on ne peut rien déposer', () => {
    expect(monter({ disabled: true }).find('.binary-field-name').text()).toBe('Aucun fichier');
  });

  it('prend le fichier déposé comme valeur du champ', async () => {
    const w = monter();
    await deposer(w, fichier('donnees.csv', 3));
    // FileReader est asynchrone, et plus ou moins lent selon la charge de la machine.
    await vi.waitFor(() => expect(w.emitted('update:modelValue')).toBeTruthy());
    const valeur = w.emitted<[BinaryValue]>('update:modelValue')![0][0];
    expect(valeur.filename).toBe('donnees.csv');
    expect(valeur.mime_type).toBe('text/csv');
    expect(atob(valeur.data_base64)).toBe('abc');
  });

  it('signale le survol d\'un glisser', async () => {
    const w = monter();
    await w.find('.binary-field-row').trigger('dragenter');
    expect(w.find('.binary-field-row').classes()).toContain('is-drag-over');
    await w.find('.binary-field-row').trigger('dragleave');
    expect(w.find('.binary-field-row').classes()).not.toContain('is-drag-over');
  });

  it('ignore un dépôt sur un champ en lecture seule', async () => {
    const w = monter({ disabled: true });
    await deposer(w, fichier('donnees.csv', 3));
    expect(w.emitted('update:modelValue')).toBeUndefined();
  });
});

describe('BinaryFileField — fichier trop lourd', () => {
  it('affiche l\'erreur dans la page, annoncée et reliée au champ, sans window.alert', async () => {
    limite.mb = 10;
    const alerte = vi.fn();
    vi.stubGlobal('alert', alerte);
    const w = monter({ describedBy: 'aide-1' });

    await deposer(w, fichier('donnees.csv', 12 * 1024 * 1024));

    expect(alerte).not.toHaveBeenCalled();
    expect(w.emitted('update:modelValue')).toBeUndefined();
    const erreur = w.find('[role="alert"]');
    expect(erreur.text()).toContain('« donnees.csv » dépasse la taille maximale autorisée (10 Mo).');
    const id = erreur.attributes('id');
    expect(w.find('.binary-field').attributes('aria-describedby')).toBe(`aide-1 ${id}`);
    expect(w.find('.btn-binary-browse').attributes('aria-describedby')).toBe(id);
  });

  it('retire l\'erreur dès qu\'un fichier acceptable est choisi', async () => {
    limite.mb = 10;
    const w = monter();
    await deposer(w, fichier('gros.csv', 12 * 1024 * 1024));
    expect(w.find('[role="alert"]').exists()).toBe(true);

    await deposer(w, fichier('petit.csv', 3));
    expect(w.find('[role="alert"]').exists()).toBe(false);
    expect(w.find('.binary-field').attributes('aria-describedby')).toBeUndefined();
  });
});

describe('BinaryFileField — effacement annulable', () => {
  it('efface tout de suite et propose « Annuler » dans une notification', async () => {
    const w = monter({ modelValue: FICHIER });
    await w.findAll('.btn-binary-action')[1].trigger('click');

    expect(w.emitted('update:modelValue')?.[0]).toEqual([null]);
    const store = useNotificationStore();
    expect(store.notifications).toHaveLength(1);
    expect(store.notifications[0].message).toBe('rapport.pdf effacé.');
    expect(store.notifications[0].action?.label).toBe('Annuler');
  });

  it('remet le fichier précédent quand on annule', async () => {
    const w = monter({ modelValue: FICHIER });
    await w.findAll('.btn-binary-action')[1].trigger('click');

    const store = useNotificationStore();
    store.runAction(store.notifications[0].id);

    expect(w.emitted('update:modelValue')?.[1]).toEqual([FICHIER]);
    expect(store.notifications).toHaveLength(0);
  });
});
