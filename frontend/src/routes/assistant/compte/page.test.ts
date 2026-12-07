import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { goto } from '$app/navigation';
import { client } from '#lib/api/client.gen.ts';
import { setUiLanguage } from '#lib/i18n/index.ts';
import Page from './+page.svelte';

const asked = vi.hoisted(() => ({ search: '' }));
vi.mock('$app/state', () => ({
  page: {
    get url() {
      return new URL(`http://shelfhold.test/assistant/compte${asked.search}`);
    }
  }
}));

const BASE = 'http://shelfhold.test';
const server = setupServer();
const me = (role: string) =>
  HttpResponse.json({ id: 'U1', username: 'alice', role, nav: [], display_name: 'alice' });
const IDS = ['account', 'sources', 'readers', 'shelves', 'devices', 'profiles', 'backup', 'keyring', 'jurisdiction'];
/** the checklist of the instance: every step waits, except the ones named */
const steps = (settled: Record<string, string> = {}) =>
  http.get(`${BASE}/api/v1/setup/steps`, () =>
    HttpResponse.json({
      remaining: 8,
      steps: IDS.map((id) => ({ id, state: settled[id] ?? (id === 'account' ? 'done' : 'todo'), count: null }))
    })
  );
const sources = (items: unknown[] = []) =>
  http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items }));

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  asked.search = '';
  vi.mocked(goto).mockClear();
});
afterEach(() => {
  server.resetHandlers();
  setUiLanguage('fr');
});
afterAll(() => server.close());

describe('Assistant : le parcours', () => {
  // req: EF-UX-001
  it('test_a_signed_in_admin_goes_on_with_the_first_step_still_to_do_and_the_real_count', async () => {
    server.use(http.get(`${BASE}/api/v1/me`, () => me('admin')), steps({ sources: 'done' }), sources());
    render(Page);
    // the sources are settled: the journey starts at the reader, and counts what is left
    expect(await screen.findByRole('heading', { level: 1, name: /Avec quoi lisez-vous/ })).toBeInTheDocument();
    expect(screen.getByText('Question 1 sur 4')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Passer' })).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('test_every_step_can_be_passed_and_what_was_passed_stays_above_with_modifier', async () => {
    let choice: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/me`, () => me('admin')),
      steps(),
      sources(),
      http.put(`${BASE}/api/v1/setup/steps/sources`, async ({ request }) => {
        choice = await request.json();
        return HttpResponse.json({ ok: true });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await screen.findByRole('heading', { level: 1, name: /D’où viendront vos livres/ });
    await user.click(screen.getByRole('button', { name: 'Passer' }));
    expect(await screen.findByRole('heading', { level: 1, name: /Avec quoi lisez-vous/ })).toBeInTheDocument();
    expect(choice).toEqual({ choice: 'later' });
    expect(screen.getAllByText('Remis à plus tard').length).toBeGreaterThan(0);
    expect(screen.getByText('Question 2 sur 5')).toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: /Modifier/ })[0]!);
    expect(await screen.findByRole('heading', { level: 1, name: /D’où viendront vos livres/ })).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('test_a_step_taken_up_again_from_the_list_is_alone_and_leads_back_to_the_list', async () => {
    asked.search = '?step=jurisdiction';
    server.use(
      http.get(`${BASE}/api/v1/me`, () => me('admin')),
      steps({ jurisdiction: 'later' }),
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json({ jurisdiction: { country: 'FR', confirmed: false }, sources: [], shelves: [], destinations: [], targets: [], first_run: false, keyring_exported: false })
      ),
      http.patch(`${BASE}/api/v1/config`, () => HttpResponse.json({ values: {} }))
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { level: 1, name: /Dans quel pays vivez-vous/ })).toBeInTheDocument();
    expect(screen.queryByText(/Question \d+ sur/)).toBeNull(); // one step alone: no journey count
    expect(screen.getByRole('link', { name: 'Retour à la mise en route' })).toHaveAttribute('href', '/mise-en-route');
    await user.click(await screen.findByRole('button', { name: 'Confirmer le pays' }));
    await vi.waitFor(() => expect(goto).toHaveBeenCalledWith('/mise-en-route'));
  });

  // req: EF-UX-001
  it('test_when_everything_is_settled_the_journey_says_it_is_done_and_what_remains', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me`, () => me('admin')),
      steps({ sources: 'done', readers: 'chosen', shelves: 'done', keyring: 'done', jurisdiction: 'done' }),
      sources()
    );
    render(Page);
    expect(await screen.findByRole('heading', { level: 1, name: /C’est prêt, alice/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Voir la mise en route' })).toHaveAttribute('href', '/mise-en-route');
    expect(screen.getByRole('link', { name: 'Ouvrir la bibliothèque' })).toHaveAttribute('href', '/');
  });

  // req: EF-UX-001, EF-USR-024
  it('test_account_screen_offers_nothing_to_a_member_or_a_child', async () => {
    for (const role of ['member', 'child']) {
      server.use(http.get(`${BASE}/api/v1/me`, () => me(role)));
      const { unmount } = render(Page);
      expect(await screen.findByRole('alert')).toHaveTextContent('Seul le compte administrateur');
      expect(screen.queryByRole('button', { name: 'Passer' })).toBeNull();
      unmount();
    }
  });

  // req: EF-UX-001
  it('test_account_screen_sends_the_signed_out_to_the_sign_in_page', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ status: 401 }, { status: 401 })),
      http.get(`${BASE}/api/v1/setup/status`, () =>
        HttpResponse.json({ needs_admin: false, token_configured: true, code_in_logs: false })
      )
    );
    render(Page);
    expect(await screen.findByRole('link', { name: 'Se connecter' })).toHaveAttribute('href', '/login');
    expect(screen.queryByRole('button', { name: 'Passer' })).toBeNull();
  });
});
