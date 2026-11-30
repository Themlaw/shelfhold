import { afterEach, describe, expect, it } from 'vitest';
import { screen } from '@testing-library/svelte';
import { hideBoot, showBoot } from './boot.ts';

afterEach(() => hideBoot());

describe('the screen drawn while the shell opens', () => {
  // req: EF-UX-003
  it('says at once, with the masthead, that the library is opening, then gives way', () => {
    showBoot();
    showBoot(); // twice draws it once
    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.getByRole('status')).toHaveTextContent('Ouverture de la bibliothèque…');
    expect(screen.getByRole('banner')).toHaveTextContent('Shelfhold');
    hideBoot();
    expect(screen.queryByRole('status')).toBeNull();
    expect(screen.queryByRole('banner')).toBeNull();
  });
});
