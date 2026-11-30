import { render, screen, within } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

vi.mock('$app/state', () => ({ page: { params: { id: 'W1' }, data: {} as Record<string, unknown> } }));

const BASE = 'http://shelfhold.test';
const server = setupServer();

const sheet = (over: Record<string, unknown> = {}) => ({
  work_id: 'W1',
  title: 'Le verger',
  kind: 'book',
  authors: ['Jules Verne'],
  summary: 'Un conte court.',
  cover_hash: null,
  edition_id: 'E1',
  read_unit_id: 'U1',
  ...over
});
const unit = (id: string, readable: boolean, state = 'unread') => ({
  id,
  number: id === 'U1' ? '1' : '2',
  title: null,
  kind: 'book',
  track: 'main',
  volume_id: null,
  added_at: '2026-11-01T00:00:00Z',
  read_state: state,
  readable
});
const publication = {
  carrier_id: 'C1',
  carrier_type: 'content',
  expires_at: '2026-11-18T12:10:00Z',
  kind: 'pages',
  language: 'fr',
  number: '1',
  package: null,
  pages: [{ index: 0, href: '/content/T/p1.jpg', media_type: 'image/jpeg' }],
  reading_direction: 'ltr',
  scope: 'full',
  spine: [],
  title: 'Le verger'
};

function serve(role: string, answer: Record<string, unknown>, units = [unit('U1', true)], resuming = false) {
  server.use(
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'U', nav: [], role })),
    http.get(`${BASE}/api/v1/works/W1`, () => HttpResponse.json(answer)),
    http.get(`${BASE}/api/v1/editions/E1/units`, () => HttpResponse.json({ edition_id: 'E1', items: units, total: units.length, limit: 50, offset: 0 })),
    http.get(`${BASE}/api/reader/continue`, () =>
      HttpResponse.json({ items: resuming ? [{ work_id: 'W1', state: 'in_progress' }] : [] })
    ),
    http.get(`${BASE}/api/reader/unit/U1/publication`, () => HttpResponse.json(publication))
  );
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Sheet of a book', () => {
  // req: EF-USR-015
  it('shows the book to a member with its authors, its summary, its volumes and a way to read', async () => {
    serve('member', sheet());
    render(Page);
    expect(await screen.findByRole('heading', { level: 1, name: 'Le verger' })).toBeInTheDocument();
    expect(screen.getAllByText('Jules Verne').length).toBeGreaterThan(0); // the byline, and the cover
    expect(screen.getByText('Un conte court.')).toBeInTheDocument();
    expect(screen.getByText('Livre')).toBeInTheDocument();
    const read = await screen.findByRole('link', { name: 'Lire' });
    expect(read).toHaveAttribute('href', '/lire/unit/U1?from=W1');
    expect(screen.queryByText(/Fiche d’administration/)).toBeNull();
    expect(screen.queryByText('Ce livre n’a pas encore de fichier lisible.')).toBeNull();
    expect(await screen.findByRole('list', { name: 'Chapitres' })).toBeInTheDocument();
  });

  // req: EF-USR-015
  it('says « Reprendre » when a reading is under way', async () => {
    serve('member', sheet(), [unit('U1', true, 'in_progress')], true);
    render(Page);
    expect(await screen.findByRole('link', { name: 'Reprendre' })).toHaveAttribute('href', '/lire/unit/U1?from=W1');
  });

  // req: EF-USR-015
  it('says in a plain sentence that nothing can be read yet, and offers no reading', async () => {
    serve('member', sheet({ read_unit_id: null }), [unit('U1', false)]);
    render(Page);
    expect(await screen.findByText('Ce livre n’a pas encore de fichier lisible.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lire' })).toBeNull();
  });

  // req: EF-USR-015
  it('says so too when the server has a unit but the reader refuses to open it', async () => {
    serve('member', sheet());
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, () =>
        HttpResponse.json({ type: '/api/v1/problems/no_readable_copy', title: 'x', status: 409, code: 'no_readable_copy' }, { status: 409 })
      )
    );
    render(Page);
    expect(await screen.findByText('Ce livre n’a pas encore de fichier lisible.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lire' })).toBeNull();
  });

  // req: EF-USR-015
  it('lists the chapters as plain text, their progress kept, when nothing of the book can be opened', async () => {
    serve('member', sheet(), [unit('U1', true, 'in_progress')], true);
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, () =>
        HttpResponse.json({ type: '/api/v1/problems/no_readable_copy', title: 'x', status: 409, code: 'no_readable_copy' }, { status: 409 })
      )
    );
    render(Page);
    expect(await screen.findByText('Ce livre n’a pas encore de fichier lisible.')).toBeInTheDocument();
    expect(screen.getByText('Vous pouvez le signaler à la personne qui administre la bibliothèque.')).toBeInTheDocument();
    const chapters = await screen.findByRole('list', { name: 'Chapitres' });
    expect(within(chapters).queryByRole('link')).toBeNull();
    expect(within(chapters).getByText('En cours')).toBeInTheDocument();
  });

  // req: EF-USR-015, ENF-SEC-010
  it('tells a child to ask a parent when the book is not ready', async () => {
    serve('child', sheet({ read_unit_id: null, edition_id: null }));
    render(Page);
    expect(await screen.findByText('Ce livre n’est pas encore prêt. Demande à un parent.')).toBeInTheDocument();
    expect(screen.queryByText(/administration/i)).toBeNull();
  });

  // req: EF-USR-015
  it('keeps for the administrator, and for nobody else, a link to the administration sheet', async () => {
    serve('admin', sheet());
    render(Page);
    expect(await screen.findByRole('link', { name: 'Fiche d’administration' })).toHaveAttribute('href', '/serie/E1');
  });

  // req: EF-USR-015, ENF-SEC-010
  it('answers a book the profile may not see like one that does not exist', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'U', nav: [], role: 'child' })),
      http.get(`${BASE}/api/reader/continue`, () => HttpResponse.json({ items: [] })),
      http.get(`${BASE}/api/v1/works/W1`, () =>
        HttpResponse.json({ type: '/api/v1/problems/not_found', title: 'Introuvable', status: 404, code: 'not_found' }, { status: 404 })
      )
    );
    render(Page);
    expect(await screen.findByText('Introuvable')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lire' })).toBeNull();
  });
});
