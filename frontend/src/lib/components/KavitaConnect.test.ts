import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { goto } from '$app/navigation';
import { client } from '#lib/api/client.gen.ts';
import KavitaConnect from './KavitaConnect.svelte';

const BASE = 'http://shelfhold.test';
const KEY = ['synthetic', 'kavita', 'key', '0046'].join('-');
const server = setupServer();
const problem = (status: number, extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé.', status, code: 'x', ...extra }, { status });
const row = (over: Record<string, unknown> = {}) => ({
  id: 'T1', name: 'kavita', kind: 'kavita', partitioning: 'none', url: 'http://kavita:5000', account: 'reader-admin',
  key_expires_at: '2027-02-11T09:00:00Z', waiting_state: null, version: '0.9.1', roots: [], shelves: [], ...over
});
type User = ReturnType<typeof userEvent.setup>;
/** « Valider l'adresse »: the address is validated by its own button */
const validateAddress = (user: User) => user.click(screen.getByRole('button', { name: /Valider l.adresse/ }));
/** « Continuer »: the question in hand is validated, the next one is asked */
const next = (user: User) => user.click(screen.getByRole('button', { name: 'Continuer' }));
/** the first questions: the address, the way and its secret, each validated by its button */
async function answerUpToRights(user: User, way: 'key' | 'password' = 'key', address = 'http://kavita:5000') {
  await user.type(screen.getByLabelText(/Adresse de Kavita/), address);
  await validateAddress(user);
  await user.click(screen.getByRole('radio', { name: way === 'key' ? /^J'ai une clé Kavita/ : /^J'ai un compte et son mot de passe/ }));
  await next(user);
  if (way === 'key') await user.type(screen.getByLabelText(/Clé Kavita/), KEY);
  else {
    await user.type(screen.getByLabelText(/Nom d'utilisateur Kavita/), 'reader-admin');
    await user.type(screen.getByLabelText(/Mot de passe Kavita/), 'hunter2');
  }
  await next(user);
}
/** the answers of a whole conversation, up to the button that sends it */
async function answer(user: User, way: 'key' | 'password' = 'key') {
  await answerUpToRights(user, way);
  await user.click(screen.getByLabelText(/j'ai compris/));
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  vi.mocked(goto).mockClear();
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Kavita connection', () => {
  // req: EF-UX-001
  it('asks one question at a time: the next comes when the answer is validated, never while typing', async () => {
    render(KavitaConnect);
    const user = userEvent.setup();
    expect(screen.getByText('Question 1 sur 4')).toBeInTheDocument();
    expect(screen.queryByText('Comment voulez-vous connecter Kavita ?')).toBeNull();
    // « http » typed, then the whole address: nothing appears, the person has not validated it
    await user.type(screen.getByLabelText(/Adresse de Kavita/), 'http');
    expect(screen.queryByText('Comment voulez-vous connecter Kavita ?')).toBeNull();
    await user.type(screen.getByLabelText(/Adresse de Kavita/), '://kavita:5000');
    expect(screen.queryByText('Comment voulez-vous connecter Kavita ?')).toBeNull();
    await validateAddress(user);
    expect(screen.getByText('Comment voulez-vous connecter Kavita ?')).toBeInTheDocument();
    expect(screen.queryByText('Collez la clé de Kavita.')).toBeNull();
    // choosing a way is not enough either: « Continuer » asks the next question
    await user.click(screen.getByRole('radio', { name: /^J'ai une clé Kavita/ }));
    expect(screen.queryByText('Collez la clé de Kavita.')).toBeNull();
    await next(user);
    expect(screen.getByText('Collez la clé de Kavita.')).toBeInTheDocument();
    expect(screen.queryByLabelText(/j'ai compris/)).toBeNull();
    await user.type(screen.getByLabelText(/Clé Kavita/), KEY);
    expect(screen.queryByLabelText(/j'ai compris/)).toBeNull();
    await next(user);
    expect(screen.getByLabelText(/j'ai compris/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Connecter Kavita' })).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('validates the way with Enter on the chosen card, as it validates the address', async () => {
    render(KavitaConnect);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Adresse de Kavita/), 'http://kavita:5000');
    await validateAddress(user);
    await user.click(screen.getByRole('radio', { name: /^J'ai une clé Kavita/ }));
    expect(screen.queryByText('Collez la clé de Kavita.')).toBeNull();
    await user.keyboard('{Enter}');
    expect(screen.getByText('Collez la clé de Kavita.')).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('does not go on without an answer: it says what is missing under the button', async () => {
    render(KavitaConnect);
    const user = userEvent.setup();
    await validateAddress(user); // nothing typed
    expect(await screen.findByText('Cette adresse est incomplète.')).toBeInTheDocument();
    expect(screen.queryByText('Comment voulez-vous connecter Kavita ?')).toBeNull();
    await user.type(screen.getByLabelText(/Adresse de Kavita/), 'http://kavita:5000');
    await validateAddress(user);
    await next(user); // no way chosen
    expect(screen.getByRole('alert')).toHaveTextContent('Choisissez une façon de vous connecter.');
    expect(screen.queryByText('Collez la clé de Kavita.')).toBeNull();
  });

  // req: EF-UX-001
  it('sends the answers once, then says what the server knows and moves on to the sheet', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: 'T1' }, { status: 201 });
      }),
      http.get(`${BASE}/api/v1/targets`, () => HttpResponse.json({ items: [row()] }))
    );
    const { container } = render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    expect(await screen.findByText('Kavita est connecté.')).toBeInTheDocument();
    expect(sent).toEqual({
      kind: 'kavita', name: 'kavita', url: 'http://kavita:5000', api_key: KEY, accept_admin_risk: true
    });
    // the summary of the success: the address, the account, the version, when the key expires
    const facts = screen.getByText('Adresse').closest('dl')!;
    expect(within(facts).getByText('http://kavita:5000')).toBeInTheDocument();
    expect(within(facts).getByText('reader-admin')).toBeInTheDocument();
    expect(within(facts).getByText('0.9.1')).toBeInTheDocument();
    expect(within(facts).getByText(/11\/02\/2027/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Continuer vers la fiche du lecteur' })).toHaveAttribute('href', '/reglages/destinations/T1');
    expect(screen.getByRole('link', { name: 'Adopter la bibliothèque de Kavita' })).toHaveAttribute('href', '/reglages/adoption');
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-UX-001
  it('never says the key in the recap: « Clé fournie » while it is being typed, nothing once sent', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets`, () => HttpResponse.json({ id: 'T1' }, { status: 201 })),
      http.get(`${BASE}/api/v1/targets`, () => HttpResponse.json({ items: [row()] }))
    );
    const { container } = render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    expect(screen.getAllByText('Clé fournie').length).toBeGreaterThan(0); // the wide trail and the folded one
    expect(container.innerHTML).not.toContain(KEY); // the recap says it was given, never what it was
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    await screen.findByText('Kavita est connecté.');
    expect(screen.queryByText('Clé fournie')).toBeNull();
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-INT-024
  it('tests the connection with the pasted key before anything is created', async () => {
    let looked: unknown = null;
    let added = 0;
    server.use(
      http.post(`${BASE}/api/v1/targets/kavita/test`, async ({ request }) => {
        looked = await request.json();
        return HttpResponse.json({ version: '0.9.1.4', account: 'reader-admin' });
      }),
      http.post(`${BASE}/api/v1/targets`, () => (added += 1, HttpResponse.json({ id: 'T1' }, { status: 201 })))
    );
    const { container } = render(KavitaConnect);
    const user = userEvent.setup();
    await answerUpToRights(user);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    expect(await screen.findByText('La connexion fonctionne.')).toBeInTheDocument();
    expect(screen.getByText(/Version 0\.9\.1\.4/)).toBeInTheDocument();
    expect(screen.getByText(/Compte reader-admin/)).toBeInTheDocument();
    expect(looked).toEqual({ url: 'http://kavita:5000', api_key: KEY });
    expect(added).toBe(0); // a look, never an add
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-USR-022
  it('asks for the password in place when the look needs a fresh session', async () => {
    let attempts = 0;
    server.use(
      http.post(
        `${BASE}/api/v1/targets/kavita/test`,
        () =>
          ++attempts === 1
            ? problem(401, {
                type: '/api/v1/problems/reauth-required',
                code: 'reauth_required',
                reauth_methods: ['password']
              })
            : HttpResponse.json({ version: '0.9.1.4', account: 'reader-admin' })
      ),
      http.post(`${BASE}/api/v1/auth/reauth`, () =>
        HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' })
      )
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answerUpToRights(user);
    await user.click(screen.getByRole('button', { name: 'Tester la connexion' }));
    // the stale password is asked in place, not reported as a failure of the connection
    await user.type(await screen.findByLabelText('Mot de passe'), 'portail');
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    expect(await screen.findByText('La connexion fonctionne.')).toBeInTheDocument();
    expect(attempts).toBe(2);
    expect(screen.queryByText('Refusé.')).toBeNull();
  });

  // req: EF-UX-001
  it('goes back to a question with « Modifier »: the field is in hand again, the answer kept', async () => {
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    const back = screen.getAllByRole('button', { name: /Modifier/ }).find(
      (button) => button.textContent?.includes('Adresse de Kavita')
    )!;
    await user.click(back);
    const field = screen.getByLabelText(/Adresse de Kavita/) as HTMLInputElement;
    expect(field.value).toBe('http://kavita:5000');
    expect(document.activeElement).toBe(field);
    expect(screen.getByText('Question 1 sur 4')).toBeInTheDocument(); // the conversation is back at it
    expect(screen.queryAllByRole('button', { name: /Modifier/ })).toEqual([]); // no longer an answer above
  });

  // req: EF-UX-001
  it('refuses an incomplete address before anything is sent, and offers the usual neighbour', async () => {
    let calls = 0;
    server.use(http.post(`${BASE}/api/v1/targets`, () => (calls += 1, problem(500))));
    render(KavitaConnect);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Adresse de Kavita/), 'kavita:5000');
    await validateAddress(user);
    expect(await screen.findByText('Cette adresse est incomplète.')).toBeInTheDocument();
    expect(screen.queryByText('Comment voulez-vous connecter Kavita ?')).toBeNull();
    expect(calls).toBe(0);
    await user.click(screen.getByRole('button', { name: 'Essayer http://kavita:5000' }));
    expect((screen.getByLabelText(/Adresse de Kavita/) as HTMLInputElement).value).toBe('http://kavita:5000');
  });

  // req: EF-UX-001
  it('says an unreachable address under its field, with the suggestion and the retry', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets`, () =>
        problem(502, { code: 'target.exchange_failed', reason: 'unreachable' })
      )
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    const say = await screen.findByText("Shelfhold n'a pas pu joindre Kavita à cette adresse.");
    expect(say.closest('.field-col')).toContainElement(screen.getByLabelText(/Adresse de Kavita/)); // under its field
    expect(screen.getByRole('button', { name: 'Essayer http://kavita:5000' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Réessayer tel quel' })).toBeInTheDocument();
    expect(screen.getByText('unreachable')).toBeInTheDocument(); // the reason, folded in the technical details
  });

  // req: EF-UX-001
  it('says a refused key under the key field, with « Rouvrir Kavita » and the other way', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets`, () =>
        problem(502, { code: 'target.exchange_failed', reason: 'key_refused' })
      )
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    const say = await screen.findByText('Kavita a refusé cette clé.');
    expect(say.closest('.secret-row')).toContainElement(screen.getByLabelText(/Clé Kavita/));
    expect(screen.getByRole('link', { name: 'Rouvrir Kavita' })).toHaveAttribute('href', 'http://kavita:5000/settings#clients');
    await user.click(screen.getByRole('button', { name: 'Utiliser un compte et un mot de passe' }));
    expect(screen.getByLabelText(/Nom d'utilisateur Kavita/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Clé Kavita/)).toBeNull();
  });

  // req: EF-UX-001
  it('says a key login the Kavita refused, and a key that is not an administrator', async () => {
    for (const reason of ['key_login_unavailable', 'not_admin'] as const) {
      server.use(
        http.post(`${BASE}/api/v1/targets`, () =>
          problem(502, { code: 'target.exchange_failed', reason })
        )
      );
      const { unmount } = render(KavitaConnect);
      const user = userEvent.setup();
      await answer(user);
      await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
      const what =
        reason === 'key_login_unavailable'
          ? "Kavita n'a pas pris la connexion par clé."
          : "Cette clé n'appartient pas à un administrateur de Kavita.";
      const say = await screen.findByText(what);
      expect(say.closest('.secret-row')).toContainElement(screen.getByLabelText(/Clé Kavita/));
      unmount();
      server.resetHandlers();
    }
  });

  // req: EF-UX-001
  it('says a refused password under the password field, and offers the key instead', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets`, () =>
        problem(502, { code: 'target.exchange_failed', reason: 'password_refused' })
      )
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user, 'password');
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    const say = await screen.findByText('Kavita a refusé ce mot de passe pour « reader-admin ».');
    expect(say.closest('.secret-row')).toContainElement(screen.getByLabelText(/Mot de passe Kavita/));
    const field = screen.getByLabelText(/Mot de passe Kavita/) as HTMLInputElement;
    expect(field.value).toBe(''); // not kept
    expect(document.activeElement).toBe(field); // the focus goes to the password, not the username
    await user.click(screen.getByRole('button', { name: 'Utiliser une clé à la place' }));
    expect(screen.getByLabelText(/Clé Kavita/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Mot de passe Kavita/)).toBeNull();
  });

  // req: EF-UX-001
  it('says a Kavita that takes no password, under the password field', async () => {
    server.use(
      http.post(`${BASE}/api/v1/targets`, () =>
        problem(502, { code: 'target.exchange_failed', reason: 'password_disabled' })
      )
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user, 'password');
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    const say = await screen.findByText('Ce Kavita ne prend pas de mot de passe.');
    expect(say.closest('.secret-row')).toContainElement(screen.getByLabelText(/Mot de passe Kavita/));
  });

  // req: EF-UX-001
  it('says the rights question under its card when it was left unchecked', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets`, async ({ request }) => {
        sent = await request.json();
        return problem(409, { code: 'target.admin_risk_not_accepted' });
      })
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answerUpToRights(user);
    // the rights question says the warning of the catalog: an administrator account is required
    expect(screen.getByText(/Compte administrateur requis/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    expect(await screen.findByText('Cochez cette case pour continuer.')).toBeInTheDocument();
    expect(screen.getByText(/Shelfhold ne connecte pas Kavita sans cette confirmation/)).toBeInTheDocument();
    expect(sent).toMatchObject({ accept_admin_risk: false });
    expect((screen.getByLabelText(/j'ai compris/) as HTMLInputElement).checked).toBe(false);
  });

  // req: EF-UX-001
  it('refuses a badly written pair of folders before anything is sent', async () => {
    let calls = 0;
    server.use(http.post(`${BASE}/api/v1/targets`, () => (calls += 1, problem(500))));
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    await user.type(screen.getByLabelText(/Chemins des dossiers/), 'library=/library');
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    expect(await screen.findByText('Une paire de dossiers est mal écrite.')).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  // req: EF-UX-001
  it('sends the map of the folders when it is given', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: 'T1' }, { status: 201 });
      }),
      http.get(`${BASE}/api/v1/targets`, () => HttpResponse.json({ items: [row()] }))
    );
    render(KavitaConnect);
    const user = userEvent.setup();
    await answer(user);
    await user.type(screen.getByLabelText(/Chemins des dossiers/), '/library=/library');
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    await screen.findByText('Kavita est connecté.');
    expect(sent).toMatchObject({ path_map: [{ local: '/library', remote: '/library', mode: 'rw' }] });
  });
});

describe('Kavita key renewal', () => {
  // req: EF-UX-001
  it('asks the way, then the key, without the address and without the rights question', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets/T1/rotate-key`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ok: true });
      })
    );
    const { container } = render(KavitaConnect, { mode: 'rotate', targetId: 'T1', knownUrl: 'http://kavita:5000' });
    const user = userEvent.setup();
    expect(screen.getByText('Comment voulez-vous renouveler la clé ?')).toBeInTheDocument();
    expect(screen.queryByLabelText(/Adresse de Kavita/)).toBeNull();
    expect(screen.queryByLabelText(/j'ai compris/)).toBeNull();
    await user.click(screen.getByRole('radio', { name: /^J'ai une clé Kavita/ }));
    await next(user);
    expect(screen.getByRole('link', { name: 'Ouvrir Kavita' })).toHaveAttribute('href', 'http://kavita:5000/settings#clients');
    expect(screen.queryByRole('button', { name: 'Renouveler' })).toBeNull(); // no send while the key is empty
    await user.type(screen.getByLabelText(/Clé Kavita/), KEY);
    expect(screen.getByRole('button', { name: 'Renouveler' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Renouveler' }));
    await vi.waitFor(() => expect(sent).toEqual({ api_key: KEY }));
    expect(container.innerHTML).not.toContain(KEY);
  });

  // req: EF-UX-001
  it('renews with the account password, without asking for a username', async () => {
    let sent: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/targets/T1/rotate-key`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ok: true });
      })
    );
    render(KavitaConnect, { mode: 'rotate', targetId: 'T1', knownUrl: 'http://kavita:5000' });
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /^J'ai un compte et son mot de passe/ }));
    await next(user);
    expect(screen.queryByLabelText(/Nom d'utilisateur Kavita/)).toBeNull();
    await user.type(screen.getByLabelText(/Mot de passe Kavita/), 'hunter2');
    await user.click(screen.getByRole('button', { name: 'Renouveler' }));
    await vi.waitFor(() => expect(sent).toEqual({ password: 'hunter2' }));
  });
});
