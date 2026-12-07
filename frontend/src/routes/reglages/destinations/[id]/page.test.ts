import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const which = vi.hoisted(() => ({ id: 'T1' }));
vi.mock('$app/state', () => ({ page: { get params() { return { id: which.id }; } } }));

const BASE = 'http://shelfhold.test';
const KEY = ['synthetic', 'kavita', 'key', '0046'].join('-');
const server = setupServer();
const target = (over: Record<string, unknown> = {}) => ({
  id: 'T1', name: 'kavita', kind: 'kavita', partitioning: 'none', url: 'http://kavita:5000', account: 'reader-admin',
  key_expires_at: '2027-02-11T09:00:00Z', waiting_state: null, version: '0.9.1', roots: [], shelves: ['Manga'], ...over
});
let shelves: { id: string; name: string }[] = [];
const serve = (targets: unknown[], bindings: unknown[] = [], stats: Record<string, unknown> | null = null) =>
  server.use(
    http.get(`${BASE}/api/v1/targets`, () => HttpResponse.json({ items: targets })),
    http.get(`${BASE}/api/v1/destinations`, () => HttpResponse.json({ items: bindings })),
    http.get(`${BASE}/api/v1/shelves`, () => HttpResponse.json({ items: shelves, since: 's', removed: [] })),
    http.get(`${BASE}/api/v1/health/page`, () =>
      stats ? HttpResponse.json({ stats }) : HttpResponse.json({}, { status: 500 })
    )
  );
