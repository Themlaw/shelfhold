import { cleanup, render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './Reader.svelte';

import type { Browser } from '#lib/reader/browser.ts';
import type { GuardVerdict } from '#lib/reader/csp-guard.ts';

const engineSpy = vi.hoisted(() => ({
  opened: [] as unknown[],
  created: 0
}));
// the EPUB adapter pulls foliate-js in, which draws in a real browser (e2e/tests/m5_reader_epub.spec.ts)
vi.mock('#lib/reader/engines/foliate.ts', () => ({
  createEpubEngine: () => {
    engineSpy.created += 1;
    return {
      mediaTypes: ['application/epub+zip'],
      guards: { contentFilter: true },
      open: async (view: unknown) => void engineSpy.opened.push(view),
      goTo: () => undefined,
      next: () => undefined,
      previous: () => undefined,
      onLocator: () => () => undefined,
      onEnd: () => () => undefined,
      onError: () => () => undefined,
      destroy: () => undefined
    };
  }
}));

type Props = {
  carrierType: string;
  carrierId: string;
  scope: 'excerpt' | null;
  from?: string | null;
  guard?: () => Promise<GuardVerdict>;
  browser?: Browser | null;
};
let props: Props = {
  carrierType: 'unit',
  carrierId: 'U1',
  scope: null,
  guard: async () => 'ok'
};

const BASE = 'http://shelfhold.test';
const server = setupServer();

type Pub = Record<string, unknown>;
const publication = (over: Pub = {}): Pub => ({
  carrier_id: 'C1',
  carrier_type: 'content',
  expires_at: '2026-11-18T12:10:00Z',
  kind: 'pages',
  language: 'fr',
  number: '3',
  package: null,
  pages: [1, 2, 3].map((n) => ({ index: n, href: `/content/TICKET/p${n}.jpg`, media_type: 'image/jpeg' })), // the server counts from 1
  reading_direction: 'ltr',
  scope: 'full',
  series_id: '01HZZZZZZZZZZZZZZZZZZZZZZW',
  spine: [],
  title: 'Une série',
  ...over
});

let puts: Record<string, unknown>[] = [];
let asked: string[] = [];
let settingsPuts: Record<string, unknown>[] = [];
let settingsAnswer: { direction: string | null; comfort: Record<string, string> } = {
  direction: null,
  comfort: {}
};
let publicationQuery: string | null = null;

const serve = (pub: Pub) => [
  http.get(`${BASE}/api/reader/unit/U1/publication`, ({ request }) => {
    publicationQuery = new URL(request.url).search;
    return HttpResponse.json(pub);
  }),
  http.put(`${BASE}/api/reader/positions`, async ({ request }) => {
    puts.push((await request.json()) as Record<string, unknown>);
    return HttpResponse.json({ conflict: null, position: null });
  }),
  http.get(`${BASE}/api/reader/settings`, () => HttpResponse.json(settingsAnswer)),
  http.put(`${BASE}/api/reader/settings`, async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    settingsPuts.push(body);
    // the server answers what is effective now, once the choice is written
    const answer: { direction: string | null; comfort: Record<string, string> } = {
      direction: settingsAnswer.direction,
      comfort: { ...settingsAnswer.comfort }
    };
    if (body.kind === 'direction') answer.direction = String(body.value);
    else answer.comfort[String(body.key)] = String(body.value);
    return HttpResponse.json(answer);
  }),
  http.get(`${BASE}/content/TICKET/:name`, ({ params }) => {
    asked.push(String(params.name));
    return new HttpResponse(new Uint8Array(16), { headers: { 'Content-Type': 'image/jpeg' } });
  })
];

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
  const patched = globalThis.fetch; // the one the mock server answers through
  // a relative link into /content, as the manifest gives it, lives on the instance
  vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) =>
    patched(typeof input === 'string' && input.startsWith('/') ? `${BASE}${input}` : input, init)
  );
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => `blob:t/${Math.random()}`, revokeObjectURL: () => undefined }));
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  puts = [];
  asked = [];
  settingsPuts = [];
  settingsAnswer = { direction: null, comfort: {} };
  publicationQuery = null;
  props = { carrierType: 'unit', carrierId: 'U1', scope: null, guard: async () => 'ok' };
  engineSpy.opened = [];
  engineSpy.created = 0;
});
afterEach(() => {
  cleanup(); // the reader says where it was when it is left, while its handlers are still there
  server.resetHandlers();
});
afterAll(() => {
  server.close();
  vi.unstubAllGlobals();
});

