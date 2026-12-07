import { goto } from '$app/navigation';
import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

// ENF-UX-001, EF-UX-001: the first account is made on this screen, one question at a time (the
// secret or the code of the logs, then the username, then the password), with the secret that the
// installer put in the compose. Nothing is typed on the host machine.

vi.mock('$app/state', () => ({ page: { url: new URL('http://shelfhold.test/assistant/compte') } }));

const BASE = 'http://shelfhold.test';
const server = setupServer();

const signedOut = http.get(`${BASE}/api/v1/me`, () =>
  HttpResponse.json({ status: 401, code: 'unauthenticated' }, { status: 401 })
);
const status = (needs: boolean, configured = true, codeInLogs = false) =>
  http.get(`${BASE}/api/v1/setup/status`, () =>
    HttpResponse.json({ needs_admin: needs, token_configured: configured, code_in_logs: codeInLogs })
  );

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => vi.mocked(goto).mockClear());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const next = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole('button', { name: 'Continuer' }));

/** Answer the three questions, one after the other: each one is asked when the one before is
 * validated with « Continuer », and the whole conversation is one submission. */
async function fill(user: ReturnType<typeof userEvent.setup>, token = 'secret-from-compose') {
  await user.type(await screen.findByLabelText("Secret d'installation"), token);
  await next(user);
  await user.type(screen.getByLabelText("Nom d'utilisateur"), 'owner');
  await next(user);
  await user.type(screen.getByLabelText('Mot de passe'), 'correct horse battery staple');
}
/** what the onboarding reads once the account exists: the checklist and the sources */
const afterTheAccount = [
  http.get(`${BASE}/api/v1/setup/steps`, () =>
    HttpResponse.json({
      remaining: 8,
      steps: ['account', 'sources', 'readers', 'shelves', 'devices', 'profiles', 'backup', 'keyring', 'jurisdiction'].map(
        (id) => ({ id, state: id === 'account' ? 'done' : 'todo', count: null })
      )
    })
  ),
  http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items: [] }))
];