const problem = (status: number, extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé.', status, code: 'x', ...extra }, { status });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  which.id = 'T1';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Reader sheet', () => {
  // req: EF-UX-001
  it('shows where the reader is, its account, when its key ends and which shelves go there', async () => {
    serve([target()]);
    render(Page);
    expect(await screen.findByText('http://kavita:5000')).toBeInTheDocument();
    expect(screen.getByText('reader-admin')).toBeInTheDocument();
    expect(screen.getByText(/Étagères envoyées ici : Manga/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ouvrir Kavita' })).toHaveAttribute('href', 'http://kavita:5000/settings#clients');
  });

  // req: EF-UX-001
  it('says whether the books arrived, and offers to send now', async () => {
    let runs = 0;
    serve([target()], [], { units_exported: 0, arrivals_pending: 0, human_interventions: {} });
    server.use(
      http.post(`${BASE}/api/v1/jobs/run`, () => (runs += 1, HttpResponse.json({ queued: true }, { status: 202 })))
    );
    render(Page);
    expect(await screen.findByText('Rien n\'a encore été envoyé.')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Envoyer maintenant' }));
    expect(await screen.findByText(/L'envoi est demandé/)).toBeInTheDocument();
    expect(runs).toBe(1);
  });

  // req: EF-UX-001
  it('says why nothing leaves when the linked shelf holds no book, with the way to shelve them', async () => {
    serve([target({ shelves: ['Adultes'], shelf_books: { Adultes: 0 }, unshelved_books: 12 })], [], {
      units_exported: 0, arrivals_pending: 0, human_interventions: {}
    });
    const first = render(Page);
    expect(await screen.findByText(/Aucun livre n’est rangé sur l’étagère « Adultes »/)).toBeInTheDocument();
    expect(screen.getByText(/12 livres attendent d’être rangés/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ranger mes livres' })).toHaveAttribute('href', '/a-ranger');
    first.unmount();
    serve([target({ shelves: ['Adultes'], shelf_books: { Adultes: 0 }, unshelved_books: 0 })], [], {
      units_exported: 0, arrivals_pending: 0, human_interventions: {}
    });
    render(Page);
    expect(await screen.findByRole('link', { name: 'Importer des livres' })).toHaveAttribute('href', '/import');
  });

  // req: EF-UX-001
  it('counts what was sent, and says to link a shelf when none is', async () => {
    serve([target()], [], { units_exported: 3, arrivals_pending: 1, human_interventions: {} });
    const first = render(Page);
    expect(await screen.findByText(/3 fichiers déposés dans le dossier de votre lecteur ; 1 n'est pas encore visible dans le lecteur/)).toBeInTheDocument();
    first.unmount();
    serve([target({ shelves: [] })], [], { units_exported: 0, arrivals_pending: 0, human_interventions: {} });
    render(Page);
    expect(await screen.findByText(/Aucune étagère n'est liée à Kavita/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Lier une étagère' })).toHaveAttribute('href', '#shelf-h');
  });

  // req: EF-UX-001
  it('says which folders to compare when the reader has not seen the files for over an hour', async () => {
    const roots = [{ local: '/library/Manga', remote: '/manga/Manga' }];
    serve([target({ roots })], [], {
      units_exported: 8, arrivals_pending: 8, oldest_arrival_wait_s: 7200, human_interventions: {}
    });
    const first = render(Page);
    expect(await screen.findByText('Kavita ne voit pas encore ces fichiers')).toBeInTheDocument();
    expect(screen.getByText(/dossier « \/manga\/Manga » côté Kavita correspond au dossier « \/library\/Manga »/)).toBeInTheDocument();
    first.unmount();
    // a short wait is a scan in progress, not a wrong folder: nothing is said
    serve([target({ roots })], [], {
      units_exported: 8, arrivals_pending: 8, oldest_arrival_wait_s: 120, human_interventions: {}
    });
    render(Page);
    expect(await screen.findByText(/8 fichiers déposés/)).toBeInTheDocument();
    expect(screen.queryByText('Kavita ne voit pas encore ces fichiers')).not.toBeInTheDocument();
  });

  // req: EF-UX-001
  it('offers the proposed « Livres » shelf as the one to link, ready for one click, when the instance holds it', async () => {
    shelves = [
      { id: 'S1', name: 'Manga' },
      { id: 'S2', name: 'Livres' }
    ];
    let body: unknown = null;
    serve([target({ shelves: [] })]);
    server.use(
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ shelf_id: 'S2', destination_id: 'D1', created: false }, { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByLabelText('Étagère à lier')).toHaveValue('Livres');
    await user.click(screen.getByRole('button', { name: 'Lier cette étagère' }));
    expect(await screen.findByText(/Étagère liée/)).toBeInTheDocument();
    expect(body).toEqual({ name: 'Livres', target: 'kavita', max_age: 'keep', subpath: 'Livres' });
    shelves = [];
  });

  // req: EF-UX-001
  it('offers to link a shelf that already exists before making a new one, and warns of a near name', async () => {
    shelves = [
      { id: 'S1', name: 'Manga' },
      { id: 'S2', name: 'Livres' }
    ];
    let body: unknown = null;
    serve([target({ shelves: ['Livres'] })]);
    server.use(
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ shelf_id: 'S1', destination_id: 'D1', created: true }, { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { name: 'Lier une étagère qui existe déjà' })).toBeInTheDocument();
    const pick = screen.getByLabelText('Étagère à lier');
    expect(within(pick).queryByRole('option', { name: 'Livres' })).not.toBeInTheDocument(); // already linked
    await user.selectOptions(pick, 'Manga');
    await user.click(screen.getByRole('button', { name: 'Lier cette étagère' }));
    expect(await screen.findByText(/Étagère liée/)).toBeInTheDocument();
    expect(body).toEqual({ name: 'Manga', target: 'kavita', max_age: 'keep', subpath: 'Manga' });
    // « Mangas » next to « Manga » is the same shelf in a person's mind
    const name = screen.getByLabelText("Nom de l'étagère");
    await user.clear(name);
    await user.type(name, 'Mangas');
    expect(screen.getByText(/Une étagère « Manga » existe déjà/)).toBeInTheDocument();
    shelves = [];
  });

  // req: EF-UX-001
  it('rechecks and reconnects', async () => {
    const calls: string[] = [];
    serve([target()]);
    server.use(
      http.post(`${BASE}/api/v1/targets/T1/recheck`, () => (calls.push('recheck'), HttpResponse.json({ cleared: [], denied: [] }))),
      http.post(`${BASE}/api/v1/targets/T1/reconnect`, () => (calls.push('reconnect'), HttpResponse.json({ ok: true })))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Revérifier' }));
    expect(await screen.findByText('Lecteur revérifié.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Reconnecter' }));
    expect(await screen.findByText('Lecteur reconnecté.')).toBeInTheDocument();
    expect(calls).toEqual(['recheck', 'reconnect']);
  });

  // req: EF-UX-001, EF-USR-022
  it('renews the key from a pasted key after the password is asked in place, and wipes it', async () => {
    let attempts = 0;
    const bodies: unknown[] = [];
    serve([target()]);
    server.use(
      http.post(`${BASE}/api/v1/targets/T1/rotate-key`, async ({ request }) => {
        bodies.push(await request.json());
        return ++attempts === 1
          ? problem(401, { code: 'reauth_required', reauth_methods: ['password'] })
          : HttpResponse.json({ ok: true });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () => HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' }))
    );
    const { container } = render(Page);
    const user = userEvent.setup();
    // the renewal asks its way first: the key field appears once the way is answered
    await user.click(await screen.findByRole('radio', { name: /^J'ai une clé Kavita/ }));
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await user.type(screen.getByLabelText('Clé Kavita'), KEY);
    await user.click(screen.getByRole('button', { name: 'Renouveler' }));
    await user.type(await screen.findByLabelText('Mot de passe'), 'portail');
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    expect(await screen.findByText('La clé a été renouvelée.')).toBeInTheDocument();
    expect(bodies).toEqual([{ api_key: KEY }, { api_key: KEY }]); // sent again once the session is fresh
    expect(attempts).toBe(2);
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-UX-001
  it('renews the key with the account password in the second mode', async () => {
    let body: unknown = null;
    serve([target()]);
    server.use(http.post(`${BASE}/api/v1/targets/T1/rotate-key`, async ({ request }) => ((body = await request.json()), HttpResponse.json({ ok: true }))));
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('radio', { name: /^J'ai un compte et son mot de passe/ }));
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await user.type(screen.getByLabelText('Mot de passe Kavita'), 'hunter2');
    await user.click(screen.getByRole('button', { name: 'Renouveler' }));
    expect(await screen.findByText('La clé a été renouvelée.')).toBeInTheDocument();
    expect(body).toEqual({ password: 'hunter2' });
  });

  // req: EF-UX-001, EF-UX-002
  it('makes a shelf linked to this Kavita, as `shelf create --target --subpath` does', async () => {
    const bodies: unknown[] = [];
    serve([target({ name: 'salon' })]);
    server.use(
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ shelf_id: 'S1', destination_id: 'D1', created: true }, { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    const folder = await screen.findByLabelText("Dossier de l'étagère");
    await user.clear(folder);
    await user.type(folder, '../x');
    expect(screen.getByRole('button', { name: "Créer l'étagère et la lier à Kavita" })).toHaveAttribute('aria-disabled', 'true');
    await user.clear(folder);
    await user.type(folder, 'romans');
    await user.click(screen.getByRole('button', { name: "Créer l'étagère et la lier à Kavita" }));
    expect(await screen.findByText('Étagère créée et liée à Kavita.')).toBeInTheDocument();
    expect(bodies).toEqual([{ name: 'Livres', target: 'salon', max_age: '18+', subpath: 'romans' }]);
  });

  // req: EF-UX-001
  it('offers no key rotation for a folder, and says which folder it is', async () => {
    serve([target({ kind: 'cwa', url: null, account: null, key_expires_at: null, roots: [{ local: '/library/depot', remote: '/ingest' }] })]);
    render(Page);
    expect(await screen.findByText('/library/depot')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Renouveler' })).toBeNull();
    expect(screen.queryByRole('button', { name: "Créer l'étagère et la lier à Kavita" })).toBeNull();
  });

  // req: EF-UX-001
  it('turns the progress sync of a binding on or off', async () => {
    let sent: unknown = null;
    serve([target()], [{ id: 'D1', shelf_name: 'Manga', target_id: 'T1', sync_progress: false, can_sync_progress: true }]);
    server.use(http.post(`${BASE}/api/v1/destinations/D1/sync-progress`, async ({ request }) => ((sent = await request.json()), HttpResponse.json({ destination_id: 'D1', sync_progress: true }))));
    render(Page);
    await userEvent.setup().click(await screen.findByRole('switch'));
    expect(await screen.findByText('Synchronisation enregistrée.')).toBeInTheDocument();
    expect(sent).toEqual({ enabled: true });
  });

  // req: EF-UX-001
  it('says the reader does not exist, with the way back', async () => {
    which.id = 'nope';
    serve([target()]);
    render(Page);
    expect(await screen.findByText("Ce lecteur n'existe pas")).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour aux lecteurs' })).toHaveAttribute('href', '/reglages/destinations');
  });
});
