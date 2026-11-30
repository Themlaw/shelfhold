import { describe, expect, it } from 'vitest';
import type { PublicationOut } from '#lib/api/types.gen.ts';
import { toView, usableLocator } from './engine.ts';

// The manifest as the real server writes it: `publication.py` numbers its entries from 1, and
// `backend/tests/integration/test_m5_l06_publication.py` freezes `[1, 2, 3, 4]`. This is that shape.
const server: PublicationOut = {
  carrier_id: '01HZZZZZZZZZZZZZZZZZZZZZZC',
  carrier_type: 'content',
  work_id: '01HZZZZZZZZZZZZZZZZZZZZZZW',
  edition_id: '01HZZZZZZZZZZZZZZZZZZZZZZE',
  expires_at: '2026-11-18T12:10:00Z',
  kind: 'pages',
  language: 'ja',
  number: '1',
  package: null,
  pages: [4, 2, 1, 3].map((n) => ({ index: n, href: `/content/T/p${n}.jpg`, media_type: 'image/jpeg' })),
  reading_direction: 'rtl',
  scope: 'full',
  series_id: '01HZZZZZZZZZZZZZZZZZZZZZZW', // the Œuvre the manifest names since L13
  spine: [],
  title: 'Une série'
};

describe('the view of a publication', () => {
  // req: EF-LEC-001
  it('puts the entries of the server, counted from 1, in their place from 0, in reading order', () => {
    const view = toView(server);
    expect(view.pages.map((p) => p.index)).toEqual([0, 1, 2, 3]);
    expect(view.pages.map((p) => p.href)).toEqual([1, 2, 3, 4].map((n) => `/content/T/p${n}.jpg`));
    expect(view.readingDirection).toBe('rtl');
  });
});

describe('the place the server kept', () => {
  const pages = toView(server); // four pages
  const epub = { ...pages, kind: 'epub' as const, pages: [] };
  const cfi = { v: 1, type: 'cfi', cfi: 'epubcfi(/6/4!/4/2)', totalProgression: 0.4, filter: 'neutral@1' };

  // req: EF-LEC-007
  it('is taken as the engine of its book can read it, with the closed fields only', () => {
    // the server also stores `page` (counted from 1) for the progress view: the engine never sees it
    expect(usableLocator({ v: 1, type: 'page', index: 2, count: 4, page: 3 }, pages)).toEqual({ v: 1, type: 'page', index: 2, count: 4 });
    expect(usableLocator({ ...cfi, extra: 'x' }, epub)).toEqual(cfi);
  });

  // req: EF-LEC-007
  it.each([
    ['nothing', null],
    ['a string', 'page 2'],
    ['another version', { v: 2, type: 'page', index: 1, count: 4 }],
    ['a book whose pages changed', { v: 1, type: 'page', index: 1, count: 5 }],
    ['an index out of the book', { v: 1, type: 'page', index: 4, count: 4 }],
    ['a negative index', { v: 1, type: 'page', index: -1, count: 4 }],
    ['a fractional index', { v: 1, type: 'page', index: 1.5, count: 4 }],
    ['the place of an EPUB in a book of pages', cfi]
  ])('is refused for a book of pages: %s', (_name, raw) => {
    expect(usableLocator(raw, pages)).toBeNull();
  });

  // req: EF-LEC-007
  it.each([
    ['a page in an EPUB', { v: 1, type: 'page', index: 1, count: 4 }],
    ['a cfi that is not one', { ...cfi, cfi: 'javascript:1' }],
    ['a progression out of range', { ...cfi, totalProgression: 1.5 }],
    ['a missing filter', { ...cfi, filter: undefined }]
  ])('is refused for an EPUB: %s', (_name, raw) => {
    expect(usableLocator(raw, epub)).toBeNull();
  });
});
