import { describe, expect, it } from 'vitest';
import { catalogueName, isCatalogueKey, sourceTypes, type SourceRow } from '#lib/admin/sources.ts';
import { firstToDo, journeyOf, stepOfQuery } from '#lib/onboarding.svelte.ts';

const row = (key: string, over: Partial<SourceRow> = {}): SourceRow =>
  ({ key, kind: 'library', state: 'off', active: false, ...over }) as SourceRow;

describe('onboarding journey', () => {
  // req: EF-UX-001
  it('counts the account only on a new instance, and the folder only once a reader holds one', () => {
    expect(journeyOf({ account: true, folder: false })).toEqual(['account', 'sources', 'reader', 'shelves', 'keyring', 'country']);
    expect(journeyOf({ account: false, folder: true })).toEqual(['sources', 'reader', 'folder', 'shelves', 'keyring', 'country']);
  });

  // req: EF-UX-001
  it('names the steps the address can ask for, and refuses any other', () => {
    expect(stepOfQuery('shelves')).toBe('shelves');
    expect(stepOfQuery('readers')).toBe('reader');
    expect(stepOfQuery('jurisdiction')).toBe('country');
    expect(stepOfQuery('devices')).toBeNull();
    expect(stepOfQuery(null)).toBeNull();
  });

  // req: EF-UX-001
  it('starts at the first step still to do, never at one put aside or settled', () => {
    const order = journeyOf({ account: false, folder: false });
    expect(firstToDo(order, { sources: 'done', readers: 'later', shelves: 'todo' })).toBe('shelves');
    expect(firstToDo(order, { sources: 'done', readers: 'chosen' })).toBeNull();
  });
});

describe('source kinds', () => {
  // req: EF-UX-001
  it('lists Suwayomi and OPDS inactive on an empty instance', () => {
    expect(sourceTypes([]).map((t) => [t.key, t.state, t.on])).toEqual([
      ['suwayomi', 'inactive', 0],
      ['opds', 'inactive', 0]
    ]);
  });

  // req: EF-UX-001
  it('folds the free libraries into OPDS and keeps the worst state of what is on', () => {
    const types = sourceTypes([
      row('gutenberg', { state: 'ok', active: true }),
      row('wikisource', { state: 'degraded', active: true }),
      row('standardebooks'),
      row('lncrawl', { kind: 'service', state: 'ok', active: true })
    ]);
    expect(types.map((t) => t.key)).toEqual(['suwayomi', 'opds', 'lncrawl']);
    expect(types[1]).toMatchObject({ state: 'degraded', on: 2 });
  });

  // req: EF-UX-001
  it('folds every catalogue of the admin into OPDS, however many there are', () => {
    const types = sourceTypes([
      row('opds', { kind: 'catalog', state: 'ok', active: true }),
      row('opds-1a2b3c4d', { kind: 'catalog', state: 'ok', active: true }),
      row('opds-5e6f7a8b', { kind: 'catalog', state: 'off', active: false })
    ]);
    expect(types.map((t) => t.key)).toEqual(['suwayomi', 'opds']);
    expect(types[1]).toMatchObject({ state: 'ok', on: 2 });
    expect(isCatalogueKey('opds-1a2b3c4d')).toBe(true);
    expect(isCatalogueKey('opds-nope')).toBe(false);
    expect(isCatalogueKey('opdsx')).toBe(false);
  });

  // req: EF-UX-001
  it('names a catalogue by its given name, else by its host', () => {
    expect(catalogueName('  Ma Calibre ', 'https://x.example/opds')).toBe('Ma Calibre');
    expect(catalogueName('', 'https://calibre.example:8083/opds')).toBe('calibre.example:8083');
    expect(catalogueName(undefined, 'pas une adresse')).toBe('pas une adresse');
  });
});
