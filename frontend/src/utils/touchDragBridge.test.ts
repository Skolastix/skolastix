/**
 * Glisser-déposer au doigt (architecture.md § 32.F) : un appui long sur un élément `draggable`
 * produit les événements HTML5 habituels, `dataTransfer` compris ; bouger avant l'appui long fait
 * défiler, sans rien saisir.
 */
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { installTouchDragBridge } from './touchDragBridge';

function touch(type: string, target: EventTarget, x: number, y: number) {
  const point = { identifier: 1, target, clientX: x, clientY: y, pageX: x, pageY: y, screenX: x, screenY: y };
  const event = new Event(type, { bubbles: true, cancelable: true }) as TouchEvent;
  const list = type === 'touchend' || type === 'touchcancel' ? [] : [point];
  Object.defineProperty(event, 'touches', { value: list });
  Object.defineProperty(event, 'changedTouches', { value: [point] });
  target.dispatchEvent(event);
  return event;
}

let source: HTMLElement;
let target: HTMLElement;
let events: string[];
let dropped: string | null;

beforeAll(() => {
  (window as any).ontouchstart = null;
  installTouchDragBridge();
});

beforeEach(() => {
  vi.useFakeTimers();
  events = [];
  dropped = null;
  document.body.innerHTML = '<div id="src" draggable="true">Maths</div><div id="dst">Lundi 8h</div>';
  source = document.getElementById('src')!;
  target = document.getElementById('dst')!;
  source.addEventListener('dragstart', (e) => { events.push('dragstart'); e.dataTransfer?.setData('text/plain', '42'); });
  source.addEventListener('dragend', () => events.push('dragend'));
  target.addEventListener('dragenter', () => events.push('dragenter'));
  target.addEventListener('dragover', (e) => { events.push('dragover'); e.preventDefault(); });
  target.addEventListener('drop', (e) => { events.push('drop'); dropped = e.dataTransfer!.getData('text/plain'); });
  document.elementFromPoint = vi.fn((x: number) => (x > 100 ? target : source)) as any;
});

afterEach(() => {
  vi.useRealTimers();
});

describe('touchDragBridge', () => {
  it('un appui long puis un glisser dépose l\'élément avec ses données', () => {
    touch('touchstart', source, 10, 10);
    vi.advanceTimersByTime(400);
    expect(events).toContain('dragstart');
    const move = touch('touchmove', source, 200, 10);
    expect(move.defaultPrevented).toBe(true); // la page ne défile pas pendant le glisser
    const end = touch('touchend', source, 200, 10);
    expect(end.defaultPrevented).toBe(true); // pas de clic simulé au lâcher
    expect(events).toEqual(expect.arrayContaining(['dragenter', 'dragover', 'drop', 'dragend']));
    expect(dropped).toBe('42');
    expect(document.body.querySelectorAll('[aria-hidden="true"]')).toHaveLength(0); // aperçu retiré
  });

  it('bouger le doigt avant l\'appui long fait défiler, sans rien saisir', () => {
    touch('touchstart', source, 10, 10);
    const move = touch('touchmove', source, 10, 60);
    expect(move.defaultPrevented).toBe(false);
    vi.advanceTimersByTime(400);
    touch('touchend', source, 10, 60);
    expect(events).toEqual([]);
  });

  it('un lâcher hors d\'une cible qui accepte ne dépose rien', () => {
    const refuser = document.createElement('div'); // cible sans gestionnaire : refuse le dépôt
    document.body.appendChild(refuser);
    document.elementFromPoint = vi.fn((x: number) => (x > 100 ? refuser : source)) as any;
    touch('touchstart', source, 10, 10);
    vi.advanceTimersByTime(400);
    touch('touchmove', source, 200, 10);
    touch('touchend', source, 200, 10);
    expect(events).toEqual(['dragstart', 'dragend']);
    expect(dropped).toBeNull();
  });

  it('un dragstart refusé par le composant n\'engage pas de glisser', () => {
    source.addEventListener('dragstart', (e) => e.preventDefault());
    touch('touchstart', source, 10, 10);
    vi.advanceTimersByTime(400);
    const move = touch('touchmove', source, 200, 10);
    expect(move.defaultPrevented).toBe(false);
    expect(events).toEqual(['dragstart']);
  });

  it('s\'efface devant le glisser-déposer natif du navigateur', () => {
    touch('touchstart', source, 10, 10);
    const native = new Event('dragstart', { bubbles: true }) as DragEvent;
    Object.defineProperty(native, 'isTrusted', { value: true });
    source.dispatchEvent(native);
    events = [];
    vi.advanceTimersByTime(400);
    expect(events).toEqual([]);
  });
});