describe('Assistant : le premier compte', () => {
  // req: EF-UX-001, ENF-UX-001
  it('test_a_new_instance_asks_for_the_first_account_with_the_secret_of_the_compose', async () => {
    server.use(signedOut, status(true));
    render(Page);
    const user = userEvent.setup();
    // the long way of the secret is folded under its question
    expect(await screen.findByLabelText("Secret d'installation")).toHaveAttribute('type', 'password');
    expect(screen.getByText(/SHELFHOLD_SETUP_TOKEN/)).toBeInTheDocument();
    await fill(user);
    expect(screen.getByLabelText('Mot de passe')).toHaveAttribute('type', 'password');
    expect(screen.getByRole('button', { name: 'Créer le compte' })).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('test_the_first_screen_is_neutral_before_anyone_is_signed_in', async () => {
    server.use(signedOut, status(true));
    render(Page);
    await screen.findByLabelText("Secret d'installation");
    expect(screen.getByRole('heading', { level: 1, name: /secret d’installation/ })).toBeInTheDocument();
    expect(document.title).toBe('Configuration');
    expect(document.body.textContent).not.toMatch(/Shelfhold est neuf|premier lancement/);
    expect(document.body.textContent?.replace(/SHELFHOLD_SETUP_TOKEN/g, '')).not.toMatch(/shelfhold/i);
  });

  // req: EF-UX-001
  it('test_the_screen_asks_one_question_at_a_time_and_keeps_the_answers_above', async () => {
    server.use(signedOut, status(true));
    render(Page);
    const user = userEvent.setup();
    // the username and the password wait: one question at a time
    await screen.findByLabelText("Secret d'installation");
    expect(screen.queryByLabelText("Nom d'utilisateur")).toBeNull();
    expect(screen.queryByLabelText('Mot de passe')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Créer le compte' })).toBeNull();
    // the count is the real number of steps of the whole onboarding, the account being the first
    expect(screen.getByText('Question 1 sur 6')).toBeInTheDocument();
    await user.type(screen.getByLabelText("Secret d'installation"), 'secret-from-compose');
    // nothing appears because of what is typed: the next question waits for « Continuer »
    expect(screen.queryByLabelText("Nom d'utilisateur")).toBeNull();
    // Enter validates the question as the button does (it never submits early: nothing was sent)
    await user.keyboard('{Enter}');
    expect(screen.getByLabelText("Nom d'utilisateur")).toHaveFocus();
    expect(screen.queryByRole('button', { name: 'Créer le compte' })).toBeNull();
    // the secret stays above, one « Modifier » away from its question (twice in the page: the
    // wide recap and the one folded for a phone)
    expect(screen.getAllByText('Reçu').length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByLabelText("Secret d'installation")).toBeNull();
    const edit = screen.getAllByRole('button', { name: /Modifier/ })[0];
    expect(edit).toBeDefined();
    await user.click(edit!);
    expect(await screen.findByLabelText("Secret d'installation")).toHaveValue('secret-from-compose');
  });

  // req: EF-UX-001
  it('test_a_question_left_empty_is_said_and_does_not_go_on', async () => {
    server.use(signedOut, status(true));
    render(Page);
    const user = userEvent.setup();
    await screen.findByLabelText("Secret d'installation");
    await next(user);
    expect(screen.getByRole('alert')).toHaveTextContent('Répondez à cette question pour continuer.');
    expect(screen.queryByLabelText("Nom d'utilisateur")).toBeNull();
  });

  // req: EF-UX-001, ENF-UX-001
  it('test_the_account_is_made_one_submission_signs_in_and_the_onboarding_goes_on_on_the_same_page', async () => {
    let body: unknown = null;
    server.use(
      ...afterTheAccount,
      signedOut,
      status(true),
      http.post(`${BASE}/api/v1/setup/admin`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ csrf_token: 'tok' }, { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await fill(user);
    await user.click(screen.getByRole('button', { name: 'Créer le compte' }));
    // no page change: the next step is asked in the same column, the account counted as done
    expect(await screen.findByRole('heading', { level: 1, name: /D’où viendront vos livres/ })).toBeInTheDocument();
    expect(screen.getByText('Question 2 sur 6')).toBeInTheDocument();
    expect(body).toEqual({
      username: 'owner',
      password: 'correct horse battery staple',
      setup_token: 'secret-from-compose'
    });
    expect(goto).not.toHaveBeenCalled();
  });

  // req: EF-UX-001, ENF-SEC-008
  it('test_a_wrong_secret_is_said_under_its_field_and_nothing_moves_on', async () => {
    server.use(
      signedOut,
      status(true),
      http.post(`${BASE}/api/v1/setup/admin`, () =>
        HttpResponse.json(
          { status: 403, code: 'setup_token_invalid', title: "Le secret d'installation est incorrect." },
          { status: 403 }
        )
      )
    );
    render(Page);
    const user = userEvent.setup();
    await fill(user, 'nope');
    await user.click(screen.getByRole('button', { name: 'Créer le compte' }));
    // the refusal lands under the field it is about, and the screen goes back to its question
    expect(await screen.findByRole('alert')).toHaveTextContent("Le secret d'installation est incorrect.");
    expect(screen.getByLabelText("Secret d'installation")).toHaveValue('nope');
    expect(screen.getByText('Question 1 sur 6')).toBeInTheDocument();
    // the long way of the secret is opened (the repair gesture), and the answers already given
    // stay: once the secret is repaired, the account is made again with one submission
    expect(screen.getByText(/SHELFHOLD_SETUP_TOKEN/)).toBeVisible();
    expect(screen.getByLabelText("Nom d'utilisateur")).toHaveValue('owner');
    expect(screen.getByLabelText('Mot de passe')).toHaveValue('correct horse battery staple');
    expect(goto).not.toHaveBeenCalled();
  });

  // req: EF-UX-001, ENF-SEC-008
  it('test_without_a_secret_in_the_compose_the_screen_asks_for_the_code_of_the_logs', async () => {
    let body: unknown = null;
    server.use(
      ...afterTheAccount,
      signedOut,
      status(true, false, true),
      http.post(`${BASE}/api/v1/setup/admin`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ csrf_token: 'tok' }, { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    // the page says where the code is, and never speaks of an installer's secret in the compose
    expect(await screen.findByLabelText("Code d’installation")).toBeInTheDocument();
    expect(screen.getByText(/dans Komodo ou Portainer, onglet Logs/)).toBeInTheDocument();
    expect(screen.getByText(/docker logs nom-du-conteneur/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Secret d'installation")).toBeNull();
    expect(screen.queryByText(/SHELFHOLD_SETUP_TOKEN/)).toBeNull();
    await user.type(screen.getByLabelText("Code d’installation"), 'CodeFromTheLogs0123');
    await next(user);
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'owner');
    await next(user);
    await user.type(screen.getByLabelText('Mot de passe'), 'correct horse battery staple');
    await user.click(screen.getByRole('button', { name: 'Créer le compte' }));
    expect(await screen.findByRole('heading', { level: 1, name: /D’où viendront vos livres/ })).toBeInTheDocument();
    expect(body).toMatchObject({ setup_token: 'CodeFromTheLogs0123' });
  });

  // req: EF-UX-001
  it('test_the_secret_of_the_compose_still_comes_first_when_there_is_one', async () => {
    server.use(signedOut, status(true, true, false));
    render(Page);
    expect(await screen.findByLabelText("Secret d'installation")).toBeInTheDocument();
    expect(screen.queryByLabelText("Code d’installation")).toBeNull();
  });

  // req: EF-UX-001
  it('test_the_paste_button_fills_the_setup_code_from_the_clipboard', async () => {
    server.use(signedOut, status(true, false, true));
    Object.defineProperty(navigator, 'clipboard', {
      value: { readText: () => Promise.resolve('  CodeFromTheLogs0123 \n') },
      configurable: true
    });
    try {
      render(Page);
      const code = await screen.findByLabelText("Code d’installation");
      await userEvent.click(screen.getByRole('button', { name: 'Coller' }));
      expect(code).toHaveValue('CodeFromTheLogs0123');
    } finally {
      Reflect.deleteProperty(navigator, 'clipboard');
    }
  });

  // req: EF-UX-001
  it('test_no_paste_button_where_the_clipboard_cannot_be_read', async () => {
    server.use(signedOut, status(true));
    render(Page);
    await screen.findByLabelText("Secret d'installation");
    expect(screen.queryByRole('button', { name: 'Coller' })).toBeNull();
  });

  // req: EF-UX-001
  it('test_the_password_toggle_shows_and_hides_the_password', async () => {
    server.use(signedOut, status(true));
    render(Page);
    const user = userEvent.setup();
    await fill(user);
    const password = screen.getByLabelText('Mot de passe');
    expect(password).toHaveAttribute('type', 'password');
    const toggle = screen.getByRole('button', { name: 'Afficher le mot de passe' });
    expect(toggle).toHaveAttribute('aria-pressed', 'false');
    await userEvent.click(toggle);
    expect(password).toHaveAttribute('type', 'text');
    expect(toggle).toHaveAttribute('aria-pressed', 'true');
    expect(toggle).toHaveAttribute('aria-label', 'Masquer le mot de passe');
    await userEvent.click(toggle);
    expect(password).toHaveAttribute('type', 'password');
    expect(toggle).toHaveAttribute('aria-pressed', 'false');
  });

  // req: EF-UX-001, ENF-SEC-008
  it('test_with_neither_a_secret_nor_a_code_the_screen_says_how_to_get_one_and_offers_no_form', async () => {
    server.use(signedOut, status(true, false, false));
    render(Page);
    expect(await screen.findByText(/Aucun code d’installation n’est disponible/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Code d’installation")).toBeNull();
    expect(screen.getByText(/Redémarrez le conteneur/)).toBeInTheDocument();
    expect(screen.getByText(/openssl rand -hex 24/)).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('test_an_instance_that_has_its_admin_sends_to_the_sign_in_page_not_to_a_form', async () => {
    server.use(signedOut, status(false));
    render(Page);
    expect(await screen.findByRole('link', { name: /Connexion|Se connecter|Connectez/ })).toHaveAttribute(
      'href',
      '/login'
    );
    expect(screen.queryByLabelText("Secret d'installation")).toBeNull();
  });
});
