// « Mes favoris et séries suivies » (EF-USR-007): the marks of the sheet of a book, found again.
import { render, screen, within } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

const mark = (work_id: string, favorite: boolean, followed: boolean) => ({ work_id, favorite, followed, read_at: null, stamp: null });
const sheet = (work_id: string, title: string) => ({
  work_id, title, kind: 'book', authors: ['Jules Verne'], summary: null, cover_hash: null, edition_id: 'E1', read_unit_id: 'U1'
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('favourites and followed series', () => {
  // req: EF-USR-007
  it('lists the favourites and the followed series of the profile, each opening its sheet; a book whose sheet is refused is left out', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me/state`, () =>
        HttpResponse.json({ items: [mark('W1', true, false), mark('W2', false, true), mark('W3', true, true), mark('W4', false, false), mark('W5', true, false)] })
      ),
      http.get(`${BASE}/api/v1/works/:id`, ({ params }) => {
        const titles: Record<string, string> = { W1: 'Le verger', W2: 'La rivière', W3: 'Le phare' };
        const title = titles[String(params.id)];
        return title ? HttpResponse.json(sheet(String(params.id), title)) : HttpResponse.json({ title: 'x', status: 404, code: 'not_found' }, { status: 404 });
      })
    );
    render(Page);
    const favourites = await screen.findByRole('list', { name: 'Mes favoris' });
    expect(within(favourites).getAllByRole('heading').map((h) => h.textContent)).toEqual(['Le verger', 'Le phare']);
    const followed = screen.getByRole('list', { name: 'Séries suivies' });
    expect(within(followed).getAllByRole('heading').map((h) => h.textContent)).toEqual(['La rivière', 'Le phare']);
    expect(within(favourites).getByRole('link', { name: 'Le verger' })).toHaveAttribute('href', '/oeuvre/W1');
  });

  // req: EF-USR-007
  it('with nothing marked, says how to mark a book and offers the library', async () => {
    server.use(http.get(`${BASE}/api/v1/me/state`, () => HttpResponse.json({ items: [] })));
    render(Page);
    expect(await screen.findByText('Aucun favori ni série suivie pour l’instant')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Parcourir la bibliothèque' })).toHaveAttribute('href', '/bibliotheque');
  });
});
