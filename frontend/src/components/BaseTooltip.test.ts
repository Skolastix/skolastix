/**
 * Aide « ? » (audit RGAA § 2.3, critère 10.13) : un bouton nommé qui ouvre la bulle au focus, au
 * survol et au clic ; Échap la referme ; la bulle a role="tooltip" et un identifiant stable.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import BaseTooltip from './BaseTooltip.vue';

const isOpen = (wrapper: ReturnType<typeof mount>) =>
  wrapper.find('[role="tooltip"]').classes().includes('help-tip-bubble--open');

describe('BaseTooltip', () => {
  it('est un bouton nommé, relié à sa bulle role="tooltip"', () => {
    const wrapper = mount(BaseTooltip, { props: { htmlContent: '<p>Coefficient</p>', label: 'Pondération', id: 'weight-help' } });
    const button = wrapper.find('button');
    expect(button.attributes('type')).toBe('button');
    expect(button.attributes('aria-label')).toBe('Aide : Pondération');
    const tip = wrapper.find('[role="tooltip"]');
    expect(tip.attributes('id')).toBe('weight-help');
    expect(button.attributes('aria-describedby')).toBe('weight-help');
    expect((wrapper.vm as unknown as { tooltipId: string }).tooltipId).toBe('weight-help');
  });

  it('génère un identifiant à défaut de prop `id`', () => {
    const wrapper = mount(BaseTooltip, { props: { htmlContent: 'x' } });
    const id = wrapper.find('[role="tooltip"]').attributes('id');
    expect(id).toBeTruthy();
    expect(wrapper.find('button').attributes('aria-label')).toBe('Aide');
  });

  it("s'ouvre au focus et se referme avec Échap", async () => {
    const wrapper = mount(BaseTooltip, { props: { htmlContent: 'Aide détaillée' }, attachTo: document.body });
    expect(isOpen(wrapper)).toBe(false);
    await wrapper.find('button').trigger('focus');
    expect(isOpen(wrapper)).toBe(true);
    await wrapper.find('button').trigger('keydown', { key: 'Escape' });
    expect(isOpen(wrapper)).toBe(false);
    await wrapper.find('button').trigger('blur');
    await wrapper.find('button').trigger('focus');
    expect(isOpen(wrapper)).toBe(true);
    wrapper.unmount();
  });

  it("s'ouvre au clic et au survol", async () => {
    const wrapper = mount(BaseTooltip, { props: { htmlContent: 'x' } });
    await wrapper.find('button').trigger('click');
    expect(isOpen(wrapper)).toBe(true);
    await wrapper.find('button').trigger('click');
    expect(isOpen(wrapper)).toBe(false);
    await wrapper.find('.help-tip').trigger('mouseenter');
    expect(isOpen(wrapper)).toBe(true);
  });
});
