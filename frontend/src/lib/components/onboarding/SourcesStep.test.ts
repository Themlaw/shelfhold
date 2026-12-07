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
  has_settings: false, ...over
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
});