describe('the reader of images', () => {
  // req: EF-LEC-001
  it('opens the first page, turns it with the keyboard and tells the screen reader', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    expect(await screen.findByRole('heading', { level: 1, name: /Une série/ })).toBeInTheDocument();
    expect(await screen.findByAltText('Page 1 sur 3')).toBeInTheDocument();
    await user.keyboard('{ArrowRight}');
    expect(await screen.findByAltText('Page 2 sur 3')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Page 2 sur 3');
    await user.click(screen.getByRole('button', { name: 'Page précédente' }));
    expect(await screen.findByAltText('Page 1 sur 3')).toBeInTheDocument();
  });

  // req: EF-LEC-001
  it('says so when the browser refuses to draw a page, instead of leaving an empty screen', async () => {
    server.use(...serve(publication()));
    render(Page, { props });
    const image = await screen.findByAltText('Page 1 sur 3');
    await waitFor(() => expect(image).toHaveAttribute('src'));
    image.dispatchEvent(new Event('error'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Cette page n’a pas pu s’afficher.');
  });

  // req: EF-LEC-001
  it('turns the arrows around for a book read right to left', async () => {
    server.use(...serve(publication({ reading_direction: 'rtl' })));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.keyboard('{ArrowLeft}');
    expect(await screen.findByAltText('Page 2 sur 3')).toBeInTheDocument();
  });

  // req: EF-LEC-007
  it('sends the position it reached, once, against the file the server chose', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.keyboard('{ArrowRight}{ArrowRight}');
    await waitFor(() => expect(puts).toHaveLength(1), { timeout: 3000 });
    expect(puts[0]?.device_id).toMatch(/^web-/);
    expect(puts[0]).toMatchObject({
      carrier_type: 'content',
      carrier_id: 'C1',
      scope: 'full',
      locator: { v: 1, type: 'page', index: 2, count: 3 }
    });
  });

  // req: EF-UX-006
  it('an extract says so, writes nothing and ends on a sentence, not a blank page', async () => {
    props = { ...props, scope: 'excerpt' };
    server.use(...serve(publication({ scope: 'excerpt' })));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    expect(publicationQuery).toBe('?scope=excerpt');
    expect(screen.getByText('Extrait')).toBeInTheDocument();
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}');
    expect(await screen.findByText('Fin de l’extrait')).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 1200));
    expect(puts).toEqual([]);
    expect(asked.every((name) => /^p[123]\.jpg$/.test(name))).toBe(true);
  });

  // req: EF-UX-006
  it('does not offer to read on in Kavita or anywhere else from an extract', async () => {
    server.use(...serve(publication({ scope: 'excerpt' })));
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    expect(screen.queryByRole('link', { name: /Kavita/ })).toBeNull();
  });

  // req: EF-LEC-002
  it('lays out a webtoon as a column', async () => {
    server.use(...serve(publication({ reading_direction: 'webtoon' })));
    const { container } = render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    expect(container.querySelector('[data-reader-column]')?.querySelectorAll('img')).toHaveLength(3);
  });

  // req: EF-LEC-001
  it.each([
    ['full_read_not_allowed', 409, 'Lecture entière refusée'],
    ['excerpt_unavailable', 409, 'Extrait indisponible']
  ])('says what is wrong, with the action, when the server answers %s', async (code, status, title) => {
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, () =>
        HttpResponse.json(
          { type: `/api/v1/problems/${code}`, title, status, code, action: 'Rien à faire ici.' },
          { status }
        )
      )
    );
    render(Page, { props });
    expect(await screen.findByRole('alert')).toHaveTextContent(title);
    expect(screen.queryByRole('img')).toBeNull();
  });

  const noCopy = (role: string) => [
    http.get(`${BASE}/api/reader/unit/U1/publication`, () =>
      HttpResponse.json(
        { type: '/api/v1/problems/no_readable_copy', title: 'Version neutralisée absente', status: 409, code: 'no_readable_copy', request_id: 'REQ-77', cause: 'Aucun dérivé neutralisé.' },
        { status: 409 }
      )
    ),
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'U', nav: [], role }))
  ];

  // req: EF-LEC-001
  it('says in one plain sentence that a book has no readable file, and brings the reader back to its sheet', async () => {
    server.use(...noCopy('member'));
    render(Page, { props: { ...props, from: '01HZZZZZZZZZZZZZZZZZZZZZZW' } });
    expect(await screen.findByText('Il n’y a pas de fichier pour l’instant.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Ce livre n’est pas encore lisible' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Voir d’autres livres' })).toHaveAttribute('href', '/bibliotheque');
    expect(screen.getByRole('link', { name: 'Revenir à la fiche' })).toHaveAttribute('href', '/oeuvre/01HZZZZZZZZZZZZZZZZZZZZZZW');
    expect(screen.queryByText(/neutralis/i)).toBeNull();
    expect(screen.queryByText(/REQ-77/)).toBeNull();
    expect(screen.queryByText('Détails pour l’administrateur')).toBeNull();
  });

  // req: EF-LEC-001, ENF-SEC-010
  it('tells a child to ask a parent and shows her no technical detail at all', async () => {
    server.use(...noCopy('child'));
    const { container } = render(Page, { props });
    expect(await screen.findByText('Ce livre n’est pas encore prêt. Demande à un parent.')).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/REQ-77|neutralis|409|no_readable_copy/);
    expect(container.querySelector('details')).toBeNull();
  });

  // req: EF-LEC-001
  it('folds the technical detail and the incident under a summary for the administrator', async () => {
    server.use(...noCopy('admin'));
    const { container } = render(Page, { props });
    const summary = await screen.findByText('Détails pour l’administrateur');
    const details = container.querySelector('details');
    expect(details).not.toHaveAttribute('open');
    expect(details).toContainElement(summary);
    expect(details).toHaveTextContent('Version neutralisée absente');
    expect(details).toHaveTextContent('REQ-77');
  });

  // req: EF-LEC-001, ENF-SEC-010
  it.each([
    [401, 'Se connecter', 'Erreur 401'],
    [403, 'Revenir à l’accueil', 'Erreur 403']
  ])('offers the way out of a %s, in the words of the library', async (status, action, code) => {
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, () =>
        HttpResponse.json({ type: '/api/v1/problems/x', title: 'Refusé', status, code: 'refused' }, { status })
      )
    );
    render(Page, { props });
    expect(await screen.findByRole('alert')).toHaveTextContent('Refusé');
    expect(screen.getByRole('heading', { level: 1, name: 'Refusé' })).toBeInTheDocument();
    expect(screen.getByText(code)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: action })).toBeInTheDocument();
  });

  // req: EF-LEC-001
  it('tells a hidden book from a missing one in no way at all', async () => {
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, () =>
        HttpResponse.json({ type: '/api/v1/problems/not_found', title: 'Introuvable', status: 404, code: 'not_found' }, { status: 404 })
      )
    );
    render(Page, { props });
    expect(await screen.findByRole('alert')).toHaveTextContent('Introuvable');
  });

  const epub = (over: Pub = {}) =>
    publication({
      kind: 'epub',
      pages: [],
      package: '/content/TICKET/OEBPS/content.opf',
      spine: [{ index: 1, href: '/content/TICKET/OEBPS/c1.xhtml', media_type: 'application/xhtml+xml' }],
      ...over
    });
  const chromium126: Browser = { family: 'chromium', version: 126 };

  // req: EF-LEC-003
  it('opens an EPUB with the EPUB engine, through the registry, and fetches nothing itself', async () => {
    server.use(...serve(epub()));
    render(Page, { props: { ...props, browser: chromium126 } });
    await waitFor(() => expect(engineSpy.opened).toHaveLength(1));
    expect(engineSpy.created).toBe(1);
    expect(asked).toEqual([]);
  });

  // req: EF-LEC-003
  it('proposes Kavita, and builds no EPUB engine, below the minimum browser', async () => {
    server.use(...serve(epub()));
    render(Page, { props: { ...props, browser: { family: 'safari', version: 16, minor: 3 } } });
    expect(await screen.findByRole('alert')).toHaveTextContent('Kavita');
    expect(engineSpy.created).toBe(0);
  });

  // req: EF-LEC-003
  it('refuses an EPUB when the browser is not known', async () => {
    server.use(...serve(epub()));
    render(Page, { props: { ...props, browser: null } });
    expect(await screen.findByRole('alert')).toHaveTextContent('Kavita');
    expect(engineSpy.created).toBe(0);
  });

  // req: ENF-SEC-004
  it('test_reader_refuses_to_mount_under_spa_csp: nothing is asked, nothing is drawn', async () => {
    let called = 0;
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, () => {
        called += 1;
        return HttpResponse.json(publication());
      })
    );
    render(Page, { props: { ...props, guard: async () => 'refused' } });
    expect(await screen.findByRole('alert')).toHaveTextContent('politique');
    expect(called).toBe(0);
    expect(engineSpy.created).toBe(0);
    expect(document.querySelector('[data-reader-page]')).toBeNull();
  });

  // req: ENF-SEC-004
  it('test_reader_metadata_rendered_as_text: a title is text, never markup', async () => {
    const title = '<img src=x onerror="window.__owned=1"><b>gras</b>';
    server.use(...serve(publication({ title })));
    const { container } = render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(title);
    expect(container.querySelector('h1 img, h1 b')).toBeNull();
    expect(container.querySelector('[onerror]')).toBeNull();
    expect(document.title).toBe(title);
    expect((window as unknown as Record<string, unknown>).__owned).toBeUndefined();
  });

  // req: ENF-SEC-004
  it('answers a key relayed from a book (the window is its target) without failing', async () => {
    server.use(...serve(publication()));
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    const key = new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true });
    expect(() => window.dispatchEvent(key)).not.toThrow();
    expect(await screen.findByAltText('Page 2 sur 3')).toBeInTheDocument();
  });

  // req: ENF-SEC-004
  it('the reader screen never writes markup: no `@html`, no `innerHTML`', async () => {
    const { readFileSync, readdirSync } = await import('node:fs');
    const dir = `${process.cwd()}/src/reader/`;
    for (const name of readdirSync(dir).filter((n) => n.endsWith('.svelte') || (n.endsWith('.ts') && !n.endsWith('.test.ts')))) {
      const text = readFileSync(dir + name, 'utf8');
      expect(text, name).not.toMatch(/@html|innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
    }
  });

  // req: EF-LEC-007
  it('writes nothing just because a book was opened: the place of another device is not replaced', async () => {
    server.use(...serve(publication({ reading_direction: 'webtoon' })));
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await new Promise((resolve) => setTimeout(resolve, 1200));
    expect(puts).toEqual([]);
  });

  // req: EF-LEC-001
  it('asks for new links, with the same scope, when the tickets ran out during a long reading', async () => {
    const queries: string[] = [];
    let first = true;
    server.use(
      http.get(`${BASE}/api/reader/unit/U1/publication`, ({ request }) => {
        queries.push(new URL(request.url).search);
        const fresh = !first;
        first = false;
        return HttpResponse.json(
          publication({
            pages: [1, 2, 3].map((n) => ({
              index: n,
              href: `/content/${fresh ? 'NEW' : 'OLD'}/p${n}.jpg`,
              media_type: 'image/jpeg'
            }))
          })
        );
      }),
      http.get(`${BASE}/content/OLD/:name`, () => new HttpResponse(null, { status: 404 })),
      http.get(`${BASE}/content/NEW/:name`, () => new HttpResponse(new Uint8Array(16), { headers: { 'Content-Type': 'image/jpeg' } }))
    );
    render(Page, { props });
    await waitFor(() => expect(screen.getByAltText('Page 1 sur 3')).toHaveAttribute('src'));
    expect(queries).toEqual(['', '?scope=full']);
  });

  // req: EF-LEC-006
  it('asks the portée when a comfort setting changes, and writes the answer', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.click(screen.getByRole('button', { name: 'Réglages de lecture' }));
    await user.click(screen.getByRole('radio', { name: 'Pleine largeur' }));
    expect(screen.getByText('Pour cet appareil ou partout ?')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Partout' }));
    await waitFor(() => expect(settingsPuts).toHaveLength(1));
    expect(settingsPuts[0]).toMatchObject({
      kind: 'comfort',
      key: 'fit',
      value: 'width',
      scope: 'everywhere'
    });
    expect('device_id' in (settingsPuts[0] ?? {})).toBe(false);
    // the other answer names the device
    await user.click(screen.getByRole('radio', { name: 'Toute la page à l’écran' }));
    await user.click(screen.getByRole('button', { name: 'Pour cet appareil' }));
    await waitFor(() => expect(settingsPuts).toHaveLength(2));
    expect(settingsPuts[1]).toMatchObject({
      kind: 'comfort',
      key: 'fit',
      value: 'contain',
      scope: 'device'
    });
    expect(typeof settingsPuts[1]?.device_id).toBe('string');
  });

  // req: EF-LEC-006
  it('writes the direction for the series being read, and the book turns around', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.click(screen.getByRole('button', { name: 'Réglages de lecture' }));
    await user.click(screen.getByRole('radio', { name: 'De droite à gauche' }));
    await waitFor(() => expect(settingsPuts).toHaveLength(1));
    expect(settingsPuts[0]).toMatchObject({
      kind: 'direction',
      key: '01HZZZZZZZZZZZZZZZZZZZZZZW',
      value: 'rtl',
      scope: 'everywhere'
    });
    await user.keyboard('{Escape}'); // the panel closes, the focus goes back to the controls
    await user.keyboard('{ArrowLeft}');
    expect(await screen.findByAltText('Page 2 sur 3')).toBeInTheDocument();
  });

  // req: EF-LEC-011
  it('reaches the first and the last page with Home and End', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.keyboard('{ArrowRight}{ArrowRight}');
    expect(await screen.findByAltText('Page 3 sur 3')).toBeInTheDocument();
    await user.keyboard('{Home}');
    expect(await screen.findByAltText('Page 1 sur 3')).toBeInTheDocument();
    await user.keyboard('{End}');
    expect(await screen.findByAltText('Page 3 sur 3')).toBeInTheDocument();
  });

  // req: EF-LEC-002
  it('says the first and the last page, and how far the reading went', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    expect(screen.getByText('Première page')).toBeInTheDocument();
    expect(screen.getByRole('progressbar', { name: 'Progression de la lecture' })).toHaveAttribute('aria-valuenow', '33');
    await user.keyboard('{End}');
    await screen.findByAltText('Page 3 sur 3');
    expect(screen.getByText('Dernière page')).toBeInTheDocument();
    expect(screen.queryByText('Première page')).toBeNull();
    expect(screen.getByRole('progressbar', { name: 'Progression de la lecture' })).toHaveAttribute('aria-valuenow', '100');
  });

  // req: EF-LEC-006
  it('closes the settings with their own button, and the scope question can be left unanswered', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.click(screen.getByRole('button', { name: 'Réglages de lecture' }));
    expect(screen.getByRole('button', { name: 'Réglages de lecture' })).toHaveAttribute('aria-expanded', 'true');
    await user.click(screen.getByRole('radio', { name: 'Pleine largeur' }));
    await user.click(screen.getByRole('button', { name: 'Annuler' }));
    expect(settingsPuts).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Fermer les réglages' }));
    expect(screen.queryByRole('radio', { name: 'Pleine largeur' })).toBeNull();
  });

  // req: EF-LEC-011
  it('opens the help with ?, and Escape gives the focus back to the controls', async () => {
    server.use(...serve(publication()));
    const user = userEvent.setup();
    render(Page, { props });
    await screen.findByAltText('Page 1 sur 3');
    await user.keyboard('?');
    expect(await screen.findByRole('heading', { name: 'Aide du lecteur' })).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('heading', { name: 'Aide du lecteur' })).toBeNull();
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Quitter la lecture' })).toHaveFocus()
    );
  });
});
