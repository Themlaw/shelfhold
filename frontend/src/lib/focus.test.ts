import { afterEach, describe, expect, it, vi } from 'vitest';
import { land, landOnTitle, titleOf } from './focus.ts';

afterEach(() => {
  document.body.replaceChildren();
  vi.useRealTimers();
});

const screen = (html: string) => {
  const root = document.createElement('div');
  root.tabIndex = -1;
  root.innerHTML = html;
  document.body.append(root);
  return root;
};

describe('where the focus lands', () => {
  // req: ENF-A11Y-001
  it('is the title of the page, which can take the focus without being a stop of the Tab key', () => {
    const root = screen('<p>x</p><h1>Chapitres</h1>');
    landOnTitle(root);
    const title = root.querySelector('h1')!;
    expect(title).toHaveFocus();
    expect(title.getAttribute('tabindex')).toBe('-1');
  });

  // req: ENF-A11Y-001
  it('outlines what the skip link reaches until the focus leaves it', () => {
    const root = screen('<h1>Accueil</h1>');
    const title = titleOf(root);
    land(title, true);
    expect(title).toHaveAttribute('data-landed', 'true');
    title.blur();
    expect(title).not.toHaveAttribute('data-landed');
  });

  // req: ENF-A11Y-001
  it('waits for a title that comes with the data, and falls back to the screen when none comes', async () => {
    vi.useFakeTimers();
    const late = screen('<p>Chargement</p>');
    landOnTitle(late, 500);
    late.insertAdjacentHTML('beforeend', '<h1>Prêt</h1>');
    await vi.advanceTimersByTimeAsync(0);
    await Promise.resolve();
    expect(late.querySelector('h1')).toHaveFocus();

    const bare = screen('<p>Rien</p>');
    landOnTitle(bare, 500);
    await vi.advanceTimersByTimeAsync(600);
    expect(bare).toHaveFocus();
  });
});
