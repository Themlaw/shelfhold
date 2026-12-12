import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import ReaderStep from './ReaderStep.svelte';

const BASE = 'http://shelfhold.test';
const KEY = ['synthetic', 'kavita', 'key', '0099'].join('-');
const server = setupServer();
const target = {
  id: 'T1', name: 'kavita', kind: 'kavita', partitioning: 'none', url: 'http://kavita:5000', account: 'reader-admin',
  key_expires_at: '2027-02-11T09:00:00Z', waiting_state: null, version: '0.9.1', roots: [], shelves: []
};
const shelf = (name: string) => ({ name, phrase: name, created: true });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Reader step: Kavita connected in the onboarding', () => {
  // req: EF-UX-001
  it('connects Kavita, then « Continuer » links the shelf of the books and goes on', async () => {
    const linked: unknown[] = [];
    server.use(
      http.post(`${BASE}/api/v1/targets`, () => HttpResponse.json({ id: 'T1' }, { status: 201 })),
      http.get(`${BASE}/api/v1/targets`, () => HttpResponse.json({ items: [target] })),
      http.get(`${BASE}/api/v1/setup/state`, () =>
        HttpResponse.json({ shelves: [shelf('Manga'), shelf('Livres'), shelf('Famille')], sources: [], destinations: [] })
      ),
      http.post(`${BASE}/api/v1/setup/shelf`, async ({ request }) => {
        linked.push(await request.json());
        return HttpResponse.json({ shelf_id: 'S1', destination_id: 'D1', created: false }, { status: 201 });
      })
    );
    const onnext = vi.fn();
    const onconnected = vi.fn();
    render(ReaderStep, { onnext, onskip: vi.fn(), onconnected });
    const user = userEvent.setup();
    await user.click(screen.getByRole('radio', { name: /Kavita/ }));
    await user.click(screen.getByRole('button', { name: 'Valider' }));
    await user.type(await screen.findByLabelText(/Adresse de Kavita/), 'http://kavita:5000');
    await user.click(screen.getByRole('button', { name: /Valider l.adresse/ }));
    await user.click(screen.getByRole('radio', { name: /^J'ai une clé Kavita/ }));
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await user.type(screen.getByLabelText(/Clé Kavita/), KEY);
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await user.click(screen.getByLabelText(/j'ai compris/));
    await user.click(screen.getByRole('button', { name: 'Connecter Kavita' }));
    expect(await screen.findByText('Kavita est connecté.')).toBeInTheDocument();
    expect(onconnected).toHaveBeenCalled();
    expect(onnext).not.toHaveBeenCalled(); // nothing goes on before « Continuer »
    await user.click(screen.getByRole('button', { name: 'Continuer' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    // only the shelf of the books, in the folder of the same name, kept as it is
    expect(linked).toEqual([{ name: 'Livres', target: 'kavita', max_age: 'keep', subpath: 'Livres' }]);
    expect(onnext.mock.calls[0]![0]).toMatch(/kavita:5000/);
  });

  // req: EF-UX-001, EF-INT-024
  it('offers Komga, a Kobo and a simple folder, and adds the one it is given', async () => {
    const sent: unknown[] = [];
    server.use(
      http.post(`${BASE}/api/v1/targets/native-folder`, async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ id: 'T5' }, { status: 201 });
      })
    );
    const onnext = vi.fn();
    render(ReaderStep, { onnext, onskip: vi.fn(), onconnected: vi.fn() });
    const user = userEvent.setup();
    for (const name of [/^Komga/, /^Liseuse Kobo/, /^Un simple dossier/]) {
      expect(screen.getByRole('radio', { name })).toBeInTheDocument();
    }
    // the same form as in the settings, not a later step of the journey
    await user.click(screen.getByRole('radio', { name: /^Un simple dossier/ }));
    await user.click(screen.getByRole('button', { name: 'Valider' }));
    await user.type(await screen.findByLabelText(/Dossier vu par Shelfhold/), '/library/depot');
    await user.click(screen.getByRole('button', { name: 'Ajouter' }));
    await vi.waitFor(() => expect(onnext).toHaveBeenCalled());
    expect(sent).toEqual([{ name: 'native-folder', path_map: [{ local: '/library/depot', remote: '/library/depot', mode: 'rw' }] }]);
    expect(onnext.mock.calls[0]![0]).toBe('Un simple dossier est ajouté.');
  });
});
