import { cleanup, render, screen, waitFor as waitUntil, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import { setUiLanguage } from '#lib/i18n/index.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

type Row = { id: string; state: string; count?: number };
const IDS = ['account', 'sources', 'readers', 'shelves', 'devices', 'profiles', 'backup', 'keyring', 'jurisdiction'];
const answer = (over: Record<string, string> = {}) => {
  const steps: Row[] = IDS.map((id) => ({ id, state: id === 'account' ? 'done' : (over[id] ?? 'todo') }));
  return { steps, remaining: steps.filter((s) => s.state === 'todo').length };
};
let toShelve = 0;
const serveShelve = () =>
  http.get(`${BASE}/api/v1/to-shelve`, () =>
    HttpResponse.json({ items: Array.from({ length: toShelve }, (_, i) => ({ edition_id: `E${i}`, title: 'T', lang: 'fr', media: 'comic' })) })
  );
const serve = (body: unknown, status = 200) =>
  http.get(`${BASE}/api/v1/setup/steps`, () => HttpResponse.json(body as never, { status }));

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  server.use(serveShelve());
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  toShelve = 0;
  server.use(serveShelve());
  setUiLanguage('fr');
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const step = (id: string) => document.querySelector(`[data-step="${id}"]`) as HTMLElement;

describe('Mise en route', () => {
  // req: EF-UX-001
  it('lists every step with its explanation, its state read on the server and its button', async () => {
    server.use(serve(answer({ sources: 'done', backup: 'later' })));
    render(Page);
    expect(await screen.findByText(/Il reste 6 étapes/)).toBeInTheDocument();
    expect(step('account')).toHaveAttribute('data-state', 'done');
    expect(step('sources')).toHaveAttribute('data-state', 'done');
    expect(step('backup')).toHaveAttribute('data-state', 'later');
    expect(within(step('sources')).getByText('Fait')).toBeInTheDocument();
    expect(within(step('backup')).getByText('Plus tard')).toBeInTheDocument();
    expect(within(step('readers')).getByText(/Kavita, Komga, Calibre-Web Automated/)).toBeInTheDocument();
    // the buttons lead to the screens of the map of the administration
    // what the onboarding carries is taken up again there, one step at a time (not set up here);
    // the other steps lead to the screens of the map of the administration
    const where: Record<string, string> = {
      sources: '/assistant/compte?step=sources',
      readers: '/assistant/compte?step=readers',
      shelves: '/assistant/compte?step=shelves',
      devices: '/appareils',
      profiles: '/reglages/profils',
      backup: '/reglages/securite',
      keyring: '/assistant/compte?step=keyring',
      jurisdiction: '/assistant/compte?step=jurisdiction'
    };
    for (const [id, href] of Object.entries(where)) {
      expect(within(step(id)).getAllByRole('link')[0]).toHaveAttribute('href', href);
    }
    // the way to the page that files every book at once, from the steps that lead to a child's library,
    // only when some book waits for a shelf
    expect(within(step('shelves')).queryByRole('link', { name: 'Tout ranger' })).toBeNull();
    cleanup();
    toShelve = 3;
    render(Page);
    await screen.findByText(/Il reste 6 étapes/);
    await waitUntil(() => expect(within(step('shelves')).getByRole('link', { name: 'Tout ranger' })).toBeInTheDocument());
    expect(within(step('shelves')).getByRole('link', { name: 'Tout ranger' })).toHaveAttribute('href', '/a-ranger');
    expect(within(step('profiles')).getByRole('link', { name: 'Tout ranger' })).toHaveAttribute('href', '/a-ranger');
  });

  // req: EF-UX-001
  it('requires nothing but the account: a new instance is calm and every step can wait', async () => {
    server.use(serve(answer()));
    render(Page);
    await screen.findByText(/Il reste \d+ étape/);
    // the sentence stands under the title and at the foot of the summary
    expect(screen.getAllByText(/Rien n’est obligatoire sauf le compte/).length).toBeGreaterThanOrEqual(1);
    expect(within(step('account')).queryByRole('button')).toBeNull();
    for (const id of IDS.slice(1)) {
      expect(within(step(id)).getByRole('button', { name: 'Plus tard' })).toBeInTheDocument();
    }
  });

  // req: EF-UX-001
  it('sets a step aside with « Plus tard », then reads the list again', async () => {
    let body: unknown = null;
    let csrf: string | null = null;
    let later = false;
    server.use(
      http.get(`${BASE}/api/v1/setup/steps`, () => HttpResponse.json(answer(later ? { devices: 'later' } : {}))),
      http.put(`${BASE}/api/v1/setup/steps/devices`, async ({ request }) => {
        body = await request.json();
        csrf = request.headers.get('x-csrf-token');
        later = true;
        return new HttpResponse(null, { status: 204 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await within(await waitFor('devices')).findByRole('button', { name: 'Plus tard' }));
    expect(body).toEqual({ choice: 'later' });
    expect(csrf).toBe('tok123');
    expect(await within(step('devices')).findByRole('button', { name: 'Remettre à faire' })).toBeInTheDocument();
    expect(screen.getByText(/Il reste 7 étapes/)).toBeInTheDocument();
  });

  async function waitFor(id: string): Promise<HTMLElement> {
    await screen.findByText(/Il reste \d+ étape|Tout est en place/);
    return step(id);
  }

  // req: EF-UX-001
  it('lets one say that one reads in Shelfhold, for the readers only', async () => {
    let body: unknown = null;
    server.use(
      serve(answer()),
      http.put(`${BASE}/api/v1/setup/steps/readers`, async ({ request }) => {
        body = await request.json();
        return new HttpResponse(null, { status: 204 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await within(await waitFor('readers')).findByRole('button', { name: 'Je lis dans Shelfhold' }));
    expect(body).toEqual({ choice: 'chosen' });
    expect(within(step('sources')).queryByRole('button', { name: 'Je lis dans Shelfhold' })).toBeNull();
  });

  // req: EF-UX-001
  it('names no other reader once one has said one reads in Shelfhold', async () => {
    server.use(serve(answer({ readers: 'chosen' })));
    render(Page);
    const readers = await waitFor('readers');
    expect(within(readers).getByText(/Vous lisez directement dans Shelfhold/)).toBeInTheDocument();
    expect(readers.textContent).not.toMatch(/Kavita|Komga/);
    // a settled step is edited where it was made: « Modifier » leads back to its question
    expect(within(readers).getByRole('link', { name: 'Modifier' })).toHaveAttribute('href', '/assistant/compte?step=readers');
  });

  // req: EF-UX-001
  it('leads a reader already connected to the list of readers, not to a second connection', async () => {
    server.use(serve(answer({ readers: 'done' })));
    render(Page);
    const readers = await waitFor('readers');
    expect(within(readers).getByRole('link', { name: 'Modifier' })).toHaveAttribute('href', '/reglages/destinations');
  });

  // req: EF-UX-001
  it('says it when the answer could not be saved, and keeps the list', async () => {
    server.use(
      serve(answer()),
      http.put(`${BASE}/api/v1/setup/steps/devices`, () => HttpResponse.json({ status: 500 }, { status: 500 }))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await within(await waitFor('devices')).findByRole('button', { name: 'Plus tard' }));
    expect(await screen.findByText(/n’a pas pu être enregistrée/)).toBeInTheDocument();
    expect(step('devices')).toHaveAttribute('data-state', 'todo');
  });

  // req: EF-UX-001
  it('says that everything is in place when no step is left', async () => {
    server.use(serve(answer(Object.fromEntries(IDS.slice(1).map((id) => [id, 'done'])))));
    render(Page);
    expect(await screen.findByText('Tout est en place')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: "Aller à l’accueil" })).toHaveAttribute('href', '/');
  });

  // req: EF-UX-001
  it('configures nothing itself: « Reprendre » for a step put aside, « Modifier » for a settled one', async () => {
    server.use(serve(answer({ shelves: 'later', sources: 'done' })));
    render(Page);
    await waitFor('shelves');
    expect(within(step('shelves')).getByRole('link', { name: 'Reprendre' })).toHaveAttribute('href', '/assistant/compte?step=shelves');
    expect(within(step('sources')).getByRole('link', { name: 'Modifier' })).toHaveAttribute('href', '/assistant/compte?step=sources');
    // no form, no field on this page: the steps are asked in the onboarding only
    expect(screen.queryByRole('button', { name: 'Créer les étagères' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Le faire ici' })).toBeNull();
    expect(document.querySelector('input')).toBeNull();
  });

  // req: ENF-OBS-005
  it('shows the refusal, and nothing of the list, to a member or a child', async () => {
    server.use(serve({ type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' }, 403));
    render(Page);
    expect(await screen.findByRole('heading', { level: 2, name: /hors de votre portée/ })).toBeInTheDocument();
    expect(screen.queryByText('Sources')).toBeNull();
  });

  // req: ENF-OBS-005
  it('tells a signed-out visitor to sign in', async () => {
    server.use(serve({ type: 'x', title: 'x', status: 401, code: 'unauthenticated' }, 401));
    render(Page);
    expect(await screen.findByRole('link', { name: /Se connecter|Connexion/ })).toBeInTheDocument();
  });
});
