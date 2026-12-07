import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import SourcesStep from './SourcesStep.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const row = (key: string, over: Record<string, unknown> = {}) => ({
  key, kind: 'library', state: 'off', code: null, since: null, loaded: true, active: false, family: false,
  family_proposed: true, reason: null, auth_mode: null, base_url: null, roles_unverified: false,
  has_settings: false, configured: true, ...over
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  server.use(
    http.get(`${BASE}/api/v1/sources`, () =>
      HttpResponse.json({ items: [row('gutenberg'), row('wikisource'), row('standardebooks')] })
    )
  );
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Sources step', () => {
  // req: EF-UX-001
  it('offers a checkable list, nothing checked, and passes with « Passer »', async () => {
    const onskip = vi.fn();
    render(SourcesStep, { onnext: vi.fn(), onskip });
    const user = userEvent.setup();
    const boxes = await screen.findAllByRole('checkbox');
    expect(boxes.length).toBeGreaterThanOrEqual(5);
    expect(boxes.every((box) => !(box as HTMLInputElement).checked)).toBe(true);
    expect(screen.getByText('Aucune source choisie pour l’instant')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Passer' }));
    expect(onskip).toHaveBeenCalled();
  });

  // req: EF-UX-001
  it('switches the free libraries checked on validation, and asks nothing more for them', async () => {
    const sent: unknown[] = [];
    server.use(
      http.put(`${BASE}/api/v1/sources/gutenberg/active`, async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ key: 'gutenberg', active: true });
      })
    );
    const onnext = vi.fn();
    render(SourcesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('checkbox', { name: /Gutenberg/ }));
    expect(screen.getByText('Une source choisie')).toBeInTheDocument();
    expect(sent).toEqual([]); // nothing is sent by ticking
    await user.click(screen.getByRole('button', { name: 'Valider' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(sent).toEqual([{ active: true }]);
    expect(onnext.mock.calls[0]![0]).toMatch(/Gutenberg/);
  });

  // req: EF-UX-001
  it('goes on to the settings only of what needs them: Suwayomi chosen opens its form', async () => {
    render(SourcesStep, { onnext: vi.fn(), onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('checkbox', { name: /Suwayomi/ }));
    await user.click(screen.getByRole('button', { name: 'Valider' }));
    expect(await screen.findByText('Où se trouve votre Suwayomi ?')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Passer cette source' })).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('switches off what was checked and is unchecked now, even when nothing is left checked', async () => {
    const off: string[] = [];
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json({
          items: [
            row('gutenberg', { active: true, state: 'ok' }),
            row('wikisource'),
            row('standardebooks'),
            row('suwayomi', { kind: 'service', active: true, state: 'ok' }),
            row('opds-1a2b3c4d', { kind: 'catalog', active: true, state: 'ok' })
          ]
        })
      ),
      http.put(`${BASE}/api/v1/sources/:key/active`, async ({ params, request }) => {
        const body = (await request.json()) as { active: boolean };
        if (!body.active) off.push(String(params.key));
        return HttpResponse.json({ key: params.key, active: body.active });
      })
    );
    const onnext = vi.fn();
    const onskip = vi.fn();
    render(SourcesStep, { onnext, onskip });
    const user = userEvent.setup();
    for (const name of [/Gutenberg/, /Suwayomi/, /J’ai un catalogue OPDS/]) {
      const box = await screen.findByRole('checkbox', { name });
      expect(box).toBeChecked();
      await user.click(box);
    }
    // nothing is left checked, but something was: it is validated, not skipped
    await user.click(screen.getByRole('button', { name: 'Valider' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(onskip).not.toHaveBeenCalled();
    expect(off.sort()).toEqual(['gutenberg', 'opds-1a2b3c4d', 'suwayomi']);
    expect(onnext.mock.calls[0]![0]).toMatch(/aucune/i);
  });

  // req: EF-UX-001
  it('asks for the mirror of a library that has none before it is switched on', async () => {
    const calls: string[] = [];
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json({ items: [row('gutenberg', { configured: false, has_settings: true }), row('wikisource'), row('standardebooks')] })
      ),
      http.patch(`${BASE}/api/v1/sources/gutenberg/settings`, async ({ request }) => {
        calls.push(`settings ${JSON.stringify(await request.json())}`);
        return HttpResponse.json({ fields: [], values: {}, secrets: {}, cookies: { set: false, fingerprint: null }, warnings: [] });
      }),
      http.put(`${BASE}/api/v1/sources/gutenberg/active`, () => (calls.push('on'), HttpResponse.json({ key: 'gutenberg', active: true })))
    );
    const onnext = vi.fn();
    render(SourcesStep, { onnext, onskip: vi.fn() });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('checkbox', { name: /Gutenberg/ }));
    await user.click(screen.getByRole('button', { name: 'Valider' }));
    expect(await screen.findByText('Choisir le miroir de la bibliothèque')).toBeInTheDocument();
    expect(calls).toEqual([]); // not switched on before its mirror is given
    await user.click(screen.getByRole('radio', { name: /gutenberg\.pglaf\.org/ }));
    await user.click(screen.getByRole('button', { name: 'Enregistrer et activer' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(calls[0]).toContain('"mirror_url":"https://gutenberg.pglaf.org"');
    expect(calls[1]).toBe('on');
  });

  // req: EF-UX-001
  it('names each box by its title alone and describes it by its note', async () => {
    render(SourcesStep, { onnext: vi.fn(), onskip: vi.fn() });
    const box = await screen.findByRole('checkbox', { name: 'Suwayomi' });
    expect(box).toHaveAccessibleDescription(/Télécharge les séries/);
  });
});
