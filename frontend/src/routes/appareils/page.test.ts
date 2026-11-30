import { render, screen } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const SETUP = {
  opds_path: '/opds',
  kosync_path: '/kosync',
  server_time: new Date().toISOString(),
  https: true,
  plain_http_allowed: false,
  document_matching: 'binary'
};
const serve = (over: Record<string, unknown> = {}) =>
  http.get(`${BASE}/api/v1/device-tokens/setup`, () => HttpResponse.json({ ...SETUP, ...over } as never));

beforeAll(() => {
  // any request but the setup fails the test: the QR is drawn here, with no network
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Connecter un appareil', () => {
  // req: EF-UX-004
  it('walks the three steps: for which profile, which reader, which addresses to copy', async () => {
    server.use(serve());
    const { container } = render(Page);
    expect(await screen.findByRole('heading', { name: 'Connecter un appareil' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: /1\. Pour quel profil/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /2\. Quelle liseuse/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /3\. Les adresses à copier/ })).toBeInTheDocument();
    // step 1 leads to the tokens screen, where the profile is chosen and the reader created
    for (const link of screen.getAllByRole('link')) {
      expect(link).toHaveAttribute('href', '/appareils/jetons');
    }
    // the reader kinds are named, without jargon in the titles
    expect(screen.getAllByText(/KOReader/).length).toBeGreaterThan(0);
    expect(screen.getByText('Kobo')).toBeInTheDocument();
    expect(screen.getByText('Autre lecteur de catalogue')).toBeInTheDocument();
    // no other server is named on the entry page
    expect(container.textContent).not.toMatch(/Kavita/);
  });

  // req: EF-UX-004
  it('writes the two addresses of the setup — the same ones as the tokens screen — and draws one code of the catalogue address', async () => {
    server.use(serve());
    const { container } = render(Page);
    expect(await screen.findByText(`${window.location.origin}/opds`)).toBeInTheDocument();
    expect(screen.getByText(`${window.location.origin}/kosync`)).toBeInTheDocument();
    const codes = [...container.querySelectorAll('svg[data-qr-text]')];
    expect(codes.map((c) => c.getAttribute('data-qr-text'))).toEqual([`${window.location.origin}/opds`]);
    for (const code of codes) expect(code).toHaveAccessibleName();
  });

  // req: EF-UX-004, ENF-SEC-010
  it('puts no key and no token in the page or in a code', async () => {
    server.use(serve());
    const { container } = render(Page);
    await screen.findByText(`${window.location.origin}/opds`);
    const text = container.innerHTML.toLowerCase();
    for (const word of ['apikey', 'api_key', 'password', 'shk_', '@', 'token']) {
      expect(text).not.toContain(word);
    }
    for (const code of container.querySelectorAll('svg[data-qr-text]')) {
      expect(code.getAttribute('data-qr-text')).not.toMatch(/[?#@]/);
    }
  });

  // req: EF-UX-004, ENF-SEC-010
  it('draws no code for an address that is not a web address', async () => {
    server.use(serve({ opds_path: 'javascript:alert(1)', kosync_path: 'data:text/html,x' }));
    const { container } = render(Page);
    await screen.findByRole('heading', { name: '3. Les adresses à copier' });
    expect(container.querySelectorAll('svg[data-qr-text]')).toHaveLength(0);
    expect(screen.getByText('javascript:alert(1)')).toBeInTheDocument();
  });

  // req: EF-UX-004
  it('says in plain words what plain HTTP blocks and who to ask, when the page is served over HTTP', async () => {
    server.use(serve({ https: false }));
    render(Page);
    expect(await screen.findByText(/servie en HTTP simple/)).toBeInTheDocument();
    expect(screen.getByText(/personne qui a installé le serveur/)).toBeInTheDocument();
  });

  // req: EF-UX-004
  it('shows the refusal when the server refuses the screen', async () => {
    server.use(
      http.get(`${BASE}/api/v1/device-tokens/setup`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/forbidden', title: 'x', status: 403, code: 'forbidden' },
          { status: 403 }
        )
      )
    );
    render(Page);
    expect(await screen.findByRole('heading', { name: 'Cet écran est réservé' })).toBeInTheDocument();
  });
});
