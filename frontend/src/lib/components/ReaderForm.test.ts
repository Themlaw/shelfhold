import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import fr from '#lib/i18n/fr.json';
import ReaderForm from './ReaderForm.svelte';

const BASE = 'http://shelfhold.test';
const KEY = ['synthetic', 'komga', 'key', '0091'].join('-');
const server = setupServer();
const problem = (status: number, extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé.', status, code: 'x', ...extra }, { status });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('The form of a reader', () => {
  // req: EF-INT-024
  it('tests the connection to Komga with the pasted key, and adds nothing', async () => {
    let tested: unknown = null;
    let added = 0;
    server.use(
      http.post(`${BASE}/api/v1/targets/komga/test`, async ({ request }) => {
        tested = await request.json();
        return HttpResponse.json({ version: '1.22.1', account: null });
      }),
      http.post(`${BASE}/api/v1/targets/komga`, () => (added += 1, HttpResponse.json({ id: 'T1' }, { status: 201 })))
    );
    const { container } = render(ReaderForm, { kind: 'komga' });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
    await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    expect(await screen.findByText('La connexion fonctionne.')).toBeInTheDocument();
    expect(screen.getByText(/Version 1\.22\.1/)).toBeInTheDocument();
    expect(tested).toEqual({ url: 'http://komga:25600', api_key: KEY });
    expect(added).toBe(0); // a look, never an add
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-EXP-020
  it('says why the connection to Komga failed, and keeps the key out of the page', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets/komga/test`, () =>
        problem(502, {
          code: 'target.exchange_failed',
          title: "Shelfhold n'a pas pu se connecter à Kavita.",
          cause: 'Kavita a refusé la connexion.',
          reason: 'key_refused'
        })
      )
    );
    const { container } = render(ReaderForm, { kind: 'komga' });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
    await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    // the sentence the server writes is Kavita's: the form says the one of a Komga
    expect(await screen.findByText(fr['readers.komga.err.key_refused.what'])).toBeInTheDocument();
    expect(screen.getByText(fr['readers.komga.err.key_refused.how'])).toBeInTheDocument();
    expect(container.innerHTML).not.toContain('Kavita');
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-EXP-020
  it.each(['unreachable', 'key_refused', 'not_admin'] as const)(
    'says the refusal %s of a Komga in a sentence of its own',
    async (reason) => {
      const catalog: Record<string, string> = fr;
      server.use(
        http.post(`${BASE}/api/v1/targets/komga/test`, () =>
          problem(502, { code: 'target.exchange_failed', reason })
        )
      );
      render(ReaderForm, { kind: 'komga' });
      const user = userEvent.setup();
      await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
      await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
      await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
      const what = catalog[`readers.komga.err.${reason}.what`] ?? reason;
      const how = catalog[`readers.komga.err.${reason}.how`] ?? reason;
      expect(await screen.findByText(what)).toBeInTheDocument();
      expect(screen.getByText(how)).toBeInTheDocument();
    }
  );

  // req: EF-EXP-020
  it('keeps a refusal of another kind as the server wrote it', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets/komga/test`, () =>
        problem(502, { code: 'target.exchange_failed', title: 'Un autre refus.', reason: null })
      )
    );
    render(ReaderForm, { kind: 'komga' });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
    await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    expect(await screen.findByText('Un autre refus.')).toBeInTheDocument();
  });

  // req: EF-USR-022
  it('asks for the password in place when the look needs a fresh session', async () => {
    let attempts = 0;
    server.use(
      http.post(
        `${BASE}/api/v1/targets/komga/test`,
        () =>
          ++attempts === 1
            ? problem(401, {
                type: '/api/v1/problems/reauth-required',
                code: 'reauth_required',
                reauth_methods: ['password']
              })
            : HttpResponse.json({ version: '1.22.1', account: null })
      ),
      http.post(`${BASE}/api/v1/auth/reauth`, () =>
        HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' })
      )
    );
    render(ReaderForm, { kind: 'komga' });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Adresse de Komga/), 'http://komga:25600');
    await user.type(screen.getByLabelText(/Clé d'API de Komga/), KEY);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    // the stale password is asked in place, not reported as a failure of the connection
    await user.type(await screen.findByLabelText('Mot de passe'), 'portail');
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    expect(await screen.findByText('La connexion fonctionne.')).toBeInTheDocument();
    expect(attempts).toBe(2);
    expect(screen.queryByText('Refusé.')).toBeNull();
  });

  // req: EF-UX-001
  it('draws the folder forms without a connection to test', () => {
    render(ReaderForm, { kind: 'native-folder' });
    expect(screen.getByLabelText(/Dossier vu par Shelfhold/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Tester la connexion' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Ajouter' })).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('adds the folder the administrator names, and tells where it went', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets/kobo`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: 'T9' }, { status: 201 });
      })
    );
    const onadded = vi.fn();
    render(ReaderForm, { kind: 'kobo', onadded });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Dossier vu par Shelfhold/), '/library/kobo');
    await user.type(screen.getByLabelText(/Nom/), 'Kobo du salon');
    await user.click(screen.getByRole('button', { name: 'Ajouter' }));
    await vi.waitFor(() => expect(onadded).toHaveBeenCalledWith('T9', 'Kobo du salon'));
    expect(sent).toEqual({
      name: 'Kobo du salon',
      path_map: [{ local: '/library/kobo', remote: '/library/kobo', mode: 'rw' }]
    });
  });
});
