import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const which = vi.hoisted(() => ({ key: 'suwayomi' }));
vi.mock('$app/state', () => ({ page: { get params() { return { kind: which.key }; } } }));

const BASE = 'http://shelfhold.test';
const SECRET = ['synthetic', 'source', 'token', '0046'].join('-');
const server = setupServer();
const row = (key: string, over: Record<string, unknown> = {}) => ({
  key, kind: 'service', state: 'ok', code: null, since: null, loaded: true, active: true, family: false,
  family_proposed: false, reason: null, auth_mode: 'basic_auth', base_url: 'http://suwayomi:4567',
  roles_unverified: false, has_settings: false, ...over
});
const listing = (items: unknown[]) => http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items }));
const problem = (status: number, extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé.', status, code: 'x', ...extra }, { status });
const settings = (over: Record<string, unknown> = {}) => ({
  fields: [
    { name: 'lang', type: 'string', secret: false, title: 'Langue', enum: ['fr', 'en'], default: 'fr', minimum: null, maximum: null },
    { name: 'page_size', type: 'integer', secret: false, title: 'Taille de page', enum: [], default: 20, minimum: 1, maximum: 100 },
    { name: 'api_key', type: 'string', secret: true, title: 'Clé du service', enum: [], default: null, minimum: null, maximum: null }
  ],
  values: { lang: 'fr', page_size: 20 },
  secrets: { api_key: { set: false, fingerprint: null } },
  cookies: { set: false, fingerprint: null },
  warnings: [],
  ...over
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  which.key = 'suwayomi';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Source sheet', () => {
  // req: EF-SRC-014
  it('switches Suwayomi off and on: the name in the accessible name, « Active » or « Coupée » shown', async () => {
    let active = true;
    let sent: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items: [row('suwayomi', { active, state: active ? 'ok' : 'off' })] })),
      http.put(`${BASE}/api/v1/sources/suwayomi/active`, async ({ request }) => {
        sent = await request.json();
        active = (sent as { active: boolean }).active;
        return HttpResponse.json({ key: 'suwayomi', active });
      })
    );
    render(Page);
    const user = userEvent.setup();
    const on = await screen.findByRole('switch', { name: /^Suwayomi\s:\sActive$/ });
    expect(on).toBeChecked();
    expect(on.closest('label')).toHaveTextContent('Active');
    await user.click(on);
    expect(await screen.findByText('Suwayomi est coupé.')).toBeInTheDocument();
    expect(sent).toEqual({ active: false });
    expect(screen.getByRole('switch', { name: /^Suwayomi\s:\sCoupée$/ })).not.toBeChecked();
  });

  // req: EF-SRC-014
  it('shows the state, the address, and the checks of Suwayomi: recheck and reconnect', async () => {
    const calls: string[] = [];
    server.use(
      listing([row('suwayomi', { state: 'degraded', code: 'source.broken' })]),
      http.post(`${BASE}/api/v1/sources/suwayomi/recheck`, () => (calls.push('recheck'), HttpResponse.json({ ok: true }))),
      http.post(`${BASE}/api/v1/sources/suwayomi/reconnect`, () => (calls.push('reconnect'), HttpResponse.json({ ok: true })))
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByText('Dégradée')).toBeInTheDocument();
    expect(screen.getByText('http://suwayomi:4567')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Revérifier' }));
    expect(await screen.findByText('Source revérifiée.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Reconnecter' }));
    expect(await screen.findByText('Source reconnectée.')).toBeInTheDocument();
    expect(calls).toEqual(['recheck', 'reconnect']);
  });

  // req: EF-SRC-014
  it('confirms the roles of a service account whose rights cannot be read', async () => {
    let confirmed = false;
    server.use(
      listing([row('suwayomi', { roles_unverified: true })]),
      http.post(`${BASE}/api/v1/sources/suwayomi/confirm-roles`, () => ((confirmed = true), HttpResponse.json({ confirmed: true })))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Confirmer les droits' }));
    expect(await screen.findByText('Droits confirmés.')).toBeInTheDocument();
    expect(confirmed).toBe(true);
  });

  // req: EF-SRC-014
  it('draws the settings from the fields and sends only what changed', async () => {
    which.key = 'acme';
    let patched: unknown = null;
    server.use(
      listing([row('acme', { kind: 'module', has_settings: true })]),
      http.get(`${BASE}/api/v1/sources/acme/settings`, () => HttpResponse.json(settings())),
      http.patch(`${BASE}/api/v1/sources/acme/settings`, async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json(settings({ values: { lang: 'en', page_size: 20 } }));
      })
    );
    render(Page);
    const user = userEvent.setup();
    const lang = await screen.findByLabelText('Langue');
    await user.selectOptions(lang, 'en');
    await user.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByText('Réglages enregistrés.')).toBeInTheDocument();
    expect(patched).toEqual({ values: { lang: 'en' } });
    expect(screen.queryByLabelText('Clé du service')).not.toHaveValue(SECRET);
  });

  // req: EF-SRC-014, EF-USR-022
  it('sets a secret after the password is asked in place, never shows it back', async () => {
    which.key = 'acme';
    let attempts = 0;
    let body: unknown = null;
    server.use(
      listing([row('acme', { kind: 'module', has_settings: true })]),
      http.get(`${BASE}/api/v1/sources/acme/settings`, () => HttpResponse.json(settings())),
      http.put(`${BASE}/api/v1/sources/acme/secrets/api_key`, async ({ request }) => {
        attempts += 1;
        body = await request.json();
        return attempts === 1
          ? problem(401, { code: 'reauth_required', reauth_methods: ['password'] })
          : HttpResponse.json({ set: true, fingerprint: 'abc' });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () => HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' }))
    );
    const { container } = render(Page);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Clé du service'), SECRET);
    await user.click(screen.getByRole('button', { name: 'Enregistrer le secret' }));
    await user.type(await screen.findByLabelText('Mot de passe'), 'portail');
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    expect(await screen.findByText('Secret enregistré.')).toBeInTheDocument();
    expect(attempts).toBe(2);
    expect(body).toEqual({ value: SECRET });
    expect(container.innerHTML).not.toContain(SECRET);
  });

  // req: EF-SRC-014
  it('says the source does not exist, with the way back, instead of an empty sheet', async () => {
    which.key = 'ghost';
    server.use(listing([row('suwayomi')]));
    render(Page);
    expect(await screen.findByText('Cette source n\'existe pas')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retour aux sources' })).toHaveAttribute('href', '/sources');
  });

  // req: EF-SRC-014
  it('opens a free library to the family from its sheet', async () => {
    which.key = 'gutenberg';
    let marked: unknown = null;
    server.use(
      listing([row('gutenberg', { kind: 'library' }), row('wikisource', { kind: 'library', family: true })]),
      http.put(`${BASE}/api/v1/setup/sources/family`, async ({ request }) => {
        marked = await request.json();
        return HttpResponse.json({ family: [] });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('switch', { name: /ouverte à la famille/ }));
    await vi.waitFor(() => expect(marked).toEqual({ source_keys: ['wikisource', 'gutenberg'] }));
  });
});
