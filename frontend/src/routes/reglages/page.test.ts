import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

const row = (key: string, extra: Record<string, unknown> = {}) => ({
  key, value: 'x', source: 'default', default: null, overridden_by: null, warning: null,
  level: 'expert', locked: false, secret: false, ...extra
});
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
    await screen.findByRole('link', { name: /Clair ou sombre/ }); // her words, not « Apparence »
    expect(screen.getByRole('link', { name: /Me prévenir/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Kavita/ })).toBeNull();
    expect(screen.queryByRole('link', { name: /fournisseur/i })).toBeNull();
    expect(screen.queryByRole('heading', { level: 2, name: /hors de votre portée/ })).toBeNull();
    expect(screen.getAllByRole('link')).toHaveLength(2);
    // r3: told in her words what is hers here, and that the rest is the parents'
    expect(screen.getByText(/Ici, tu choisis si l’écran est clair ou sombre, et quand on te prévient/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/administrat|instance|[Vv]ous/);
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
    server.use(http.get(`${BASE}/api/v1/me`, () => new Promise(() => {})));
    render(Page);
    expect(await screen.findByRole('status')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
    expect(screen.queryAllByRole('link')).toHaveLength(0);
  });

  // req: EF-UX-009
  it('shows the API keys page from the settings, where it was impossible to find', async () => {
    serve([row('a.key', { level: 'essential' })]);
    render(Page);
    const link = await screen.findByRole('link', { name: "Clés d'API pour vos scripts" });
    expect(link.getAttribute('href')).toBe('/reglages/avance/cles-api');
  });

  // req: EF-UX-004, EF-USR-006, EF-BIB-021
  it('links the three workshop screens for the admin and reaches each one by keyboard', async () => {
    serve([row('a.key', { level: 'essential' })]);
    render(Page);
    await screen.findByRole('link', { name: 'Corbeille' });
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
    await screen.findByRole('link', { name: 'Corbeille' });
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

  // req: EF-UX-009
  it('leads the admin to « Sécurité » and « Avancé », and keeps the settings key by key there', async () => {
    serve([row('public_url', { level: 'essential' })]);
    render(Page);
    expect((await screen.findByRole('link', { name: 'Sécurité' })).getAttribute('href')).toBe('/reglages/securite');
    expect(screen.getByRole('link', { name: 'Avancé' }).getAttribute('href')).toBe('/reglages/avance');
    expect(screen.queryAllByRole('textbox')).toHaveLength(0);
  });

  // req: EF-UX-009, ENF-SEC-010
  it('never offers « Sécurité » nor « Avancé » to a member', async () => {
    as('member');
    refuse();
    render(Page);
    await screen.findByRole('link', { name: /Apparence/ });
    expect(screen.queryByRole('link', { name: 'Sécurité' })).toBeNull();
    expect(screen.queryByRole('link', { name: 'Avancé' })).toBeNull();
  });
});
