import { render, screen } from '@testing-library/svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ReauthPrompt from './ReauthPrompt.svelte';

afterEach(() => vi.restoreAllMocks());

describe('ReauthPrompt', () => {
  // req: EF-USR-022
  it('comes into view and takes the focus when it opens at the foot of a long page', () => {
    const scroll = vi.fn();
    Object.defineProperty(Element.prototype, 'scrollIntoView', { value: scroll, configurable: true });
    render(ReauthPrompt, { methods: ['password'], ondone: () => undefined, oncancel: () => undefined });
    expect(scroll).toHaveBeenCalledWith({ block: 'center' });
    expect(screen.getByLabelText('Mot de passe')).toHaveFocus();
  });
});
