import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import ShelvesStep from './ShelvesStep.svelte';

// L92: the shelves step of the journey starts from the shelves the instance already holds
// (« Manga » made by a first installation), says what the sources bring and how many series wait
// for a shelf, and links the shelf that exists to the reader in one click — the same gesture as
// `shelfhold shelf create --max-age keep`, no shelf made a second time.
const BASE = 'http://shelfhold.test';
const server = setupServer();

const shelf = (name: string, over: Record<string, unknown> = {}) => ({
  name,
  phrase: `Les livres sont rangés dans l’étagère « ${name} »`,
  created: true,
  linked: false,
  adult: true,
  ...over
});
const target = (over: Record<string, unknown> = {}) => ({
  id: '01JTARG000000000000000000A',
  name: 'kavita',
  kind: 'kavita',
  key_expires_at: null,
  ...over
});
const state = (over: Record<string, unknown> = {}) => ({
  targets: [target()],
  destinations: [],
  first_run: false,
  shelves: [
    shelf('Manga'),
    shelf('Comics et BD'),
    shelf('Livres'),
    shelf('Famille', { adult: false })
  ],
  sources: [{ key: 'gutenberg', family: true }, { key: 'wikisource', family: true }],
  following: [{ key: 'suwayomi', series: 39 }],
  awaiting_shelf: 39,
  keyring_exported: false,
  jurisdiction: { country: 'FR', confirmed: false },
  ...over
});
const REFUSED = 'Cette étagère est déjà reliée à un autre dossier.';
const failed = (code: string) =>
  HttpResponse.json({ type: `/api/v1/problems/${code}`, title: REFUSED, status: 409, code }, { status: 409 });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  server.use(http.get(`${BASE}/api/v1/setup/state`, () => HttpResponse.json(state())));
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Étagères : l’étape du parcours', () => {
  // req: EF-UX-001
  it('starts from the shelves that exist instead of proposing to make new ones', async () => {
    render(ShelvesStep, { onnext: vi.fn(), onskip: vi.fn() });
    expect(await screen.findByText(/Les livres sont rangés dans l’étagère « Manga »/)).toBeInTheDocument();
    expect(screen.getByText(/Les livres sont rangés dans l’étagère « Famille »/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Créer les étagères' })).toBeNull();
  });

  // req: EF-SRC-009, EF-UX-001
  it('says what each source brings and how many series wait for a shelf', async () => {
    render(ShelvesStep, { onnext: vi.fn(), onskip: vi.fn() });
    expect(await screen.findByText('Suwayomi suit 39 séries')).toBeInTheDocument();
    expect(screen.getByText('39 séries attendent une étagère.')).toBeInTheDocument();
  });

  // req: EF-UX-001, EF-SRC-009
  it('links the shelf that exists to the reader in one click, and hands the step on', async () => {
    let sent: unknown = null;
    let family: unknown = null;
    server.use(
      http.put(`${BASE}/api/v1/setup/sources/family`, async ({ request }) => {
        family = await request.json();
        return HttpResponse.json({ family: ['gutenberg'] });
      }),
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          { shelf_id: '01JSHLF000000000000000000A', destination_id: '01JDEST00000000000000000A', created: false },
          { status: 201 }
        );
      })
    );
    const onnext = vi.fn();
    render(ShelvesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ranger les séries sur « Manga »' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    // the shelf that is there, as it stands: no ceiling is asked, the folder carries its name
    expect(sent).toEqual({ name: 'Manga', max_age: 'keep', target: 'kavita', subpath: 'Manga' });
    // the family choice of the step is kept with the same gesture (D13)
    expect(family).toEqual({ source_keys: ['gutenberg', 'wikisource'] });
    expect(onnext.mock.calls[0]![0]).toMatch(/« Manga »/);
  });

  // req: EF-UX-001
  it('makes the shelves when the instance holds none yet', async () => {
    server.use(
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json(
          state({
            shelves: [shelf('Manga', { created: false }), shelf('Livres', { created: false })],
            following: [],
            awaiting_shelf: 0
          })
        )
      ),
      http.post(`${BASE}/api/v1/shelves/precreate`, () => HttpResponse.json({ created: ['Manga', 'Livres'] }, { status: 201 })),
      http.put(`${BASE}/api/v1/setup/sources/family`, () => HttpResponse.json({ family: ['gutenberg'] }))
    );
    const onnext = vi.fn();
    render(ShelvesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Créer les étagères' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
  });

  // req: EF-UX-001, EF-SRC-009
  it('says the series will wait when no reader is linked yet', async () => {
    server.use(
      http.get(`${BASE}/api/v1/setup/state`, () => HttpResponse.json(state({ targets: [] })))
    );
    render(ShelvesStep, { onnext: vi.fn(), onskip: vi.fn() });
    expect(await screen.findByText(/Aucun lecteur n’est encore relié/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Ranger les séries/ })).toBeNull();
  });

  // req: EF-UX-001, EF-USR-024
  it('says what the server refused in place, and passes nothing on', async () => {
    server.use(http.post(`${BASE}/api/v1/setup/shelf`, () => failed('shelf.name_taken')));
    const onnext = vi.fn();
    render(ShelvesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ranger les séries sur « Manga »' }));
    expect(await screen.findByText(REFUSED)).toBeInTheDocument();
    expect(onnext).not.toHaveBeenCalled();
  });
});
