import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const go = vi.hoisted(() => vi.fn());
vi.mock('$app/navigation', () => ({ goto: go }));
vi.mock('$app/state', () => ({ page: { url: new URL('http://shelfhold.test/sources/ajouter') } }));

const BASE = 'http://shelfhold.test';
const SECRET = ['synthetic', 'suwayomi', 'pw', '0046'].join('-');
const server = setupServer();
const row = (key: string, over: Record<string, unknown> = {}) => ({
  key, kind: 'library', state: 'ok', code: null, since: null, loaded: true, active: true, family: false,
  family_proposed: false, reason: null, auth_mode: null, base_url: null, roles_unverified: false, has_settings: false, ...over
});
const listing = (items: unknown[]) => http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items }));
const problem = (status: number, extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé.', status, code: 'x', ...extra }, { status });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  go.mockReset();
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Add a source', () => {
  // req: EF-SRC-001
  it('proposes the internal Docker address and explains why', async () => {
    server.use(listing([]));
    render(Page);
    expect(await screen.findByLabelText(/Adresse de Suwayomi/)).toHaveValue('http://suwayomi:4567');
    expect(screen.getByText(/évite le proxy et l'authentification/)).toBeInTheDocument();
  });

  // req: EF-SRC-001
  it('tests the connection without adding anything, then adds it and opens its sheet', async () => {
    server.use(listing([]));
    const seen: string[] = [];
    let added: Record<string, unknown> | null = null;
    server.use(
      http.post(`${BASE}/api/v1/sources/suwayomi/test`, async ({ request }) => {
        seen.push('test');
        expect(request.headers.get('x-csrf-token')).toBe('tok123');
        return HttpResponse.json({ auth_mode: 'basic_auth', roles_unverified: false, blocking_filters: [] });
      }),
      http.post(`${BASE}/api/v1/sources`, async ({ request }) => {
        seen.push('add');
        added = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: 'suwayomi' }, { status: 201 });
      })
    );
    const { container } = render(Page);
    const user = userEvent.setup();
    await screen.findByLabelText(/Adresse de Suwayomi/);
    await user.click(screen.getByRole('radio', { name: /Authentification de base/ }));
    await user.type(screen.getByLabelText(/Nom d'utilisateur/), 'svc');
    await user.type(screen.getByLabelText(/Mot de passe/), SECRET);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    expect(await screen.findByText(/Suwayomi répond/)).toBeInTheDocument();
    expect(seen).toEqual(['test']);
    await user.click(screen.getByRole('button', { name: 'Ajouter Suwayomi' }));
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith('/sources/suwayomi'));
    expect(added).toMatchObject({ kind: 'suwayomi', url: 'http://suwayomi:4567', secret: `svc:${SECRET}`, fix_suwayomi_settings: false });
    expect(container.innerHTML).not.toContain(SECRET);
  });

  // req: EF-SRC-001
  it('asks for the password in place and sends the same add again', async () => {
    server.use(listing([]));
    let attempts = 0;
    server.use(
      http.post(`${BASE}/api/v1/sources`, () => {
        attempts += 1;
        return attempts === 1
          ? problem(401, { code: 'reauth_required', reauth_methods: ['password'] })
          : HttpResponse.json({ id: 'suwayomi' }, { status: 201 });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () => HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' }))
    );
    render(Page);
    const user = userEvent.setup();
    await screen.findByLabelText(/Adresse de Suwayomi/);
    await user.click(screen.getByRole('button', { name: 'Ajouter Suwayomi' }));
    await user.type(await screen.findByLabelText('Mot de passe'), 'portail');
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith('/sources/suwayomi'));
    expect(attempts).toBe(2);
  });

  // req: EF-SRC-001
  it('shows the refusal of the server and wipes the password', async () => {
    server.use(listing([]));
    server.use(http.post(`${BASE}/api/v1/sources`, () => problem(502, { code: 'source.unreachable', title: 'Suwayomi ne répond pas.' })));
    render(Page);
    const user = userEvent.setup();
    await screen.findByLabelText(/Adresse de Suwayomi/);
    await user.click(screen.getByRole('radio', { name: /Authentification de base/ }));
    await user.type(screen.getByLabelText(/Nom d'utilisateur/), 'svc');
    await user.type(screen.getByLabelText(/Mot de passe/), SECRET);
    await user.click(screen.getByRole('button', { name: 'Ajouter Suwayomi' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Suwayomi ne répond pas.');
    expect(screen.getByLabelText(/Mot de passe/)).toHaveValue('');
    expect(go).not.toHaveBeenCalled();
  });

  // req: EF-SRC-008, D13
  it('shows the free libraries as switches: the family one only for an active library', async () => {
    let marked: unknown = null;
    server.use(
      listing([row('gutenberg'), row('wikisource', { active: false, state: 'off' })]),
      http.put(`${BASE}/api/v1/setup/sources/family`, async ({ request }) => {
        marked = await request.json();
        return HttpResponse.json({ family: ['gutenberg'] });
      })
    );
    render(Page);
    const user = userEvent.setup();
    const sw = await screen.findByRole('switch', { name: /Chercher dans Project Gutenberg.* pour la famille/ });
    expect(screen.queryByRole('switch', { name: /Wikisource/ })).toBeNull();
    // a library that is off says so in words: never the name of a setting
    expect(screen.getAllByText(/Pas encore disponible sur votre installation/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/SHELFHOLD_/)).toBeNull();
    await user.click(sw);
    await vi.waitFor(() => expect(marked).toEqual({ source_keys: ['gutenberg'] }));
  });

  // req: EF-SRC-001
  it('says Suwayomi is already added instead of showing the form again', async () => {
    server.use(listing([row('suwayomi', { kind: 'service' })]));
    render(Page);
    expect(await screen.findByText('Suwayomi est déjà ajouté.')).toBeInTheDocument();
    expect(screen.queryByLabelText(/Adresse de Suwayomi/)).toBeNull();
  });
});
