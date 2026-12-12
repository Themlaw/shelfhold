import { render, screen, waitFor, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import { goto } from '$app/navigation';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const hash = (n: number) => n.toString(16).padStart(64, '0');
const SERIES_A = { id: '01SERIESAAAAAAAAAAAAAAAAAA', title: 'Saga claire' };
const SERIES_B = { id: '01SERIESBBBBBBBBBBBBBBBBBB', title: 'Saga lointaine' };
const SERIES = [SERIES_A, SERIES_B];
const SHELF = { id: '01SHELFAAAAAAAAAAAAAAAAAAA', name: 'Famille', max_age_rating: 13 };

const work = (n: number) => ({
  work_id: `W${n}`,
  title: `Titre ${n}`,
  kind: 'manga',
  edition_id: `E${n}`,
  cover_hash: hash(n)
});
const me = (role: string) => http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'U', nav: [], role }));
let shelvesAsked = 0;
const shelves = (items: unknown[] | null) =>
  http.get(`${BASE}/api/v1/shelves`, () => {
    shelvesAsked += 1;
    return items
      ? HttpResponse.json({ items, since: 'x', removed: [] })
      : HttpResponse.json({ type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' }, { status: 403 });
  });
const seen: URL[] = [];
const works = (answer: (url: URL) => Record<string, unknown>) =>
  http.get(`${BASE}/api/v1/works`, ({ request }) => {
    const url = new URL(request.url);
    seen.push(url);
    return HttpResponse.json(answer(url) as never);
  });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => {
  shelvesAsked = 0;
  vi.mocked(goto).mockClear();
  server.resetHandlers();
  seen.length = 0;
});
afterAll(() => server.close());

describe('Library screen', () => {
  // req: EF-SRC-039
  it('test_series_filters_per_shelf_and_series', async () => {
    const user = userEvent.setup();
    server.use(
      me('admin'),
      shelves([SHELF]),
      works((url) => {
        const filtered = url.searchParams.has('series_id') || url.searchParams.has('shelf_id');
        return {
          items: filtered ? [work(1)] : [work(1), work(2), work(3)],
          total: filtered ? 1 : 3,
          series: url.searchParams.get('facets') === 'true' ? SERIES : null,
          since: 's',
          removed: []
        };
      })
    );
    render(Page);
    expect(await screen.findByText('3 livres')).toBeInTheDocument();
    expect(seen[0]?.searchParams.get('facets')).toBe('true');
    expect(seen[0]?.searchParams.has('series_id')).toBe(false);

    await user.selectOptions(screen.getByLabelText('Série'), SERIES_A.id);
    await waitFor(() => expect(seen.at(-1)?.searchParams.get('series_id')).toBe(SERIES_A.id));
    expect(seen.at(-1)?.searchParams.has('facets')).toBe(false); // the choices are kept
    expect(await screen.findByText('1 livre')).toBeInTheDocument();
    expect(within(screen.getByRole('list', { name: 'Couvertures' })).getAllByRole('listitem')).toHaveLength(1);

    await user.selectOptions(screen.getByLabelText('Étagère'), SHELF.id);
    await waitFor(() => expect(seen.at(-1)?.searchParams.get('shelf_id')).toBe(SHELF.id));
    expect(seen.at(-1)?.searchParams.get('series_id')).toBe(SERIES_A.id);
  });

  // req: EF-SRC-039, EF-USR-006
  it('shows a child no shelf filter, no error and no link to the administration sheet', async () => {
    server.use(
      me('child'),
      shelves(null),
      works(() => ({ items: [work(1), work(2)], total: 2, series: [SERIES_A], since: 's', removed: [] }))
    );
    render(Page);
    expect(await screen.findByText('2 livres')).toBeInTheDocument();
    expect(screen.queryByLabelText('Étagère')).toBeNull();
    expect(shelvesAsked).toBe(0); // the shelves are the administrator's: a child is not made to provoke a refusal on every visit
    expect(screen.getByLabelText('Série')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    // her saved selections, and the sheet of each book: never the administration sheet
    const hrefs = screen.queryAllByRole('link').map((l) => l.getAttribute('href') ?? '');
    // a child is offered no saved searches (a grown-up's form: states, genres, languages, days)
    expect(hrefs.filter((h) => h.endsWith('/selections'))).toHaveLength(0);
    expect(screen.queryByRole('link', { name: /recherches gardées|Sélections enregistrées/ })).toBeNull();
    expect(screen.getByText('Tous tes livres, rangés par série.')).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/Sélections enregistrées|ce profil/);
    expect(hrefs.filter((h) => h.startsWith('/oeuvre/'))).toEqual(['/oeuvre/W1', '/oeuvre/W2']);
    expect(hrefs.some((h) => h.startsWith('/serie/'))).toBe(false);
    expect(screen.getByRole('heading', { name: 'Titre 1', level: 2 })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Titre 2', level: 2 })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Titre 3' })).toBeNull();
  });

  // req: EF-BIB-020, ENF-PERF-004
  it('draws a page of covers from thumbnails only, and each card opens the sheet of its book', async () => {
    server.use(
      me('admin'),
      shelves([]),
      works(() => ({ items: Array.from({ length: 24 }, (_, i) => work(i + 1)), total: 24, series: [], since: 's', removed: [] }))
    );
    const { container } = render(Page);
    expect(await screen.findByText('24 livres')).toBeInTheDocument();
    const images = [...container.querySelectorAll('img')];
    expect(images).toHaveLength(24);
    for (const img of images) {
      expect(img.getAttribute('src')).toMatch(/^\/api\/v1\/thumbnails\/[0-9a-f]{64}\/320$/);
    }
    expect(screen.getByRole('link', { name: 'Titre 5' })).toHaveAttribute('href', '/oeuvre/W5');
  });

  // req: EF-UX-008
  it('offers an action, not a dead end, when there is nothing to show', async () => {
    server.use(me('member'), shelves(null), works(() => ({ items: [], total: 0, series: [], since: 's', removed: [] })));
    render(Page);
    expect(await screen.findByText('Aucune Œuvre à afficher')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Chercher un livre' })).toHaveAttribute('href', '/chercher');
  });

  // req: EF-UX-003
  it('shows the server problem when the list is refused', async () => {
    server.use(
      me('member'),
      shelves(null),
      http.get(`${BASE}/api/v1/works`, () =>
        HttpResponse.json({ type: '/api/v1/problems/resync_required', title: 'Rechargez', status: 409, code: 'resync_required' }, { status: 409 })
      )
    );
    render(Page);
    expect(await screen.findByRole('alert')).toHaveTextContent('Rechargez');
  });

  // req: EF-BIB-020
  it('composes the cover under the picture and names the author and the kind under the title', async () => {
    server.use(
      me('member'),
      shelves(null),
      works(() => ({
        items: [{ ...work(1), author: 'Jules Verne', kind: 'manga' }, { ...work(2), cover_hash: null }],
        total: 2,
        series: [],
        since: 's',
        removed: []
      }))
    );
    const { container } = render(Page);
    expect(await screen.findByText('2 livres')).toBeInTheDocument();
    // every volume has its composed cover, with or without a picture over it
    expect(container.querySelectorAll('.cover[data-family]')).toHaveLength(2);
    expect(container.querySelectorAll('.cover[data-image="pending"]')).toHaveLength(1);
    expect(screen.getAllByText('Jules Verne').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Manga').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Auteur inconnu').length).toBeGreaterThan(0);
  });

  // req: EF-BIB-020
  it('sorts, switches to a list, and reflects the view in the address', async () => {
    const user = userEvent.setup();
    server.use(
      me('admin'),
      shelves([SHELF]),
      works(() => ({ items: [work(1), work(2)], total: 2, series: SERIES, since: 's', removed: [] }))
    );
    render(Page);
    expect(await screen.findByText('2 livres')).toBeInTheDocument();
    expect(seen[0]?.searchParams.get('sort')).toBe('title');

    await user.selectOptions(screen.getByLabelText('Trier par'), 'recent');
    await waitFor(() => expect(seen.at(-1)?.searchParams.get('sort')).toBe('recent'));
    expect(goto).toHaveBeenLastCalledWith(expect.stringMatching(/\?tri=recent$/), expect.anything());

    await user.click(screen.getByLabelText('Liste'));
    expect(goto).toHaveBeenLastCalledWith(expect.stringMatching(/\?tri=recent&vue=liste$/), expect.anything());
    expect(screen.getByRole('list', { name: 'Couvertures' }).tagName).toBe('UL');
    expect(screen.getByRole('link', { name: 'Titre 2' })).toHaveAttribute('href', '/oeuvre/W2');
    // the cover opens the sheet too, as a target that is no second stop of the keyboard
    const covers = screen.getAllByRole('link', { hidden: true }).filter((l) => l.getAttribute('aria-hidden') === 'true');
    expect(covers.map((l) => l.getAttribute('href'))).toEqual(['/oeuvre/W1', '/oeuvre/W2']);
    expect(covers.every((l) => l.getAttribute('tabindex') === '-1')).toBe(true);
  });

  // req: EF-SRC-039
  it.each(['member', 'child'])('never asks a %s for the shelves, which are the administrator\'s', async (role) => {
    server.use(me(role), shelves(null), works(() => ({ items: [work(1)], total: 1, series: [], since: 's', removed: [] })));
    render(Page);
    expect(await screen.findByText('1 livre')).toBeInTheDocument();
    expect(shelvesAsked).toBe(0);
    expect(screen.queryByLabelText('Étagère')).toBeNull();
  });

  // req: EF-SRC-039
  it('still asks the administrator for the shelves, to filter by one', async () => {
    server.use(me('admin'), shelves([SHELF]), works(() => ({ items: [work(1)], total: 1, series: [], since: 's', removed: [] })));
    render(Page);
    expect(await screen.findByLabelText('Étagère')).toBeInTheDocument();
    expect(shelvesAsked).toBe(1);
  });

  // req: EF-SRC-039
  it('shows each active filter as a chip that clears itself', async () => {
    const user = userEvent.setup();
    server.use(
      me('admin'),
      shelves([SHELF]),
      works((url) => ({
        items: [work(1)],
        total: 1,
        series: url.searchParams.get('facets') === 'true' ? SERIES : null,
        since: 's',
        removed: []
      }))
    );
    render(Page);
    expect(await screen.findByText('1 livre')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Série'), SERIES_A.id);
    const chip = await screen.findByRole('button', { name: /Série : Saga claire/ });
    expect(goto).toHaveBeenLastCalledWith(expect.stringContaining(`?series=${SERIES_A.id}`), expect.anything());
    await user.click(chip);
    await waitFor(() => expect(seen.at(-1)?.searchParams.has('series_id')).toBe(false));
    expect(screen.queryByRole('button', { name: /Série : Saga claire/ })).toBeNull();
  });

  // req: EF-BIB-020
  it('appends a whole block per "show more", up to the last book of the list', async () => {
    const user = userEvent.setup();
    const ALL = 450;
    server.use(
      me('member'),
      shelves(null),
      works((url) => {
        const offset = Number(url.searchParams.get('offset') ?? 0);
        const limit = Number(url.searchParams.get('limit') ?? 0);
        return {
          items: Array.from({ length: Math.max(0, Math.min(limit, ALL - offset)) }, (_, i) =>
            work(offset + i + 1)
          ),
          total: ALL,
          series: [],
          since: 's',
          removed: []
        };
      })
    );
    render(Page);
    expect(await screen.findByText('Livres 1 à 27 sur 450')).toBeInTheDocument();
    // the first screen is whole rows of the nine columns the grid falls back to, and no more
    expect(seen[0]?.searchParams.get('limit')).toBe('27');
    expect(seen[0]?.searchParams.get('offset')).toBe('0');

    await user.click(screen.getByRole('button', { name: 'Afficher plus de livres' }));
    expect(await screen.findByText('Livres 1 à 54 sur 450')).toBeInTheDocument();
    // what is shown stays: only the missing block is asked for, from where the grid stops
    expect(seen.at(-1)?.searchParams.get('offset')).toBe('27');
    expect(seen.at(-1)?.searchParams.get('limit')).toBe('27');
    expect(goto).toHaveBeenLastCalledWith(expect.stringMatching(/\?page=2$/), expect.anything());

    for (let click = 2; click < 17; click += 1) {
      await user.click(screen.getByRole('button', { name: 'Afficher plus de livres' }));
      await waitFor(() => expect(seen.at(-1)?.searchParams.get('offset')).toBe(String(click * 27)));
    }
    // the four hundred and fiftieth book is reached, and the list says there is nothing after it
    expect((await screen.findAllByText('Titre 450', undefined, { timeout: 20000 })).length).toBeGreaterThan(0);
    expect(screen.getByText('Livres 1 à 450 sur 450')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Afficher plus de livres' })).toBeNull();
    // every slice is whole rows and follows the previous one: no cap, no half row, no hole
    const slices = seen.map((url) => Number(url.searchParams.get('limit')));
    expect(slices.every((size) => size % 9 === 0)).toBe(true);
    expect(seen.map((url) => Number(url.searchParams.get('offset')))).toEqual(
      seen.map((_, i) => i * 27)
    );
    // seventeen blocks rendered one after the other: longer than the default five seconds on a CI runner
  }, 60_000);

  // req: EF-SRC-039
  it('searches the list by q after a pause, and says so with the query when nothing matches', async () => {
    const user = userEvent.setup();
    server.use(
      me('admin'),
      shelves([]),
      works((url) => {
        const q = url.searchParams.get('q');
        return q === 'zzz'
          ? { items: [], total: 0, series: null, since: 's', removed: [] }
          : { items: [work(1), work(2)], total: 2, series: [], since: 's', removed: [] };
      })
    );
    render(Page);
    await screen.findByText('2 livres');
    expect(seen[0]?.searchParams.has('q')).toBe(false);
    await user.type(screen.getByRole('searchbox', { name: 'Rechercher dans la bibliothèque' }), 'zzz');
    await waitFor(() => expect(seen.at(-1)?.searchParams.get('q')).toBe('zzz'));
    // one request for the whole word, not one per letter
    expect(seen.filter((u) => u.searchParams.has('q'))).toHaveLength(1);
    expect(await screen.findByText('Aucune Œuvre pour ce filtre')).toBeInTheDocument();
    expect(screen.getByText(/zzz/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Effacer' }));
    await screen.findByText('2 livres');
    expect(seen.at(-1)?.searchParams.has('q')).toBe(false);
  });

  // req: EF-USR-006
  it('gives every card of every role a link to the sheet of its book, readable or not', async () => {
    for (const role of ['admin', 'member', 'child']) {
      server.use(
        me(role),
        shelves(null),
        works(() => ({
          items: [{ ...work(1), read_unit_id: 'U1' }, { ...work(2), read_unit_id: null }],
          total: 2, series: [], since: 's', removed: []
        }))
      );
      const { unmount } = render(Page);
      await screen.findByText('2 livres');
      const hrefs = screen.getAllByRole('link').map((l) => l.getAttribute('href'));
      expect(hrefs).toContain('/oeuvre/W1');
      expect(hrefs).toContain('/oeuvre/W2'); // no file to read: the card still leads somewhere
      expect(hrefs.some((h) => h?.startsWith('/lire/') || h?.startsWith('/serie/'))).toBe(false);
      unmount();
    }
  });

  // req: EF-BIB-020
  it('lets the administrator list the titles to check, and opens each on its administration sheet', async () => {
    const user = userEvent.setup();
    server.use(
      me('admin'),
      shelves([SHELF]),
      works((url) =>
        url.searchParams.get('check') === 'titles'
          ? { items: [{ ...work(7), title: 'IMG' }], total: 1, series: [], since: 's', removed: [] }
          : { items: [work(1), work(2)], total: 2, series: [], since: 's', removed: [] }
      )
    );
    render(Page);
    await screen.findByText('2 livres');
    await user.click(screen.getByRole('button', { name: 'Titres à vérifier' }));
    await screen.findByText('1 livre');
    expect(seen.at(-1)?.searchParams.get('check')).toBe('titles');
    expect(screen.getByRole('link', { name: /IMG/ })).toHaveAttribute('href', '/serie/E7');
    expect(screen.getByTestId('check-titles-hint')).toHaveTextContent(/titre/);
  });

  // req: EF-BIB-020
  it('offers the titles to check to the administrator only', async () => {
    for (const role of ['member', 'child']) {
      server.use(me(role), shelves(null), works(() => ({ items: [work(1)], total: 1, series: [], since: 's', removed: [] })));
      const { unmount } = render(Page);
      await screen.findByText('1 livre');
      expect(screen.queryByRole('button', { name: 'Titres à vérifier' })).toBeNull();
      unmount();
    }
  });
});
