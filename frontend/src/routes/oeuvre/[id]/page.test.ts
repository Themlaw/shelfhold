import { render, screen, waitFor, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import { notices } from '#lib/ui/toast.svelte.ts';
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
  title: null as string | null,
  kind: 'book',
  track: 'main',
  volume_id: null,
  added_at: '2026-11-01T00:00:00Z',
  read_state: state,
  readable
});
let askedProgress = 0;
let marks = { favorite: false, followed: false };
let stored: Record<string, unknown>[] = [];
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

function serve(role: string, answer: Record<string, unknown>, units = [unit('U1', true), unit('U2', true)], resuming = false) {
  server.use(
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'U', nav: [], role })),
    http.get(`${BASE}/api/v1/works/W1`, () => HttpResponse.json(answer)),
    http.get(`${BASE}/api/v1/editions/E1/units`, () => HttpResponse.json({ edition_id: 'E1', items: units, total: units.length, limit: 50, offset: 0 })),
    http.get(`${BASE}/api/reader/editions/E1/progress`, () => {
      askedProgress += 1;
      return HttpResponse.json({
        edition_id: 'E1',
        progress: resuming
          ? { unit_id: 'U1', number: '4', unit_title: null, state: 'in_progress', percent: 0.5, device: null, last_read_at: '2026-11-30T10:00:00Z', read_count: 3 }
          : null
      });
    }),
    http.get(`${BASE}/api/v1/me/state/W1`, () => HttpResponse.json({ work_id: 'W1', followed: marks.followed, favorite: marks.favorite, read_at: null, stamp: null })),
    http.put(`${BASE}/api/v1/me/state/W1`, async ({ request }) => {
      const body = (await request.json()) as Partial<typeof marks>;
      marks = { ...marks, ...body };
      stored.push(body);
      return HttpResponse.json({ work_id: 'W1', ...marks, read_at: null, stamp: null });
    }),
    http.get(`${BASE}/api/reader/unit/U1/access`, () => HttpResponse.json(publication))
  );
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  askedProgress = 0;
  marks = { favorite: false, followed: false };
  stored = [];
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Sheet of a book', () => {
  // req: EF-BIB-005
  it('names a chapter titled by its file « Chapitre 4,5 », and keeps a real title', async () => {
    serve('child', sheet(), [
      { ...unit('U1', true), number: '4.5', title: 'Le verger c004.5' },
      { ...unit('U2', true), number: '5', title: 'La récolte' }
    ]);
    render(Page);
    const toc = await screen.findByRole('list', { name: 'Chapitres' });
    await within(toc).findByText('Chapitre 4,5');
    expect(within(toc).getByText('4,5')).toBeInTheDocument();
    expect(within(toc).getByText('La récolte')).toBeInTheDocument();
    expect(toc.textContent).not.toMatch(/c004|4\.5/);
  });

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
    expect(screen.queryByText('Ce livre n’a pas encore de fichier que Shelfhold sait lire.')).toBeNull();
    expect(await screen.findByRole('list', { name: 'Chapitres' })).toBeInTheDocument();
  });

  // req: EF-USR-015
  it('says where to resume when a reading is under way, from the progress of this book, never a list of every series', async () => {
    serve('member', sheet(), [unit('U1', true, 'in_progress'), unit('U2', true)], true);
    render(Page);
    expect(await screen.findByRole('link', { name: 'Reprendre au chapitre 4 (50 %)' })).toHaveAttribute('href', '/lire/unit/U1?from=W1');
    expect(askedProgress).toBe(1);
  });

  // req: EF-USR-015
  it('says how far the reading went on the button, and plainly « Reprendre (n %) » for a lone book', async () => {
    serve('member', sheet(), [unit('U1', true, 'in_progress')], true);
    render(Page);
    expect(await screen.findByRole('link', { name: 'Reprendre (50 %)' })).toHaveAttribute('href', '/lire/unit/U1?from=W1');
  });

  // req: EF-USR-015
  it('between two chapters (the last one touched is finished), offers to continue at the next one not read', async () => {
    serve('member', sheet(), [unit('U1', true, 'read'), unit('U2', true)]);
    server.use(
      http.get(`${BASE}/api/reader/editions/E1/progress`, () =>
        HttpResponse.json({
          edition_id: 'E1',
          progress: { unit_id: 'U1', number: '1', unit_title: null, state: 'read', percent: 1, device: null, last_read_at: '2026-11-30T10:00:00Z', read_count: 1 }
        })
      ),
      http.get(`${BASE}/api/reader/unit/U2/access`, () => HttpResponse.json(publication))
    );
    render(Page);
    expect(await screen.findByRole('link', { name: 'Continuer au chapitre 2' })).toHaveAttribute('href', '/lire/unit/U2?from=W1');
  });

  // req: EF-USR-015
  it('says in a plain sentence that nothing can be read yet, and offers no reading', async () => {
    serve('member', sheet({ read_unit_id: null }), [unit('U1', false)]);
    render(Page);
    expect(await screen.findByText('Ce livre n’a pas encore de fichier que Shelfhold sait lire.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lire' })).toBeNull();
  });

  // req: EF-USR-015
  it('says so too when the server has a unit but the reader refuses to open it', async () => {
    serve('member', sheet());
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/access`, () =>
        HttpResponse.json({ type: '/api/v1/problems/no_readable_copy', title: 'x', status: 409, code: 'no_readable_copy' }, { status: 409 })
      )
    );
    render(Page);
    expect(await screen.findByText('Ce livre n’a pas encore de fichier que Shelfhold sait lire.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lire' })).toBeNull();
  });

  // req: EF-USR-015
  it('speaks of a lone book as a book: no chapters list, nothing said of a series', async () => {
    serve('member', sheet(), [unit('U1', true)]);
    render(Page);
    expect(await screen.findByRole('link', { name: 'Lire' })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Mettre de côté' })).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Chapitres' })).toBeNull();
    expect(screen.queryByText('Chapitres')).toBeNull();
  });

  // req: EF-USR-015
  it('tells the administrator what to do when no file is readable, instead of sending her to herself', async () => {
    serve('admin', sheet({ read_unit_id: null }), [unit('U1', false)]);
    render(Page);
    expect(await screen.findByText(/Aucun fichier n’est encore téléchargé/)).toBeInTheDocument();
    expect(screen.queryByText(/Parlez-en à la personne qui administre/)).toBeNull();
    expect(screen.getByRole('link', { name: 'Ouvrir la fiche d’administration' })).toHaveAttribute('href', '/serie/E1');
  });

  // req: EF-USR-015
  it('lists the chapters as plain text, their progress kept, when nothing of the book can be opened', async () => {
    serve('member', sheet({ kind: 'manga' }), [unit('U1', true, 'in_progress')], true);
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/access`, () =>
        HttpResponse.json({ type: '/api/v1/problems/no_readable_copy', title: 'x', status: 409, code: 'no_readable_copy' }, { status: 409 })
      )
    );
    render(Page);
    expect(await screen.findByText('Ce livre n’a pas encore de fichier que Shelfhold sait lire.')).toBeInTheDocument();
    expect(screen.getByText('Parlez-en à la personne qui administre la bibliothèque.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /signaler/i })).toBeNull(); // no promise of a button that does not exist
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

  // req: EF-EXP-046, EF-USR-006
  it('tells the administrator that a book on no shelf reaches no child, and files it on the shelf its kind proposes', async () => {
    let shelf: string | null = null;
    const filed: unknown[] = [];
    serve('admin', sheet());
    server.use(
      http.get(`${BASE}/api/v1/editions/E1/sheet`, () =>
        HttpResponse.json({ edition_id: 'E1', work_id: 'W1', shelf_id: shelf, shelf_name: shelf ? 'Livres' : null, bindings: [], followed: false })
      ),
      http.get(`${BASE}/api/v1/shelves`, () => HttpResponse.json({ items: [{ id: 'S1', name: 'Livres', max_age_rating: 0 }] })),
      http.post(`${BASE}/api/v1/editions/E1/shelf`, async ({ request }) => {
        filed.push(await request.json());
        shelf = 'S1';
        return HttpResponse.json({ filed: true, reason: null });
      })
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByText('Ce livre n’est rangé sur aucune étagère : aucun enfant ne le voit, même classé pour son âge.')).toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Étagère de ce livre' }), 'Selon le type de série');
    await user.click(screen.getByRole('button', { name: 'Ranger ici' }));
    expect(await screen.findByText('Le livre est rangé.')).toBeInTheDocument();
    expect(filed).toEqual([{ shelf_id: null }]);
    expect(await screen.findByText('Rangé sur l’étagère « Livres ».')).toBeInTheDocument();
  });

  // req: EF-EXP-046, EF-BIB-055
  it('says in a sentence why a shelf for children refuses a book nobody rated', async () => {
    serve('admin', sheet());
    server.use(
      http.get(`${BASE}/api/v1/editions/E1/sheet`, () =>
        HttpResponse.json({ edition_id: 'E1', work_id: 'W1', shelf_id: null, shelf_name: null, bindings: [], followed: false })
      ),
      http.get(`${BASE}/api/v1/shelves`, () => HttpResponse.json({ items: [{ id: 'S2', name: 'Famille', max_age_rating: 13 }] })),
      http.post(`${BASE}/api/v1/editions/E1/shelf`, () => HttpResponse.json({ filed: false, reason: 'unrated_edition' }))
    );
    render(Page);
    const user = userEvent.setup();
    await screen.findByRole('option', { name: 'Famille' });
    await user.selectOptions(screen.getByRole('combobox', { name: 'Étagère de ce livre' }), 'Famille');
    await user.click(screen.getByRole('button', { name: 'Ranger ici' }));
    expect(await screen.findByText('Cette étagère est réservée aux enfants : classez d’abord ce livre dans « À classer ».')).toBeInTheDocument();
    expect(screen.queryByText('Le livre est rangé.')).toBeNull();
  });

  // req: EF-USR-015, ENF-SEC-010
  it('answers a book the profile may not see like one that does not exist', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'U', nav: [], role: 'child' })),
      http.get(`${BASE}/api/v1/works/W1`, () =>
        HttpResponse.json({ type: '/api/v1/problems/not_found', title: 'Introuvable', status: 404, code: 'not_found' }, { status: 404 })
      )
    );
    render(Page);
    expect(await screen.findByText('Introuvable')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lire' })).toBeNull();
  });

  // req: EF-USR-007
  it('lets a member mark the book as a favourite and follow it, for herself, and says so on the button', async () => {
    serve('member', sheet());
    const user = userEvent.setup();
    render(Page);
    await user.click(await screen.findByRole('button', { name: 'Ajouter aux favoris' }));
    expect(await screen.findByRole('button', { name: 'Retirer des favoris' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Mettre de côté' }));
    expect(await screen.findByRole('button', { name: 'Ne plus mettre de côté' })).toBeInTheDocument();
    expect(stored).toEqual([{ favorite: true }, { followed: true }]);
    await user.click(screen.getByRole('button', { name: 'Retirer des favoris' }));
    expect(await screen.findByRole('button', { name: 'Ajouter aux favoris' })).toBeInTheDocument();
    expect(stored.at(-1)).toEqual({ favorite: false });
  });

  // req: EF-USR-007
  it('tells the two marks apart in a sentence each, and answers each click with a notice that points to the favourites page', async () => {
    serve('member', sheet());
    const user = userEvent.setup();
    render(Page);
    expect(await screen.findByText(/« Mettre de côté » garde la série sous la main pour plus tard/)).toBeInTheDocument();
    expect(screen.getByText(/Le cœur marque les livres que vous aimez/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Mettre de côté' }));
    await screen.findByRole('button', { name: 'Ne plus mettre de côté' });
    expect(notices.current).toMatchObject({ title: 'Série mise de côté', action: { label: 'Voir mes favoris', href: '/favoris' } });
    await user.click(screen.getByRole('button', { name: 'Ajouter aux favoris' }));
    await screen.findByRole('button', { name: 'Retirer des favoris' });
    expect(notices.current?.title).toBe('Ajouté à vos favoris');
  });

  // req: EF-USR-007, EF-USR-006
  it('shows the marks already kept, and offers them to a child too, in her words', async () => {
    marks = { favorite: true, followed: false };
    serve('child', sheet());
    const user = userEvent.setup();
    render(Page);
    expect(await screen.findByRole('button', { name: 'Retirer des favoris' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Mettre de côté' })).toBeNull(); // her words are not an adult's
    expect(screen.getByText('« Garder pour plus tard » garde la série sous la main pour la lire une autre fois.')).toBeInTheDocument();
    // one sentence per mark: none sends from one button to the other, and the favourite is a heart
    expect(document.body.textContent).not.toMatch(/met la série de côté|Tu la retrouves/);
    expect(screen.getByRole('button', { name: 'Retirer des favoris' }).querySelector('[data-icon="heart"]')).not.toBeNull();
    expect(document.body.textContent).not.toMatch(/suivi|Suivre/);
    await user.click(screen.getByRole('button', { name: 'Garder pour plus tard' }));
    expect(await screen.findByRole('button', { name: 'Ne plus garder pour plus tard' })).toBeInTheDocument();
    expect(notices.current?.title).toBe('Série gardée pour plus tard');
    expect(stored.at(-1)).toEqual({ followed: true }); // the same mark as an adult's
  });

  // req: EF-USR-007
  it('says in plain words when a mark could not be kept, and leaves the button as it was', async () => {
    serve('member', sheet());
    server.use(
      http.put(`${BASE}/api/v1/me/state/W1`, () =>
        HttpResponse.json({ type: '/api/v1/problems/server_error', title: 'Panne', status: 500, code: 'server_error' }, { status: 500 })
      )
    );
    const user = userEvent.setup();
    render(Page);
    await user.click(await screen.findByRole('button', { name: 'Ajouter aux favoris' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Votre choix n’a pas pu être enregistré. Réessayez.'));
    expect(screen.getByRole('button', { name: 'Ajouter aux favoris' })).toBeInTheDocument();
  });

  // req: EF-USR-007
  it('shows no mark at all while the server has not given them (a book it hides is the same answer as an absent one)', async () => {
    serve('member', sheet());
    server.use(http.get(`${BASE}/api/v1/me/state/W1`, () => HttpResponse.json({ title: 'Introuvable', status: 404, code: 'not_found' }, { status: 404 })));
    render(Page);
    await screen.findByRole('heading', { level: 1, name: 'Le verger' });
    expect(screen.queryByRole('button', { name: /favoris|Suivre/ })).toBeNull();
  });
});
