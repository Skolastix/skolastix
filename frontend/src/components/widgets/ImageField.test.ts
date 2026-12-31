/**
 * Widget image d'un champ binaire (ImageField.vue) : capture webcam et fidélité de l'aperçu.
 *
 * Ce qui est vérifié ici tient en deux points, tous deux invisibles à la relecture : le bouton de
 * capture disparaît bien en lecture seule (un champ non modifiable ne doit offrir aucune action qui
 * le modifierait), et l'aperçu adopte le ratio de l'image RÉELLEMENT stockée, pas un format supposé.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, DOMWrapper, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import ImageField from './ImageField.vue';
import type { BinaryValue } from './BinaryFileField.vue';
import { useNotificationStore } from '../../stores/notifications';
import { ID_PHOTO_RATIO } from './photoCrop';

const IMAGE = { filename: 'photo.jpg', mime_type: 'image/jpeg', data_base64: 'AAAA' };

// Limite d'envoi pilotée par chaque test (servie par whoami dans l'application).
const limite = vi.hoisted(() => ({ mb: null as number | null }));
vi.mock('../../services/api', () => ({ getMaxUploadMb: () => limite.mb }));

// La visionneuse (BaseModal) est téléportée vers <body> : chaque wrapper est démonté après le test
// pour ne pas y laisser traîner son DOM (voir WebcamCaptureModal.test.ts).
const montes: ReturnType<typeof mount>[] = [];
beforeEach(() => {
  setActivePinia(createPinia());
  limite.mb = null;
});
afterEach(() => {
  montes.splice(0).forEach(w => w.unmount());
});

function monter(props: Partial<InstanceType<typeof ImageField>['$props']> = {}) {
  const w = mount(ImageField, {
    props: { modelValue: null, ...props },
    global: { stubs: { WebcamCaptureModal: true } },
  });
  montes.push(w);
  return w;
}

/** Libellés visibles des boutons d'action, dans l'ordre. */
function actions(w: VueWrapper) {
  return w.findAll('.image-field-actions .btn').map((b) => b.text().trim());
}

/** Choisit un fichier par le sélecteur, comme « Remplacer… » le fait ouvrir. */
async function choisir(w: VueWrapper, f: File) {
  const input = w.find('input[type="file"]');
  Object.defineProperty(input.element, 'files', { value: [f], configurable: true });
  await input.trigger('change');
  await new Promise(r => setTimeout(r, 0));   // FileReader est asynchrone
  await flushPromises();
}

describe('ImageField — capture webcam', () => {
  it('propose un bouton de prise de photo', () => {
    expect(monter().find('.btn-webcam').exists()).toBe(true);
  });

  it('retire le bouton quand le champ est en lecture seule', () => {
    const w = monter({ modelValue: IMAGE, disabled: true });
    expect(w.find('.btn-webcam').exists()).toBe(false);
    // Le composant de capture lui-même n'est pas monté non plus : pas de webcam allumable depuis
    // un champ qu'on n'a pas le droit de modifier.
    expect(w.findComponent({ name: 'WebcamCaptureModal' }).exists()).toBe(false);
  });

  it('ouvre la fenêtre de capture au clic', async () => {
    const w = monter();
    await w.find('.btn-webcam').trigger('click');
    expect(w.findComponent({ name: 'WebcamCaptureModal' }).props('modelValue')).toBe(true);
  });

  it('remonte la photo capturée comme valeur du champ', async () => {
    const w = monter();
    w.findComponent({ name: 'WebcamCaptureModal' }).vm.$emit('capture', IMAGE);
    await w.vm.$nextTick();

    expect(w.emitted('update:modelValue')?.[0]).toEqual([IMAGE]);
  });

  it('transmet le format demandé par widgetParams plutôt que le format par défaut', () => {
    const w = monter({ widgetParams: { photoRatio: 1, photoWidth: 512 } });
    const modal = w.findComponent({ name: 'WebcamCaptureModal' });

    expect(modal.props('ratio')).toBe(1);
    expect(modal.props('outputWidth')).toBe(512);
  });

  it('retombe sur le format photo d\'identité sans paramétrage', () => {
    expect(monter().findComponent({ name: 'WebcamCaptureModal' }).props('ratio')).toBe(ID_PHOTO_RATIO);
  });
});

describe('ImageField — fidélité de l\'aperçu', () => {
  it('adopte le ratio réel de l\'image une fois celle-ci chargée', async () => {
    const w = monter({ modelValue: IMAGE });
    const img = w.find('.image-field-preview');

    // jsdom ne décode aucune image : on simule le chargement avec des dimensions connues, ce que
    // fait le navigateur avant de déclencher `load`.
    Object.defineProperty(img.element, 'naturalWidth', { value: 800, configurable: true });
    Object.defineProperty(img.element, 'naturalHeight', { value: 600, configurable: true });
    await img.trigger('load');

    expect(w.find('.image-field-preview').attributes('style')).toContain('aspect-ratio: 1.333');
  });

  it('part du format de capture tant que l\'image n\'est pas chargée', () => {
    // Repli assumé : jamais un carré, qui ferait sauter l'aperçu de forme au premier rendu, puis
    // encore une fois au chargement.
    const w = monter({ modelValue: IMAGE });
    expect(w.find('.image-field-preview').attributes('style')).toContain(`aspect-ratio: ${ID_PHOTO_RATIO}`);
  });

  it('n\'affiche aucun aperçu tant que le champ est vide', () => {
    expect(monter().find('.image-field-preview').exists()).toBe(false);
  });
});

