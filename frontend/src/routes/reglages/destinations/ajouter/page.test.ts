import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const go = vi.hoisted(() => vi.fn());
const address = vi.hoisted(() => ({ url: new URL('http://shelfhold.test/reglages/destinations/ajouter') }));
vi.mock('$app/navigation', () => ({ goto: go }));
vi.mock('$app/state', () => ({ page: { get url() { return address.url; } } }));

const BASE = 'http://shelfhold.test';
const KEY = ['synthetic', 'komga', 'key', '0046'].join('-');
// the journey as the server tells it: every step done unless a test says otherwise, so the screen
// stands alone as a settings page (the frame of the journey is drawn only while readers waits)
const steps = (readers: 'done' | 'todo' = 'done') => ({
  remaining: readers === 'done' ? 0 : 1,
  steps: ['account', 'sources', 'readers', 'shelves', 'devices', 'profiles', 'backup', 'keyring', 'jurisdiction'].map(
    (id) => ({ id, state: id === 'readers' ? readers : 'done' })
  )
});
const server = setupServer(http.get(`${BASE}/api/v1/setup/steps`, () => HttpResponse.json(steps())));
const problem = (status: number, extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé.', status, code: 'x', ...extra }, { status });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  go.mockReset();
  address.url = new URL('http://shelfhold.test/reglages/destinations/ajouter');
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Add a reader', () => {
  // req: EF-UX-001
  it('asks « Avec quoi lisez-vous ? » with every kind, none included', async () => {
    render(Page);
    expect(await screen.findByText('Avec quoi lisez-vous ?', { selector: 'legend' })).toBeInTheDocument();
    for (const name of [/^Kavita/, /^Komga/, /^Calibre-Web Automated/, /^Liseuse Kobo/, /^Un simple dossier/, /^Aucun/]) {
      expect(screen.getByRole('radio', { name })).toBeInTheDocument();
    }
  });

  // req: EF-UX-001
  it('« none » adds nothing and explains the built-in reader, OPDS and Kobo', async () => {
    let calls = 0;
    server.use(http.post(`${BASE}/api/v1/targets/*`, () => (calls += 1, problem(500))));
    render(Page);
    await userEvent.setup().click(await screen.findByRole('radio', { name: /^Aucun/ }));
    expect(screen.getByText(/lecteur intégré de Shelfhold ouvre/)).toBeInTheDocument();
    expect(screen.getByText(/Le flux OPDS donne/)).toBeInTheDocument();
    expect(screen.getByText(/liseuse Kobo se connecte/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Connecter' })).toBeNull();
    expect(calls).toBe(0);
  });

  // req: EF-UX-001
  it('opens on the kind named in the address (?kind=)', () => {
    address.url = new URL('http://shelfhold.test/reglages/destinations/ajouter?kind=komga');
    render(Page);
    expect(screen.getByRole('radio', { name: /^Komga/ })).toBeChecked();
    expect(screen.getByLabelText(/Adresse de Komga/)).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('connects Komga with a key, points to its API keys page, and wipes the key', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets/komga`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: 'T7' }, { status: 201 });
      })
    );
    const { container } = render(Page);
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^Komga/ }));
    await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
    expect(screen.getByRole('link', { name: 'Ouvrir Komga' })).toHaveAttribute('href', 'http://komga:25600/account/api-keys');
    await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
    await user.click(screen.getByRole('button', { name: 'Connecter' }));
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith('/reglages/destinations/T7'));
    expect(sent).toEqual({ name: 'komga', url: 'http://komga:25600', api_key: KEY });
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-UX-001
  it('keeps the pasted Kavita key after a refusal, so that it can be corrected and sent again', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets`, () =>
        problem(502, { code: 'target.exchange_failed', reason: 'key_login_unavailable' })
      )
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^Kavita/ }));
    await user.type(screen.getByLabelText(/Adresse de Kavita/), 'http://kavita:5000');
    await user.click(screen.getByRole('button', { name: /Valider l.adresse/ }));
    // the way is a question of its own: the key field appears only once it is answered
    await user.click(screen.getByRole('radio', { name: /^J'ai une clé Kavita/ }));
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await user.type(screen.getByLabelText(/Clé Kavita/), KEY);
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await user.click(screen.getByLabelText(/j'ai compris/));
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect((screen.getByLabelText(/Clé Kavita/) as HTMLInputElement).value).toBe(KEY);
    expect(screen.getByRole('button', { name: 'Connecter Kavita' })).not.toBeDisabled();
  });

  // req: EF-UX-001
  it('stands in the frame of the journey while the reader step waits, alone once it is done', async () => {
    server.use(http.get(`${BASE}/api/v1/setup/steps`, () => HttpResponse.json(steps('todo'))));
    const { unmount } = render(Page);
    expect(await screen.findByText('Sommaire')).toBeInTheDocument();
    unmount();
    render(Page);
    await screen.findByText('Avec quoi lisez-vous ?', { selector: 'legend' });
    expect(screen.queryByText('Sommaire')).toBeNull();
  });

  // req: EF-UX-001, EF-USR-022
  it('asks for the password in place for Komga (reserved action) and sends the same call again', async () => {
    let attempts = 0;
    server.use(
      http.post(`${BASE}/api/v1/targets/komga`, () =>
        ++attempts === 1
          ? problem(401, { code: 'reauth_required', reauth_methods: ['password'] })
          : HttpResponse.json({ id: 'T7' }, { status: 201 })
      ),
      http.post(`${BASE}/api/v1/auth/reauth`, () => HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' }))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^Komga/ }));
    await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
    await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
    await user.click(screen.getByRole('button', { name: 'Connecter' }));
    await user.type(await screen.findByLabelText('Mot de passe'), 'portail');
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith('/reglages/destinations/T7'));
    expect(attempts).toBe(2);
  });

  // req: EF-UX-001
  it('adds a Calibre-Web Automated folder: shows the compose block, sends the one-row map', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets/cwa`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: 'T8' }, { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^Calibre-Web Automated/ }));
    await user.type(screen.getByLabelText(/Dossier vu par Shelfhold/), '/library/depot');
    await user.type(screen.getByLabelText(/vu par le lecteur/), '/cwa-ingest');
    expect(screen.getByText(/À ajouter dans votre fichier compose/)).toBeInTheDocument();
    expect(screen.getByText(/\.\/depot-cwa:\/library\/depot/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Ajouter' }));
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith('/reglages/destinations/T8'));
    expect(sent).toEqual({ name: 'cwa', path_map: [{ local: '/library/depot', remote: '/cwa-ingest', mode: 'rw' }] });
  });

  // req: EF-UX-001
  it('refuses a relative folder before anything is sent', async () => {
    let calls = 0;
    server.use(http.post(`${BASE}/api/v1/targets/native-folder`, () => (calls += 1, problem(500))));
    render(Page);
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^Un simple dossier/ }));
    await user.type(screen.getByLabelText(/Dossier vu par Shelfhold/), 'depot');
    await user.click(screen.getByRole('button', { name: 'Ajouter' }));
    expect(await screen.findByText(/doivent être absolus/)).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  // req: EF-UX-001
  it('shows the refusal of the server for a folder', async () => {
    server.use(http.post(`${BASE}/api/v1/targets/kobo`, () => problem(409, { code: 'target.conflict', title: 'Ce dossier est déjà pris.' })));
    render(Page);
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^Liseuse Kobo/ }));
    await user.type(screen.getByLabelText(/Dossier vu par Shelfhold/), '/library/kobo');
    await user.click(screen.getByRole('button', { name: 'Ajouter' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Ce dossier est déjà pris.');
    expect(go).not.toHaveBeenCalled();
  });
});
