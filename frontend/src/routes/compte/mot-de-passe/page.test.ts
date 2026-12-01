import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
const asRole = (role: string, can = role !== 'child') =>
  server.use(
    http.get(`${BASE}/api/v1/me`, () =>
      HttpResponse.json({ id: 'u1', role, username: 'x', nav: [], can_change_password: can })
    )
  );
const problem = (status: number, code: string, extra: object = {}) =>
  HttpResponse.json({ type: `/api/v1/problems/${code}`, title: 'x', status, code, ...extra }, { status });

beforeEach(() => {
  document.cookie = 'csrf=tok123';
  asRole('member');
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

async function fill(current: string, next: string, confirm: string = next) {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText(/^Mot de passe actuel/), current);
  await user.type(screen.getByLabelText(/^Nouveau mot de passe/), next);
  await user.type(screen.getByLabelText(/^Confirmer le nouveau/), confirm);
  await user.click(screen.getByRole('button', { name: 'Changer le mot de passe' }));
}

describe('Changer de mot de passe', () => {
  // req: EF-USR-021
  it('is headed by the name of the menu entry it belongs to, with the way back, never « Réglages »', async () => {
    render(Page);
    await screen.findByLabelText(/^Mot de passe actuel/);
    const trail = screen.getByRole('navigation', { name: 'Compte et sécurité' });
    expect(trail).toHaveTextContent('Compte et sécurité');
    expect(trail.querySelector('a')).toHaveAttribute('href', '/compte');
    expect(document.body).not.toHaveTextContent('Réglages');
  });

  // req: EF-USR-021
  it('sends both passwords with the CSRF token and tells what stays valid', async () => {
    let body: unknown;
    let csrf: string | null = null;
    server.use(
      http.post(`${BASE}/api/v1/me/password`, async ({ request }) => {
        body = await request.json();
        csrf = request.headers.get('x-csrf-token');
        return new HttpResponse(null, { status: 204 });
      })
    );
    render(Page);
    await fill('old-password-1', 'brand-new-password');
    expect(await screen.findByText(/Mot de passe changé\./)).toBeInTheDocument();
    expect(screen.getByText(/liseuses et clés d’accès restent valides/)).toBeInTheDocument();
    expect(body).toEqual({ current_password: 'old-password-1', new_password: 'brand-new-password' });
    expect(csrf).toBe('tok123');
    // the form gives way to the success and the way back: nothing is left to type in
    expect(screen.queryByLabelText(/^Mot de passe actuel/)).toBeNull();
    expect(screen.getByRole('link', { name: 'Retour à mon compte' })).toHaveAttribute('href', '/compte');
  });

  // req: EF-USR-021
  it('refuses a short or unconfirmed new password before any call', async () => {
    let calls = 0;
    server.use(http.post(`${BASE}/api/v1/me/password`, () => { calls += 1; return new HttpResponse(null, { status: 204 }); }));
    render(Page);
    await fill('old-password-1', 'short');
    expect(await screen.findByText(/trop court : 10 caractères minimum/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.clear(screen.getByLabelText(/^Nouveau mot de passe/));
    await user.clear(screen.getByLabelText(/^Confirmer le nouveau/));
    await user.type(screen.getByLabelText(/^Nouveau mot de passe/), 'long-enough-one');
    await user.type(screen.getByLabelText(/^Confirmer le nouveau/), 'long-enough-two');
    await user.click(screen.getByRole('button', { name: 'Changer le mot de passe' }));
    expect(await screen.findByText(/ne correspondent pas/)).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  // req: EF-USR-021
  it.each([
    [400, 'wrong_password', {}, /mot de passe actuel est incorrect/],
    [422, 'password_refused', { reason: 'same_password' }, /doit différer de l’actuel/],
    [422, 'password_refused', { reason: 'password_too_long' }, /trop long/],
    [429, 'too_many_attempts', {}, /Trop d’essais/],
    [409, 'password_login_suspended', {}, /suspendue après une restauration/],
    [401, 'unauthenticated', {}, /session a expiré/],
    [500, 'internal', {}, /n’a pas pu être changé/]
  ])('says it plainly when the server answers %s %s', async (status, code, extra, text) => {
    server.use(http.post(`${BASE}/api/v1/me/password`, () => problem(status, code, extra)));
    render(Page);
    await fill('old-password-1', 'brand-new-password');
    expect(await screen.findByText(text)).toBeInTheDocument();
  });

  // req: EF-USR-021
  it('shows a child the refusal screen, with no form', async () => {
    asRole('child');
    render(Page);
    // told in a child's words: no « volume », no « portée », no « administrateur de l'instance »
    expect(await screen.findByRole('heading', { level: 2, name: 'Ton mot de passe, c’est un parent qui le change' })).toBeInTheDocument();
    expect(screen.getByText('Demande-lui : il pourra t’en choisir un nouveau.')).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/volume|portée|administrateur|instance/);
    expect(screen.queryByLabelText(/^Mot de passe actuel/)).toBeNull();
  });

  // req: EF-USR-021
  it('tells an account without a local password to change it at its provider', async () => {
    asRole('member', false);
    render(Page);
    expect(await screen.findByText(/fournisseur d’identité/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Mot de passe actuel/)).toBeNull();
  });
});
