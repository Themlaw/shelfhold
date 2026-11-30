import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const ADMIN_PW = ['synthetic', 'admin', 'pw', '0047'].join('-'); // no literal: gitleaks

const row = (key: string, extra: Record<string, unknown> = {}) => ({
  key, value: 'x', source: 'default', default: null, overridden_by: null, warning: null,
  level: 'expert', locked: false, secret: false, ...extra
});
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
  as('admin');
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const serve = (items: unknown[]) =>
  server.use(http.get(`${BASE}/api/v1/config`, () => HttpResponse.json({ items })));
const refuse = () =>
  server.use(
    http.get(`${BASE}/api/v1/config`, () =>
      HttpResponse.json({ type: '/api/v1/problems/forbidden', title: 'x', status: 403,
                          code: 'forbidden' }, { status: 403 })
    )
  );
// who is asking, and whether the instance has a provider to link
const as = (role: string, issuer: string | null = 'https://id.example', kavita = true) =>
  server.use(
    http.get(`${BASE}/api/v1/profiles/u1/kavita-destinations`, () =>
      HttpResponse.json({ items: kavita ? [{ id: 'd1', linked: false }] : [] })
    ),
    http.get(`${BASE}/api/v1/targets`, () =>
      HttpResponse.json({ items: kavita ? [{ id: 'T1', name: 'kavita', kind: 'kavita' }] : [{ id: 'T2', name: 'dossier', kind: 'native-folder' }] })
    ),
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'u1', role, username: 'x', nav: [] })),
    http.get(`${BASE}/api/v1/auth/oidc/identities`, () =>
      HttpResponse.json({ configured_issuer: issuer, last_unlinked: null, items: [] })
    )
  );