describe('ImageField — valeur absente', () => {
  it('accepte un champ sans valeur (nouvel enregistrement) sans avertissement de Vue', () => {
    // Dans un enregistrement en cours de création, un champ sans valeur par défaut n'a pas de clé :
    // le widget reçoit undefined, pas null (voir le contrat dans registry.ts).
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const w = mount(ImageField, {
      // Passé explicitement à undefined, comme le fait le formulaire (localModel[key] absent).
      props: { modelValue: undefined, field: { key: 'photo' } },
      global: { stubs: { WebcamCaptureModal: true } },
    });
    expect(w.find('.image-field-preview').exists()).toBe(false);
    expect(warn.mock.calls.filter(args => String(args[0]).includes('modelValue'))).toHaveLength(0);
    warn.mockRestore();
  });
});

describe('ImageField — actions explicites (audit RGAA § 3.9)', () => {
  it('propose « Prendre une photo » et « Ajouter une photo… » sur un champ vide', () => {
    expect(actions(monter())).toEqual(['Prendre une photo', 'Ajouter une photo…']);
  });

  it('propose « Remplacer… » et « Supprimer » une fois une photo présente', () => {
    expect(actions(monter({ modelValue: IMAGE }))).toEqual(['Prendre une photo', 'Remplacer…', 'Supprimer']);
  });

  it('n\'offre aucune action en lecture seule', () => {
    expect(actions(monter({ modelValue: IMAGE, disabled: true }))).toEqual([]);
  });

  it('nomme la place vide pour un lecteur d\'écran', () => {
    const placeholder = monter().find('.image-field-placeholder');
    expect(placeholder.attributes('role')).toBe('img');
    expect(placeholder.attributes('aria-label')).toBe('Aucune photo');
  });

  it('remplace la photo par le fichier choisi', async () => {
    const w = monter({ modelValue: IMAGE });
    await choisir(w, new File(['xyz'], 'nouvelle.png', { type: 'image/png' }));
    // FileReader est asynchrone, et plus ou moins lent selon la charge de la machine.
    await vi.waitFor(() => expect(w.emitted('update:modelValue')).toBeTruthy());
    const valeur = w.emitted<[BinaryValue]>('update:modelValue')![0][0];
    expect(valeur.filename).toBe('nouvelle.png');
    expect(atob(valeur.data_base64)).toBe('xyz');
  });

  it('affiche une image trop lourde comme une erreur dans la page, reliée au champ', async () => {
    limite.mb = 1;
    const w = monter({ modelValue: IMAGE, describedBy: 'aide-1' });
    const lourde = new File(['xyz'], 'lourde.png', { type: 'image/png' });
    Object.defineProperty(lourde, 'size', { value: 2 * 1024 * 1024 });
    await choisir(w, lourde);

    expect(w.emitted('update:modelValue')).toBeUndefined();
    const erreur = w.find('[role="alert"]');
    expect(erreur.text()).toContain('« lourde.png » dépasse la taille maximale autorisée (1 Mo).');
    expect(w.find('.image-field').attributes('aria-describedby')).toBe(`aide-1 ${erreur.attributes('id')}`);
  });

  it('supprime tout de suite, et « Annuler » remet la photo', async () => {
    const w = monter({ modelValue: IMAGE });
    await w.find('.btn-image-remove').trigger('click');
    expect(w.emitted('update:modelValue')?.[0]).toEqual([null]);

    const store = useNotificationStore();
    expect(store.notifications[0].message).toBe('Photo supprimée.');
    expect(store.notifications[0].action?.label).toBe('Annuler');
    store.runAction(store.notifications[0].id);
    expect(w.emitted('update:modelValue')?.[1]).toEqual([IMAGE]);
  });
});

describe('ImageField — visionneuse', () => {
  const corps = () => new DOMWrapper(document.body);

  it('s\'ouvre au clic sur la photo, avec le même texte alternatif', async () => {
    const w = monter({ modelValue: IMAGE, parentRecord: { display_name: 'Léa Martin' } });
    expect(w.find('.image-field-preview').attributes('alt')).toBe('Photo de Léa Martin');

    await w.find('.image-field-preview').trigger('click');

    const dialogue = corps().find('[role="dialog"]');
    expect(dialogue.exists()).toBe(true);
    expect(dialogue.find('h2').text()).toBe('Photo de Léa Martin');
    expect(dialogue.find('.image-viewer-img').attributes('alt')).toBe('Photo de Léa Martin');
  });

  it('s\'ouvre aussi au clavier par le bouton « Agrandir la photo », et se ferme par Échap', async () => {
    const w = monter({ modelValue: IMAGE });
    const zoom = w.find('.image-field-zoom');
    expect(zoom.attributes('aria-label')).toBe('Agrandir la photo');
    await zoom.trigger('click');
    expect(corps().find('[role="dialog"]').exists()).toBe(true);

    corps().find('[role="dialog"]').element.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await w.vm.$nextTick();
    expect(corps().find('[role="dialog"]').exists()).toBe(false);
  });

  it('reste disponible en lecture seule', async () => {
    const w = monter({ modelValue: IMAGE, disabled: true });
    await w.find('.image-field-zoom').trigger('click');
    expect(corps().find('[role="dialog"]').exists()).toBe(true);
  });
});
