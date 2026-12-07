import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const row = (key: string, over: Record<string, unknown> = {}) => ({
  key, kind: 'library', state: 'off', code: null, since: null, loaded: true, active: false, family: false,
  family_proposed: true, reason: null, auth_mode: null, base_url: null, roles_unverified: false,
  has_settings: false, ...over
});
const LIBRARIES = [row('gutenberg'), row('wikisource'), row('standardebooks')];
const catalogue = (key: string, over: Record<string, unknown> = {}) => ({
  key, label: 'Ma Calibre', base_url: 'https://calibre.example/opds', auth: 'none', username: null,
  secret_set: false, active: true, state: 'ok', code: null, since: null, ...over
});
const SECOND = catalogue('opds-1a2b3c4d', { label: null, base_url: 'http://komga.example:25600/opds', auth: 'basic', username: 'lecteur', secret_set: true, active: false, state: 'off' });
/** the sources and the catalogues of the instance */
const serve = (items: unknown[], libraries: unknown[] = LIBRARIES) => [
  http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items: libraries })),
  http.get(`${BASE}/api/v1/sources/opds/catalogues`, () => HttpResponse.json({ items }))
];

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('OPDS page', () => {
  // req: EF-UX-001
  it('says there is no catalogue, offers « Ajouter » once (in the empty state only), libraries off', async () => {
    server.use(...serve([]));
    render(Page);
    expect(await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Ajouter un catalogue OPDS' })).toHaveLength(1);
    // the free libraries are in the same list: the name in the accessible name, « Coupée » shown
    const gutenberg = screen.getByRole('switch', { name: /^Project Gutenberg.*\s:\sCoupée$/ });
    expect(gutenberg).not.toBeChecked();
    expect(gutenberg.closest('label')).toHaveTextContent('Coupée');
    expect(gutenberg.closest('label')).not.toHaveTextContent('Project Gutenberg');
  });

  // req: EF-UX-001
  it('draws nothing of the form until « Ajouter » is pressed, and nothing more while typing', async () => {
    server.use(...serve([]));
    render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' });
    expect(screen.queryByLabelText(/Adresse du catalogue/)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Ajouter un catalogue OPDS' }));
    const address = await screen.findByLabelText(/Adresse du catalogue/);
    // the account and the key wait for a chosen way: typing the address brings nothing
    expect(screen.queryByRole('textbox', { name: /^Identifiant/ })).toBeNull();
    await user.type(address, 'https://calibre.example/opds');
    expect(screen.queryByRole('textbox', { name: /^Identifiant/ })).toBeNull();
    expect(screen.queryByLabelText(/^Clé d’API/, { selector: 'input:not([type=radio])' })).toBeNull();
    await user.click(screen.getByRole('radio', { name: /Identifiant et mot de passe/ }));
    expect(screen.getByRole('textbox', { name: /^Identifiant/ })).toBeInTheDocument();
  });

  // req: EF-UX-001, ENF-SEC-008
  it('adds a catalogue, sends the secret once and looks whether it answers', async () => {
    const calls: string[] = [];
    let body: unknown = null;
    let secret: unknown = null;
    server.use(
      ...serve([]),
      http.post(`${BASE}/api/v1/sources/opds/catalogues`, async ({ request }) => {
        body = await request.json();
        calls.push('add');
        return HttpResponse.json(catalogue('opds'), { status: 201 });
      }),
      http.put(`${BASE}/api/v1/sources/opds/secrets/password`, async ({ request }) => {
        secret = await request.json();
        calls.push('secret');
        return HttpResponse.json({ set: true, fingerprint: 'ab12' });
      }),
      http.get(`${BASE}/api/v1/sources/opds/search`, () => (calls.push('search'), HttpResponse.json({ items: [], next: null })))
    );
    const { container } = render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' });
    await user.click(screen.getByRole('button', { name: 'Ajouter un catalogue OPDS' }));
    await user.type(await screen.findByLabelText(/Nom du catalogue/), 'Ma Calibre');
    await user.type(screen.getByLabelText(/Adresse du catalogue/), 'https://calibre.example/opds');
    await user.click(screen.getByRole('radio', { name: /Identifiant et mot de passe/ }));
    await user.type(screen.getByRole('textbox', { name: /^Identifiant/ }), 'lecteur');
    await user.type(screen.getByLabelText('Mot de passe'), 'un-mot-de-passe-long');
    await user.click(screen.getByRole('button', { name: 'Enregistrer le catalogue' }));
    expect(await screen.findByText('Le catalogue est enregistré et activé.')).toBeInTheDocument();
    expect(body).toEqual({ label: 'Ma Calibre', base_url: 'https://calibre.example/opds', auth: 'basic', username: 'lecteur' });
    expect(secret).toEqual({ value: 'un-mot-de-passe-long' });
    expect(calls).toEqual(['add', 'secret', 'search']);
    expect(container.innerHTML).not.toContain('un-mot-de-passe-long');
  });

  // req: EF-UX-001
  it('refuses a badly written address under its field before anything is sent', async () => {
    let calls = 0;
    server.use(...serve([]), http.post(`${BASE}/api/v1/sources/opds/catalogues`, () => (calls += 1, HttpResponse.json(catalogue('opds')))));
    render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' });
    await user.click(screen.getByRole('button', { name: 'Ajouter un catalogue OPDS' }));
    await user.type(await screen.findByLabelText(/Adresse du catalogue/), 'calibre.example');
    await user.click(screen.getByRole('button', { name: 'Enregistrer le catalogue' }));
    expect(await screen.findByText(/Cette adresse n’est pas valide/)).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  // req: EF-UX-001
  it('lists every catalogue with its switch, « Modifier » and « Supprimer », and the header offers « Ajouter »', async () => {
    server.use(...serve([catalogue('opds'), SECOND]));
    render(Page);
    expect(await screen.findByText('Ma Calibre')).toBeInTheDocument();
    expect(screen.getByText('komga.example:25600')).toBeInTheDocument(); // no name: the host
    expect(screen.getByRole('switch', { name: /^Ma Calibre\s:\sActive$/ })).toBeChecked();
    expect(screen.getByRole('switch', { name: /^komga\.example:25600\s:\sCoupée$/ })).not.toBeChecked();
    expect(screen.getAllByRole('button', { name: 'Modifier' })).toHaveLength(2);
    expect(screen.getAllByRole('button', { name: 'Supprimer' })).toHaveLength(2);
    expect(screen.getAllByRole('button', { name: 'Ajouter un catalogue OPDS' })).toHaveLength(1);
    expect(screen.queryByRole('heading', { name: 'Aucun catalogue OPDS' })).toBeNull();
  });

  // req: EF-UX-001
  it('switches a catalogue, asking nothing else', async () => {
    let sent: unknown = null;
    let active = false;
    server.use(
      http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items: LIBRARIES })),
      http.get(`${BASE}/api/v1/sources/opds/catalogues`, () => HttpResponse.json({ items: [{ ...SECOND, active }] })),
      http.put(`${BASE}/api/v1/sources/opds-1a2b3c4d/active`, async ({ request }) => {
        sent = await request.json();
        active = true;
        return HttpResponse.json({ key: 'opds-1a2b3c4d', active: true });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('switch', { name: /^komga\.example:25600\s:\sCoupée$/ }));
    expect(await screen.findByText('komga.example:25600 est activé.')).toBeInTheDocument();
    expect(sent).toEqual({ active: true });
    expect(screen.getByRole('switch', { name: /^komga\.example:25600\s:\sActive$/ })).toBeChecked();
  });

  // req: EF-UX-001
  it('edits a catalogue: the form starts from what is held, and a secret left empty is kept', async () => {
    let edited: unknown = null;
    let secrets = 0;
    server.use(
      ...serve([SECOND]),
      http.patch(`${BASE}/api/v1/sources/opds/catalogues/opds-1a2b3c4d`, async ({ request }) => {
        edited = await request.json();
        return HttpResponse.json(SECOND);
      }),
      http.put(`${BASE}/api/v1/sources/opds-1a2b3c4d/secrets/password`, () => (secrets += 1, HttpResponse.json({ set: true }))),
      http.get(`${BASE}/api/v1/sources/opds-1a2b3c4d/search`, () => HttpResponse.json({ items: [], next: null }))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Modifier' }));
    expect(await screen.findByLabelText(/Adresse du catalogue/)).toHaveValue('http://komga.example:25600/opds');
    expect(screen.getByRole('textbox', { name: /^Identifiant/ })).toHaveValue('lecteur');
    await user.type(screen.getByLabelText(/Nom du catalogue/), 'Komga');
    await user.click(screen.getByRole('button', { name: 'Enregistrer les changements' }));
    await screen.findByText('Le catalogue est enregistré et activé.');
    expect(edited).toEqual({ label: 'Komga', base_url: 'http://komga.example:25600/opds', auth: 'basic', username: 'lecteur' });
    expect(secrets).toBe(0);
  });

  // req: EF-UX-001, ENF-SEC-008
  it('deletes a catalogue only after a confirmation', async () => {
    let deleted = 0;
    let items: unknown[] = [catalogue('opds'), SECOND];
    server.use(
      http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items: LIBRARIES })),
      http.get(`${BASE}/api/v1/sources/opds/catalogues`, () => HttpResponse.json({ items })),
      http.delete(`${BASE}/api/v1/sources/opds/catalogues/opds-1a2b3c4d`, () => {
        deleted += 1;
        items = [catalogue('opds')];
        return new HttpResponse(null, { status: 204 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await screen.findByText('Ma Calibre');
    await user.click(screen.getAllByRole('button', { name: 'Supprimer' })[1]!);
    expect(deleted).toBe(0); // nothing is sent by the first press
    const confirm = screen.getByRole('group', { name: 'Supprimer ce catalogue' });
    await user.click(within(confirm).getByRole('button', { name: 'Annuler' }));
    expect(screen.queryByRole('group', { name: 'Supprimer ce catalogue' })).toBeNull();
    await user.click(screen.getAllByRole('button', { name: 'Supprimer' })[1]!);
    await user.click(screen.getByRole('button', { name: 'Supprimer ce catalogue' }));
    expect(await screen.findByText('Le catalogue est supprimé.')).toBeInTheDocument();
    expect(deleted).toBe(1);
    expect(screen.queryByText('komga.example:25600')).toBeNull();
  });

  // req: EF-UX-001
  it('switches a free library on, then says it answers', async () => {
    let active = false;
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json({ items: [row('gutenberg', { active, state: active ? 'ok' : 'off' }), row('wikisource'), row('standardebooks')] })
      ),
      http.get(`${BASE}/api/v1/sources/opds/catalogues`, () => HttpResponse.json({ items: [] })),
      http.put(`${BASE}/api/v1/sources/gutenberg/active`, async ({ request }) => {
        active = ((await request.json()) as { active: boolean }).active;
        return HttpResponse.json({ key: 'gutenberg', active });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('switch', { name: /^Project Gutenberg.*\s:\sCoupée$/ }));
    expect(await screen.findByText(/Project Gutenberg.* est activé\./)).toBeInTheDocument();
    const toggled = screen.getByRole('switch', { name: /^Project Gutenberg.*\s:\sActive$/ });
    expect(within(toggled.closest('li')!).getByText('Répond')).toBeInTheDocument();
  });

  // req: EF-SRC-014
  it('shows the refusal to a role the server refuses, never an empty list', async () => {
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json({ type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' }, { status: 403 })
      ),
      http.get(`${BASE}/api/v1/sources/opds/catalogues`, () =>
        HttpResponse.json({ type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' }, { status: 403 })
      )
    );
    render(Page);
    expect(await screen.findByRole('heading', { name: /hors de votre portée/ })).toBeInTheDocument();
    expect(screen.queryByRole('switch')).toBeNull();
  });
});
