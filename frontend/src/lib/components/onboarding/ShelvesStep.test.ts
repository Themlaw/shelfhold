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
    // the shelf that is there, as it stands: no ceiling is asked, and the folder is the server's
    // business (« Bandes dessinées » is a name, not a path)
    expect(sent).toEqual({ name: 'Manga', max_age: 'keep', target: 'kavita' });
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

describe('Étagères : tous les lecteurs, et les chemins de travers', () => {
  // req: EF-UX-001, EF-EXP-002
  it('links to a reader that is not a Kavita (a folder, a Komga: #530 adds them)', async () => {
    let sent: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json(
          state({
            targets: [target({ id: '01JTARG000000000000000000B', name: 'dossier', kind: 'native_folder' })]
          })
        )
      ),
      http.put(`${BASE}/api/v1/setup/sources/family`, () => HttpResponse.json({ family: ['gutenberg'] })),
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ shelf_id: 'S', destination_id: 'D', created: true }, { status: 201 });
      })
    );
    const onnext = vi.fn();
    render(ShelvesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ranger les séries sur « Manga »' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(sent).toEqual({ name: 'Manga', max_age: 'keep', target: 'dossier' });
  });

  // req: EF-UX-001
  it('links to the reader the address asked for, not the first one', async () => {
    let sent: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json(
          state({
            targets: [
              target({ id: 'T1', name: 'kavita' }),
              target({ id: 'T2', name: 'salon', kind: 'komga' })
            ]
          })
        )
      ),
      http.put(`${BASE}/api/v1/setup/sources/family`, () => HttpResponse.json({ family: ['gutenberg'] })),
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ shelf_id: 'S', destination_id: 'D', created: true }, { status: 201 });
      })
    );
    // `target` is also a render option: the props go under `props`
    render(ShelvesStep, { props: { onnext: vi.fn(), onskip: vi.fn(), target: 'T2' } });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ranger les séries sur « Manga »' }));
    await vi.waitFor(() => expect(sent).not.toBeNull());
    expect(sent).toEqual({ name: 'Manga', max_age: 'keep', target: 'salon' });
  });

  // req: EF-UX-001, EF-SRC-009
  it('makes the shelves and links the first one at once on a new instance', async () => {
    const calls: string[] = [];
    const made = state();
    server.use(
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json(
          calls.includes('precreate')
            ? made
            : state({
                shelves: [shelf('Manga', { created: false }), shelf('Livres', { created: false })],
                following: [],
                awaiting_shelf: 0
              })
        )
      ),
      http.post(`${BASE}/api/v1/shelves/precreate`, () => {
        calls.push('precreate');
        return HttpResponse.json({ created: ['Manga', 'Livres'] }, { status: 201 });
      }),
      http.put(`${BASE}/api/v1/setup/sources/family`, () => {
        calls.push('family');
        return HttpResponse.json({ family: ['gutenberg', 'wikisource'] });
      }),
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        calls.push(`link ${JSON.stringify(await request.json())}`);
        return HttpResponse.json({ shelf_id: 'S', destination_id: 'D', created: true }, { status: 201 });
      })
    );
    const onnext = vi.fn();
    render(ShelvesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Créer les étagères' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(calls).toEqual([
      'precreate',
      'family',
      'link {"name":"Manga","max_age":"keep","target":"kavita"}'
    ]);
  });

  // req: EF-UX-001, EF-EXP-050
  it('offers to make an adult shelf when only the family one exists', async () => {
    let sent: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json(state({ shelves: [shelf('Famille', { adult: false })], following: [], awaiting_shelf: 0 }))
      ),
      http.put(`${BASE}/api/v1/setup/sources/family`, () => HttpResponse.json({ family: ['gutenberg'] })),
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ shelf_id: 'S', destination_id: 'D', created: true }, { status: 201 });
      })
    );
    const onnext = vi.fn();
    render(ShelvesStep, { onnext, onskip: vi.fn() });
    expect(await screen.findByText(/Aucune étagère adulte/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Créer une étagère pour les adultes' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(sent).toEqual({ name: 'Adultes', max_age: '18+', target: 'kavita' });
    expect(screen.queryByText('Toutes vos étagères adultes sont déjà reliées à un lecteur.')).toBeNull();
  });

  // req: EF-SRC-009
  it('says when the series will be filed, so that the step does not look done', async () => {
    render(ShelvesStep, { onnext: vi.fn(), onskip: vi.fn() });
    expect(
      await screen.findByText('Les séries seront rangées au prochain passage de la source.')
    ).toBeInTheDocument();
  });
});
