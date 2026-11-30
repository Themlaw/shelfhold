import { describe, expect, it } from 'vitest';
import { load as dossier } from './dossier/+page.ts';
import { load as etageres } from './etageres/+page.ts';
import { load as fin } from './fin/+page.ts';
import { load as kavita } from './kavita/+page.ts';

// The screens of the old first-run wizard still open: each leads to where its content lives now.
const target = (load: () => unknown): { status: number; location: string } => {
  try {
    load();
  } catch (thrown) {
    return thrown as { status: number; location: string };
  }
  throw new Error('no redirect');
};

describe('the old wizard addresses', () => {
  // req: EF-UX-001
  it('lead to the screen that replaced each of them', () => {
    expect(target(kavita)).toMatchObject({ status: 307, location: '/reglages/destinations/ajouter?kind=kavita' });
    expect(target(dossier)).toMatchObject({ status: 307, location: '/reglages/destinations' });
    expect(target(etageres)).toMatchObject({ status: 307, location: '/reglages/etageres' });
    expect(target(fin)).toMatchObject({ status: 307, location: '/mise-en-route' });
  });
});
