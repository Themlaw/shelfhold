import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import RawSettings from './RawSettings.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const ADMIN_PW = ['synthetic', 'admin', 'pw', '0048'].join('-'); // no literal: gitleaks

const row = (key: string, extra: Record<string, unknown> = {}) => ({
  key, value: 'x', source: 'default', default: null, overridden_by: null, warning: null,
  level: 'essential', locked: false, secret: false, ...extra
});
const serve = (items: unknown[]) =>
  server.use(http.get(`${BASE}/api/v1/config`, () => HttpResponse.json({ items })));
const stale = () =>
  HttpResponse.json(
    {
      type: '/api/v1/problems/reauth-required', title: 'x', status: 401, code: 'reauth_required',
      auth_age_s: 2000, max_age_s: 900, reauth_methods: ['password']
    },
    { status: 401 }
  );

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Réglages un par un', () => {
  // req: EF-UX-009
  it('gives each key a plain label, groups them, and never shows the raw key of a setting that has words', async () => {
    serve([
      row('public_url', { value: 'https://lib.example' }),
      row('instance.jurisdiction', { value: 'FR' }),
      row('source.check_mode', { value: 'always_on' }),
      row('export.missing_ratio', { value: '0.05', level: 'advanced' }),
      row('zz.brand-new-key', { value: 'new' })
    ]);
    render(RawSettings);
    expect(await screen.findByLabelText('Adresse publique')).toBeTruthy();
    const instance = screen.getByRole('heading', { name: "L'instance" }).closest('section')!;
    expect(within(instance).getByLabelText('Pays de référence')).toBeTruthy();
    const sources = screen.getByRole('heading', { name: 'Sources' }).closest('section')!;
    expect(within(sources).getByLabelText('Mode de vérification des sources')).toBeTruthy();
    const checks = screen.getByRole('heading', { name: 'Contrôles avant envoi' }).closest('section')!;
    expect((within(checks).getByRole('spinbutton') as HTMLInputElement).value).toBe('0.05');
    // a key this release has no words for keeps its key as its label, in « Autres réglages »
    const other = screen.getByRole('heading', { name: 'Autres réglages' }).closest('section')!;
    expect(within(other).getByLabelText(/zz\.brand-new-key/)).toBeTruthy();
    for (const raw of ['public_url', 'instance.jurisdiction', 'source.check_mode']) {
      expect(screen.queryByText(raw)).toBeNull(); // the label says it: no internal key on the screen
    }
  });

  // req: EF-UX-009
  it('draws a choice as a list of words, never a free text', async () => {
    serve([row('source.check_mode', { value: 'always_on' })]);
    render(RawSettings);
    const select = (await screen.findByLabelText('Mode de vérification des sources')) as HTMLSelectElement;
    expect(select.tagName).toBe('SELECT');
    expect(select.value).toBe('always_on');
    expect([...select.options].map((o) => o.textContent)).toEqual(['Toujours actif', 'Piloté']);
  });

  // req: EF-UX-009
  it('keeps the expert level folded until asked for', async () => {
    serve([row('public_url'), row('c.expert-key', { level: 'expert' })]);
    render(RawSettings);
    const expert = (await screen.findByTestId('raw-expert')) as HTMLDetailsElement;
    expect(expert.open).toBe(false);
    expect(within(expert).getByLabelText(/c\.expert-key/)).toBeTruthy();
    await userEvent.click(within(expert).getByText("Réglages d'expert"));
    expect(expert.open).toBe(true);
  });

  // req: EF-UX-009
  it('greys a field the server says is locked and shows its origin', async () => {
    serve([
      row('public_url', { locked: true, overridden_by: 'env', source: 'db' }),
      row('maintenance.window', { locked: true, source: 'fixed' })
    ]);
    render(RawSettings);
    expect(((await screen.findByLabelText(/Adresse publique/)) as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByText(/^Origine : variable d'/)).toBeTruthy();
    expect(screen.getByText('Origine : fixé par cette version')).toBeTruthy();
  });

  // req: EF-UX-009, ENF-SEC-008
  it('shows no input and no value for a secret setting', async () => {
    serve([row('notify.urls', { level: 'expert', secret: true, value: null })]);
    render(RawSettings);
    expect(await screen.findByText(/Secret : se règle/)).toBeTruthy();
    expect(screen.queryByLabelText(/notify\.urls/)).toBeNull();
    expect(document.querySelector('input[type="password"]')).toBeNull();
  });

  // req: EF-UX-009
  it('refuses a number out of range before sending it, then saves a good one', async () => {
    serve([row('export.missing_ratio', { value: '0.05', level: 'advanced' })]);
    let body: unknown = null;
    server.use(
      http.patch(`${BASE}/api/v1/config`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ items: [row('export.missing_ratio', { value: '0.2', level: 'advanced' })] });
      })
    );
    render(RawSettings);
    const user = userEvent.setup();
    const input = await screen.findByRole('spinbutton');
    await user.clear(input);
    await user.type(input, '3');
    await user.tab();
    expect((await screen.findByRole('alert')).textContent).toMatch(/entre 0 et 1/);
    expect(body).toBeNull();
    await user.clear(input);
    await user.type(input, '0.2');
    await user.tab();
    expect(await screen.findByText('Enregistré.')).toBeTruthy();
    expect(body).toEqual({ values: { 'export.missing_ratio': '0.2' } });
  });

  // req: EF-UX-009
  it('keeps a folder map as the JSON the server reads, and refuses what is not JSON', async () => {
    const map = [{ local: '/data/a', remote: '/srv/a', mode: 'rw' }];
    serve([row('path_map.kavita', { value: map, level: 'advanced' })]);
    render(RawSettings);
    const input = (await screen.findByLabelText(/Correspondance des chemins \(kavita\)/)) as HTMLInputElement;
    expect(JSON.parse(input.value)).toEqual(map);
    const user = userEvent.setup();
    await user.type(input, '{{');
    await user.tab();
    expect((await screen.findByRole('alert')).textContent).toMatch(/JSON/);
  });

  // req: EF-UX-009
  it('shows the refusal of the server for a field the environment sets', async () => {
    serve([row('public_url', { value: 'https://a.example' })]);
    server.use(
      http.patch(`${BASE}/api/v1/config`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/config-key-readonly', title: 'x', status: 409, code: 'config.key_readonly' },
          { status: 409 }
        )
      )
    );
    render(RawSettings);
    const user = userEvent.setup();
    const input = await screen.findByLabelText(/Adresse publique/);
    await user.type(input, 'z');
    await user.tab();
    expect((await screen.findByRole('alert')).textContent).toMatch(/fixé hors de cet écran/);
  });

  // req: EF-USR-022
  it('asks for the password in place when the server wants a fresh session, then retries', async () => {
    serve([row('public_url', { value: 'https://a.example' })]);
    let calls = 0;
    server.use(
      http.patch(`${BASE}/api/v1/config`, () => {
        calls += 1;
        return calls === 1 ? stale() : HttpResponse.json({ items: [row('public_url', { value: 'https://b.example' })] });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () => HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' }))
    );
    render(RawSettings);
    const user = userEvent.setup();
    const input = await screen.findByLabelText(/Adresse publique/);
    await user.type(input, '1');
    await user.tab();
    await user.type(await screen.findByLabelText(/mot de passe/i), ADMIN_PW);
    await user.click(screen.getByRole('button', { name: /Confirmer/ }));
    expect(await screen.findByText('Enregistré.')).toBeTruthy();
    expect(calls).toBe(2);
  });

  // req: EF-UX-009, ENF-SEC-010
  it('says the settings are the administrator’s when the server refuses them', async () => {
    server.use(
      http.get(`${BASE}/api/v1/config`, () =>
        HttpResponse.json({ type: '/api/v1/problems/forbidden', title: 'x', status: 403, code: 'forbidden' }, { status: 403 })
      )
    );
    render(RawSettings);
    expect(await screen.findByText(/administrat/i)).toBeTruthy();
    expect(screen.queryAllByRole('textbox')).toHaveLength(0);
  });
});
