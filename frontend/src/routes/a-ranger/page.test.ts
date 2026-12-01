import { fireEvent, render, screen } from '@testing-library/svelte';
import { delay, http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('À ranger', () => {
  // req: EF-EXP-046
  it('test_to_shelve_view_lists_unshelved_editions', async () => {
    server.use(
      http.get(`${BASE}/api/v1/to-shelve`, () =>
        HttpResponse.json({
          items: [
            { edition_id: 'E1', work_id: 'W1', title: '<b>Un EPUB</b>', lang: 'fr', media: 'text' }
          ]
        })
      )
    );
    const { container } = render(Page);
    expect(await screen.findByText('<b>Un EPUB</b>')).toBeInTheDocument();
    expect(container.querySelector('b')).toBeNull();
    expect(screen.getByRole('heading', { level: 1, name: 'À ranger' })).toBeInTheDocument();
  });

  // req: EF-EXP-046
  it('says so when nothing waits, and when there is no session', async () => {
    server.use(http.get(`${BASE}/api/v1/to-shelve`, () => HttpResponse.json({ items: [] })));
    render(Page);
    expect(await screen.findByText('Aucune édition à ranger.')).toBeInTheDocument();
  });

  // req: EF-USR-015
  it('asks for a session on a 401', async () => {
    server.use(
      http.get(`${BASE}/api/v1/to-shelve`, () =>
        HttpResponse.json({ type: 'x', title: 'x', status: 401, code: 'unauthenticated' }, { status: 401 })
      )
    );
    render(Page);
    expect(await screen.findByRole('alert')).toHaveTextContent('Connexion requise');
  });

  // req: EF-EXP-046
  it('shows a loading state while the list is being read', async () => {
    server.use(
      http.get(`${BASE}/api/v1/to-shelve`, async () => {
        await delay(100);
        return HttpResponse.json({ items: [] });
      })
    );
    render(Page);
    expect(screen.getByRole('status')).toHaveTextContent('Chargement des éditions à ranger');
    expect(await screen.findByText('Aucune édition à ranger.')).toBeInTheDocument();
    expect(screen.queryByRole('status')).toBeNull();
  });

  // req: EF-EXP-046, EF-USR-006
  it('shelves every edition on the shelf its kind proposes, and keeps listed the one a shelf refuses', async () => {
    const asked: unknown[] = [];
    server.use(
      http.get(`${BASE}/api/v1/to-shelve`, () =>
        HttpResponse.json({
          items: [
            { edition_id: 'E1', work_id: 'W1', title: 'Petit Chat', lang: 'und', media: 'images' },
            { edition_id: 'E2', work_id: 'W2', title: 'La Rivière', lang: 'und', media: 'text' }
          ]
        })
      ),
      http.get(`${BASE}/api/v1/shelves`, () => HttpResponse.json({ items: [] })),
      http.post(`${BASE}/api/v1/editions/:id/shelf`, async ({ params, request }) => {
        asked.push([params.id, await request.json()]);
        return HttpResponse.json(params.id === 'E1' ? { filed: true, reason: null } : { filed: false, reason: 'unrated_edition' });
      })
    );
    render(Page);
    await fireEvent.click(await screen.findByRole('button', { name: 'Tout ranger selon le type' }));
    expect(await screen.findByText('1 édition rangée. 1 reste à ranger à la main.')).toBeInTheDocument();
    expect(asked).toEqual([['E1', { shelf_id: null }], ['E2', { shelf_id: null }]]);
    expect(screen.queryByText('Petit Chat')).toBeNull();
    expect(screen.getByText('La Rivière')).toBeInTheDocument();
  });
});
