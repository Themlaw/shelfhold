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
const listing = (items: unknown[]) => http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items }));
const LIBRARIES = [row('gutenberg'), row('wikisource'), row('standardebooks')];
const opdsRow = (over: Record<string, unknown> = {}) =>
  row('opds', { kind: 'catalog', family_proposed: false, has_settings: true, ...over });
const settings = (values: Record<string, unknown>) => ({
  fields: [], values, secrets: {}, cookies: { set: false, fingerprint: null }, warnings: []
});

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
  it('says there is no catalogue of one’s own, and offers to add one here, with the free libraries off', async () => {
    server.use(listing([...LIBRARIES, opdsRow({ state: 'off' })]), http.get(`${BASE}/api/v1/sources/opds/settings`, () => HttpResponse.json(settings({ auth: 'none' }))));
    render(Page);
    expect(await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Ajouter un catalogue OPDS' }).length).toBeGreaterThan(0);
    // the free libraries are in the same list, each with its switch, off by default
    for (const name of [/Gutenberg/, /Wikisource/, /Standard Ebooks/]) {
      expect(screen.getByRole('switch', { name: new RegExp(`Activer .*${name.source}`) })).not.toBeChecked();
    }
  });

  // req: EF-UX-001
  it('draws nothing of the form until « Ajouter » is pressed, and nothing more while typing', async () => {
    server.use(listing([...LIBRARIES, opdsRow()]), http.get(`${BASE}/api/v1/sources/opds/settings`, () => HttpResponse.json(settings({}))));
    render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' });
    expect(screen.queryByLabelText(/Adresse du catalogue/)).toBeNull();
    await user.click(screen.getAllByRole('button', { name: 'Ajouter un catalogue OPDS' })[0]!);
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
  it('saves the catalogue, sends the secret once, switches it on and looks whether it answers', async () => {
    const calls: string[] = [];
    let patch: unknown = null;
    let secret: unknown = null;
    server.use(
      listing([...LIBRARIES, opdsRow()]),
      http.get(`${BASE}/api/v1/sources/opds/settings`, () => HttpResponse.json(settings({}))),
      http.patch(`${BASE}/api/v1/sources/opds/settings`, async ({ request }) => {
        patch = await request.json();
        calls.push('settings');
        return HttpResponse.json(settings({}));
      }),
      http.put(`${BASE}/api/v1/sources/opds/secrets/password`, async ({ request }) => {
        secret = await request.json();
        calls.push('secret');
        return HttpResponse.json({ set: true, fingerprint: 'ab12' });
      }),
      http.put(`${BASE}/api/v1/sources/opds/active`, async ({ request }) => {
        calls.push(`active:${JSON.stringify(await request.json())}`);
        return HttpResponse.json({ key: 'opds', active: true });
      }),
      http.get(`${BASE}/api/v1/sources/opds/search`, () => (calls.push('search'), HttpResponse.json({ items: [], next: null })))
    );
    const { container } = render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' });
    await user.click(screen.getAllByRole('button', { name: 'Ajouter un catalogue OPDS' })[0]!);
    await user.type(await screen.findByLabelText(/Nom du catalogue/), 'Ma Calibre');
    await user.type(screen.getByLabelText(/Adresse du catalogue/), 'https://calibre.example/opds');
    await user.click(screen.getByRole('radio', { name: /Identifiant et mot de passe/ }));
    await user.type(screen.getByRole('textbox', { name: /^Identifiant/ }), 'lecteur');
    await user.type(screen.getByLabelText('Mot de passe'), 'un-mot-de-passe-long');
    await user.click(screen.getByRole('button', { name: 'Enregistrer le catalogue' }));
    expect(await screen.findByText('Le catalogue est enregistré et activé.')).toBeInTheDocument();
    expect(patch).toEqual({ values: { label: 'Ma Calibre', base_url: 'https://calibre.example/opds', auth: 'basic', username: 'lecteur' } });
    expect(secret).toEqual({ value: 'un-mot-de-passe-long' });
    expect(calls).toEqual(['settings', 'secret', 'active:{"active":true}', 'search']);
    expect(container.innerHTML).not.toContain('un-mot-de-passe-long');
  });

  // req: EF-UX-001
  it('refuses a badly written address under its field before anything is sent', async () => {
    let calls = 0;
    server.use(
      listing([...LIBRARIES, opdsRow()]),
      http.get(`${BASE}/api/v1/sources/opds/settings`, () => HttpResponse.json(settings({}))),
      http.patch(`${BASE}/api/v1/sources/opds/settings`, () => (calls += 1, HttpResponse.json(settings({}))))
    );
    render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 3, name: 'Aucun catalogue OPDS' });
    await user.click(screen.getAllByRole('button', { name: 'Ajouter un catalogue OPDS' })[0]!);
    await user.type(await screen.findByLabelText(/Adresse du catalogue/), 'calibre.example');
    await user.click(screen.getByRole('button', { name: 'Enregistrer le catalogue' }));
    expect(await screen.findByText(/Cette adresse n’est pas valide/)).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  // req: EF-UX-001
  it('lists the catalogue held, with its switch, and keeps the free libraries below', async () => {
    server.use(
      listing([...LIBRARIES, opdsRow({ state: 'ok', active: true })]),
      http.get(`${BASE}/api/v1/sources/opds/settings`, () =>
        HttpResponse.json(settings({ label: 'Ma Calibre', base_url: 'https://calibre.example/opds', auth: 'api_key_header' }))
      )
    );
    render(Page);
    expect(await screen.findByText('Ma Calibre')).toBeInTheDocument();
    expect(screen.getByText('https://calibre.example/opds')).toBeInTheDocument();
    expect(screen.getByRole('switch', { name: 'Activer Ma Calibre' })).toBeChecked();
    expect(screen.getByText(/clé d’API/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Ajouter un catalogue OPDS' })).toBeNull(); // one at a time
    expect(screen.getByText(/un catalogue OPDS à la fois/)).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('switches a free library on and off, asking the fresh password where the server wants it', async () => {
    let active = false;
    let attempts = 0;
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json({ items: [row('gutenberg', { active, state: active ? 'ok' : 'off' }), row('wikisource'), row('standardebooks'), opdsRow()] })
      ),
      http.get(`${BASE}/api/v1/sources/opds/settings`, () => HttpResponse.json(settings({}))),
      http.put(`${BASE}/api/v1/sources/gutenberg/active`, async ({ request }) => {
        attempts += 1;
        const body = (await request.json()) as { active: boolean };
        active = body.active;
        return HttpResponse.json({ key: 'gutenberg', active });
      })
    );
    render(Page);
    const user = userEvent.setup();
    const toggle = await screen.findByRole('switch', { name: /Activer Project Gutenberg/ });
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    expect(await screen.findByText(/Project Gutenberg.* est activé\./)).toBeInTheDocument();
    expect(attempts).toBe(1);
    expect(within(screen.getByRole('switch', { name: /Activer Project Gutenberg/ }).closest('li')!).getByText('Répond')).toBeInTheDocument();
  });

  // req: EF-SRC-014
  it('shows the refusal to a role the server refuses, never an empty list', async () => {
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json({ type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' }, { status: 403 })
      )
    );
    render(Page);
    expect(await screen.findByRole('heading', { name: /hors de votre portée/ })).toBeInTheDocument();
    expect(screen.queryByRole('switch')).toBeNull();
  });
});