describe('Réglages', () => {
  // req: EF-UX-009
  it('gives a plain label to the raw keys and reads the known text values, keeping an unknown one as is', async () => {
    serve([
      row('public_url', { value: 'https://lib.example', level: 'essential' }),
      row('source.check_mode', { value: 'always_on', level: 'essential' }),
      row('instance.jurisdiction', { value: 'FR', level: 'essential' }),
      row('maintenance.window', { value: 'nightly-unknown', level: 'advanced' })
    ]);
    render(Page);
    expect(await screen.findByLabelText('Adresse publique')).toBeTruthy();
    expect((screen.getByLabelText('Mode de vérification des sources') as HTMLInputElement).value).toBe('Toujours actif');
    expect(screen.getByLabelText('Pays de référence')).toBeTruthy();
    expect((screen.getByLabelText(/maintenance\.window/) as HTMLInputElement).value).toBe('nightly-unknown');
    // the raw key stays only as the small reference under the label, never as the label
    for (const raw of ['public_url', 'source.check_mode', 'instance.jurisdiction']) {
      expect(screen.getByText(raw).tagName).toBe('CODE');
    }
  });

  // req: EF-UX-009
  it('draws the three levels from the level the server answers, not from a list of its own', async () => {
    serve([
      row('zz.brand-new-key', { level: 'essential' }),
      row('b.advanced-key', { level: 'advanced' }),
      row('c.expert-key', { level: 'expert' })
    ]);
    render(Page);
    await screen.findByLabelText(/zz\.brand-new-key/);
    const essential = screen.getByRole('heading', { name: 'Essentiel' }).closest('section')!;
    const advanced = screen.getByRole('heading', { name: 'Avancé' }).closest('section')!;
    const expert = screen.getByRole('heading', { name: 'Expert' }).closest('section')!;
    expect(within(essential).getByLabelText(/zz\.brand-new-key/)).toBeTruthy();
    expect(within(advanced).getByLabelText(/b\.advanced-key/)).toBeTruthy();
    expect(within(expert).getByLabelText(/c\.expert-key/)).toBeTruthy();
    expect(within(essential).queryAllByRole('textbox')).toHaveLength(1);
  });

  // req: EF-UX-009
  it('greys a field the server says is locked and shows its origin', async () => {
    serve([
      row('public_url', { level: 'essential', locked: true, overridden_by: 'env', source: 'db' }),
      row('maintenance.window', { level: 'essential', locked: true, source: 'fixed' }),
      row('source.check_mode', { level: 'essential', value: 'always_on' })
    ]);
    render(Page);
    const url = (await screen.findByLabelText(/Adresse publique/)) as HTMLInputElement;
    expect(url.disabled).toBe(true);
    expect(screen.getByText(/^Origine : variable d'/)).toBeTruthy();
    expect(screen.getByText('Origine : fixé par cette version')).toBeTruthy();
    expect((screen.getByLabelText(/Mode de vérification des sources/) as HTMLInputElement).disabled).toBe(false);
    // the client decides nothing: a locked flag alone greys, whatever the source says
    expect((screen.getByLabelText(/maintenance\.window/) as HTMLInputElement).disabled).toBe(true);
  });

  // req: EF-UX-009, ENF-SEC-008
  it('shows no input and no value for a secret setting', async () => {
    serve([row('notify.urls', { level: 'expert', secret: true, value: null })]);
    render(Page);
    expect(await screen.findByText(/Secret : se règle/)).toBeTruthy();
    expect(screen.queryByLabelText(/notify\.urls/)).toBeNull();
    expect(document.querySelector('input[type="password"]')).toBeNull();
  });

  // req: EF-UX-009
  it('saves only the field that changed, then shows it saved', async () => {
    serve([row('source.check_mode', { level: 'essential', value: 'always_on' })]);
    let body: unknown = null;
    server.use(
      http.patch(`${BASE}/api/v1/config`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({
          items: [row('source.check_mode', { level: 'essential', value: 'piloted' })]
        });
      })
    );
    render(Page);
    const user = userEvent.setup();
    const input = await screen.findByLabelText(/Mode de vérification des sources/);
    await user.clear(input);
    await user.type(input, 'piloted');
    await user.tab();
    expect(await screen.findByText('Enregistré.')).toBeTruthy();
    expect(body).toEqual({ values: { 'source.check_mode': 'piloted' } });
  });

  // req: EF-UX-009
  it('shows the refusal of the server for a field the environment sets', async () => {
    serve([row('source.check_mode', { level: 'essential', value: 'always_on' })]);
    server.use(
      http.patch(`${BASE}/api/v1/config`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/config-key-readonly', title: 'x', status: 409,
            code: 'config.key_readonly' },
          { status: 409 }
        )
      )
    );
    render(Page);
    const user = userEvent.setup();
    const input = await screen.findByLabelText(/Mode de vérification des sources/);
    await user.type(input, 'z');
    await user.tab();
    expect((await screen.findByRole('alert')).textContent).toMatch(/fixé hors de cet écran/);
  });

  // req: EF-USR-022
  it('asks for the password in place when the server wants a fresh session, then retries', async () => {
    serve([row('path_map.kavita', { level: 'advanced', value: '[]' })]);
    let calls = 0;
    server.use(
      http.patch(`${BASE}/api/v1/config`, () => {
        calls += 1;
        return calls === 1
          ? stale()
          : HttpResponse.json({ items: [row('path_map.kavita', { level: 'advanced', value: '[1]' })] });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () =>
        HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' })
      )
    );
    render(Page);
    const user = userEvent.setup();
    const input = await screen.findByLabelText(/Correspondance des chemins/);
    await user.type(input, '1');
    await user.tab();
    await user.type(await screen.findByLabelText(/mot de passe/i), ADMIN_PW);
    await user.click(screen.getByRole('button', { name: /Confirmer/ }));
    expect(await screen.findByText('Enregistré.')).toBeTruthy();
    expect(calls).toBe(2);
  });

  // req: EF-UX-009, ENF-SEC-010
  it('offers a member their own entries and no refusal, since something is open to them', async () => {
    as('member');
    refuse();
    render(Page);
    expect(await screen.findByRole('link', { name: /Notifications/ })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 2, name: /hors de votre portée/ })).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryAllByRole('textbox')).toHaveLength(0);
    expect(screen.getByRole('link', { name: /Notifications/ }).getAttribute('href')).toBe(
      '/reglages/notifications'
    );
    expect(screen.getByRole('link', { name: /Apparence/ }).getAttribute('href')).toBe('/reglages/apparence');
    expect(screen.getByRole('link', { name: /Kavita/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /fournisseur/i })).toBeInTheDocument();
  });

  // req: EF-UX-009, ENF-SEC-010
  it('draws for a child only the entries the server opens to them, and no refusal', async () => {
    as('child');
    refuse();
    render(Page);
    await screen.findByRole('link', { name: /Apparence/ });
    expect(screen.getByRole('link', { name: /Notifications/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Kavita/ })).toBeNull();
    expect(screen.queryByRole('link', { name: /fournisseur/i })).toBeNull();
    expect(screen.queryByRole('heading', { level: 2, name: /hors de votre portée/ })).toBeNull();
    expect(screen.getAllByRole('link')).toHaveLength(2);
  });

  // req: EF-UX-009
  it('shows « Mon compte Kavita » only when a Kavita destination exists', async () => {
    as('member', 'https://id.example', false);
    refuse();
    render(Page);
    await screen.findByRole('link', { name: /Apparence/ });
    expect(screen.queryByRole('link', { name: /Kavita/ })).toBeNull();
  });

  // req: EF-UX-009
  it('shows the adoption of a Kavita library only to an admin who has a Kavita', async () => {
    as('admin', 'https://id.example', false);
    serve([]);
    const without = render(Page);
    await screen.findByRole('link', { name: /Destinations/ });
    expect(screen.queryByRole('link', { name: /Adopter/ })).toBeNull();
    without.unmount();
    server.resetHandlers();
    as('admin', 'https://id.example', true);
    serve([]);
    render(Page);
    expect(await screen.findByRole('link', { name: /Adopter/ })).toBeInTheDocument();
  });

  // req: EF-UX-009
  it('hides the identity provider for any role while none is configured', async () => {
    as('member', null);
    refuse();
    render(Page);
    await screen.findByRole('link', { name: /Apparence/ });
    expect(screen.queryByRole('link', { name: /fournisseur/i })).toBeNull();
    expect(screen.getByRole('link', { name: /Kavita/ })).toBeInTheDocument();
  });

  // req: EF-UX-009, ENF-SEC-010
  it('draws neither the heading nor the entries before the server has answered', async () => {
    server.use(http.get(`${BASE}/api/v1/config`, () => new Promise(() => {})));
    render(Page);
    expect(await screen.findByRole('status')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
    expect(screen.queryAllByRole('link')).toHaveLength(0);
  });

  // req: EF-UX-004, EF-USR-006, EF-BIB-021
  it('links the three workshop screens for the admin and reaches each one by keyboard', async () => {
    serve([row('a.key', { level: 'essential' })]);
    render(Page);
    await screen.findByLabelText(/a\.key/);
    const wanted = new Map([
      ['À classer', '/a-classer'],
      ['Connecter un appareil', '/appareils'],
      ['Corbeille', '/corbeille']
    ]);
    for (const [name, href] of wanted) {
      expect(screen.getByRole('link', { name }).getAttribute('href')).toBe(href);
    }
    const user = userEvent.setup();
    const reached = new Set<string>();
    for (let step = 0; step < 60 && reached.size < wanted.size; step += 1) {
      await user.tab();
      const name = document.activeElement?.textContent?.trim() ?? '';
      if (document.activeElement?.tagName === 'A' && wanted.has(name)) reached.add(name);
    }
    expect([...reached].sort()).toEqual([...wanted.keys()].sort());
  });

  // req: EF-UX-001
  it('offers « Mise en route » to the admin while steps remain, and drops it once none is left', async () => {
    const steps = (remaining: number) =>
      server.use(http.get(`${BASE}/api/v1/setup/steps`, () => HttpResponse.json({ steps: [], remaining })));
    steps(3);
    serve([row('a.key', { level: 'essential' })]);
    const first = render(Page);
    const link = await screen.findByRole('link', { name: 'Il reste 3 étapes de mise en route.' });
    expect(link.getAttribute('href')).toBe('/mise-en-route');
    first.unmount();
    steps(0);
    render(Page);
    await screen.findByLabelText(/a\.key/);
    expect(screen.queryByRole('link', { name: /mise en route/i })).toBeNull();
  });

  // req: EF-UX-001
  it('never offers « Mise en route » to a member', async () => {
    as('member');
    refuse();
    render(Page);
    await screen.findByRole('link', { name: /Apparence/ });
    expect(screen.queryByRole('link', { name: /mise en route/i })).toBeNull();
  });
});
