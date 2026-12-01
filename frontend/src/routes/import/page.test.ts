import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const entry = (path: string, state: string, extra: Record<string, unknown> = {}) => ({
  path, state, reason: null, message: null, size: 2048, first_seen_at: '2026-11-30T10:00:00Z',
  decided_at: null, ...extra
});
const folder = (extra: Record<string, unknown> = {}) =>
  HttpResponse.json({ configured: true, counts: {}, entries: [], truncated: false, ...extra });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
class FakeSource {
  static all: FakeSource[] = [];
  listeners = new Map<string, ((event: MessageEvent<string>) => void)[]>();
  onerror: ((event: Event) => void) | null = null;
  constructor(public url: string) {
    FakeSource.all.push(this);
  }
  addEventListener(name: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(name, [...(this.listeners.get(name) ?? []), listener]);
  }
  close() {}
  emit(name: string, data: string) {
    for (const listener of this.listeners.get(name) ?? []) listener({ data } as MessageEvent<string>);
  }
}

beforeEach(() => {
  document.cookie = 'csrf=tok123';
  FakeSource.all = [];
  vi.stubGlobal('EventSource', FakeSource);
});
afterEach(() => {
  server.resetHandlers();
  vi.unstubAllGlobals();
});
afterAll(() => server.close());

describe('Import', () => {
  // req: EF-SRC-012
  it('lists the files with the reason of a refusal in words', async () => {
    server.use(
      http.get(`${BASE}/api/v1/imports/folder`, () =>
        folder({
          counts: { refused: 1, stored: 1 },
          entries: [
            entry('Un livre.cbz', 'refused', { reason: 'import.unreadable', message: 'Archive illisible.' }),
            entry('ok.cbz', 'stored', { decided_at: '2026-11-30T10:01:00Z' })
          ]
        })
      )
    );
    render(Page);
    expect(await screen.findByText('Un livre.cbz')).toBeTruthy();
    expect(screen.getByText('Archive illisible.')).toBeTruthy();
    expect(screen.getByText('ok.cbz')).toBeTruthy();
  });

  // req: EF-SRC-012
  it('says what an empty folder means and scans it on request', async () => {
    let scans = 0;
    server.use(
      http.get(`${BASE}/api/v1/imports/folder`, () => folder()),
      http.post(`${BASE}/api/v1/imports/scan`, () => {
        scans += 1;
        return HttpResponse.json({}, { status: 202 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByText("Le dossier n'a pas encore été scanné, ou rien n'y a été trouvé.")).toBeTruthy();
    const [first] = screen.getAllByRole('button', { name: 'Scanner maintenant' });
    await user.click(first as HTMLElement);
    expect(await screen.findByText(/Le scan est demandé/)).toBeTruthy();
    expect(scans).toBe(1);
  });

  // req: EF-SRC-012
  it('follows the import by itself after a scan, shows the folder and calls an imported file imported', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let reads = 0;
      server.use(
        http.get(`${BASE}/api/v1/imports/folder`, () => {
          reads += 1;
          return reads < 2
            ? folder({ folder: '/import', counts: {}, entries: [] })
            : folder({
                folder: '/import',
                counts: { removed: 1 },
                entries: [entry('Petit traité de la sieste.epub', 'removed', { decided_at: '2026-11-30T10:01:00Z' })]
              });
        }),
        http.post(`${BASE}/api/v1/imports/scan`, () => HttpResponse.json({}, { status: 202 }))
      );
      render(Page);
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      expect((await screen.findByTestId('import-folder-path')).textContent).toContain('/import');
      const [first] = screen.getAllByRole('button', { name: 'Scanner maintenant' });
      await user.click(first as HTMLElement);
      expect(await screen.findByTestId('import-following')).toBeTruthy();
      await vi.advanceTimersByTimeAsync(3100); // no reload by hand: the list asks again
      expect(await screen.findByText('Petit traité de la sieste.epub')).toBeTruthy();
      expect(screen.getByText('Importé')).toBeTruthy();
      expect(screen.queryByText(/retirés du dossier/)).toBeNull();
      await vi.advanceTimersByTimeAsync(10000); // nothing waits any more: it stops asking
      expect(screen.queryByTestId('import-following')).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  // req: EF-SRC-012
  it('refreshes by itself when a book is stored, and on a button, never saying the folder is empty while it is read', async () => {
    let reads = 0;
    server.use(
      http.get(`${BASE}/api/v1/imports/folder`, () => {
        reads += 1;
        return reads < 3
          ? folder({ folder: '/import', counts: {}, entries: [] })
          : folder({ folder: '/import', counts: { stored: 1 }, entries: [entry('a.cbz', 'stored')] });
      }),
      http.post(`${BASE}/api/v1/imports/scan`, () => HttpResponse.json({}, { status: 202 }))
    );
    render(Page);
    const user = userEvent.setup();
    await screen.findByTestId('import-folder-path');
    await user.click(screen.getAllByRole('button', { name: 'Actualiser' })[0] as HTMLElement); // 2nd read: still empty
    await user.click(screen.getAllByRole('button', { name: 'Scanner maintenant' })[0] as HTMLElement);
    expect(await screen.findByTestId('import-waiting')).toBeTruthy();
    expect(screen.queryByText(/pas encore été scanné/i)).toBeNull();
    const stored = JSON.stringify({ type: 'unit.stored', visibility: 'household', payload: {}, occurred_at: 'x', title: null, title_masked: false });
    FakeSource.all[0]?.emit('unit.stored', stored); // 3rd read: the book is there
    expect(await screen.findByText('a.cbz')).toBeTruthy();
  });

  // req: EF-SRC-012
  it('points to the configuration when no import folder is set, with no scan button', async () => {
    server.use(http.get(`${BASE}/api/v1/imports/folder`, () => folder({ configured: false })));
    render(Page);
    expect(await screen.findByText("Aucun dossier d'import n'est réglé.")).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Scanner maintenant' })).toBeNull();
  });

  // req: EF-BIB-025
  it('shows the series a regroup would make, then applies it call after call', async () => {
    const bodies: unknown[] = [];
    let applied = 0;
    server.use(
      http.get(`${BASE}/api/v1/imports/folder`, () => folder({ counts: { stored: 2 }, entries: [entry('a.cbz', 'stored')] })),
      http.post(`${BASE}/api/v1/imports/regroup`, async ({ request }) => {
        const body = (await request.json()) as { apply: boolean };
        bodies.push(body);
        if (!body.apply) {
          return HttpResponse.json({
            applied: false, merged_works: 3, groups: [
              { title: 'Alpha', units: 3, numbers: ['1', '2', '3'], authors: [], joins_existing: false, works: ['w1', 'w2', 'w3'] }
            ]
          });
        }
        applied += 1;
        return HttpResponse.json({ applied: true, merged_works: 3, series: 1, remaining: applied === 1 ? 1 : 0 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Voir ce qui serait regroupé' }));
    expect(await screen.findByText('Alpha')).toBeTruthy();
    expect(bodies).toEqual([{ apply: false }]);
    await user.click(screen.getByRole('button', { name: 'Regrouper' }));
    const buttons = await screen.findAllByRole('button', { name: 'Regrouper' });
    await user.click(buttons[buttons.length - 1] as HTMLElement);
    expect(await screen.findByText('2 séries regroupées.')).toBeTruthy();
    expect(applied).toBe(2);
  });
});
