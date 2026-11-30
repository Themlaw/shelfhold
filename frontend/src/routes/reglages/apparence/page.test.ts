import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const invalidateAll = vi.hoisted(() => vi.fn(async () => {}));
vi.mock('$app/navigation', () => ({ invalidateAll }));
const pageState = vi.hoisted(() => ({ data: {} as Record<string, unknown> }));
vi.mock('$app/state', () => ({ page: pageState }));

const BASE = 'http://shelfhold.test';
const server = setupServer();
const prefs = (scheme: string, language: string = 'fr', theme: string = 'bibliotheque') => ({
  theme,
  chosen_theme: theme === 'bibliotheque' ? null : theme,
  available_themes: ['bibliotheque', 'console', 'galerie', 'calme'],
  color_scheme: scheme,
  language
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  invalidateAll.mockClear();
  pageState.data = {};
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Appearance screen', () => {
  // req: EF-UX-012
  it('saves the color scheme, then has the root layout read it again', async () => {
    let patched: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/me/preferences`, () => HttpResponse.json(prefs('auto'))),
      http.patch(`${BASE}/api/v1/me/preferences`, async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json(prefs('dark'));
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText('Schéma de couleurs'), 'Sombre');
    await user.click(screen.getByRole('button', { name: 'Enregistrer' }));
    expect(await screen.findByText('Enregistré.')).toBeTruthy();
    expect(patched).toEqual({ color_scheme: 'dark' });
    expect(invalidateAll).toHaveBeenCalledOnce(); // the layout applies it: no screen touches the theme
  });

  // req: ENF-I18N-001
  it('saves the interface language and applies it at once', async () => {
    let patched: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/me/preferences`, () => HttpResponse.json(prefs('auto'))),
      http.patch(`${BASE}/api/v1/me/preferences`, async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json(prefs('auto', 'en'));
      })
    );
    render(Page);
    await userEvent.setup().selectOptions(await screen.findByLabelText("Langue de l'interface"), 'English');
    expect(patched).toEqual({ language: 'en' });
    expect(invalidateAll).toHaveBeenCalledOnce(); // the layout reads the preference again
  });

  // req: EF-UX-012
  it('offers the themes the server delivers, named in the language of the interface', async () => {
    server.use(http.get(`${BASE}/api/v1/me/preferences`, () => HttpResponse.json(prefs('auto'))));
    render(Page);
    const select = await screen.findByLabelText('Thème');
    const names = Array.from((select as HTMLSelectElement).options).map((o) => o.textContent);
    expect(names).toEqual([
      'Papier et encre',
      'Papier et encre — dense',
      'Papier et encre — contraste',
      'Papier et encre — sépia, sans animation'
    ]);
    expect((select as HTMLSelectElement).value).toBe('bibliotheque');
  });

  // req: EF-UX-012
  it('saves the theme at once, then has the root layout apply it', async () => {
    let patched: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/me/preferences`, () => HttpResponse.json(prefs('auto'))),
      http.patch(`${BASE}/api/v1/me/preferences`, async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json(prefs('auto', 'fr', 'console'));
      })
    );
    render(Page);
    await userEvent.setup().selectOptions(await screen.findByLabelText('Thème'), 'Papier et encre — dense');
    expect(await screen.findByText('Enregistré.')).toBeTruthy();
    expect(patched).toEqual({ theme: 'console' });
    expect(invalidateAll).toHaveBeenCalledOnce();
  });

  // req: EF-UX-012
  it('keeps the old choice and says so when the server refuses the theme', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me/preferences`, () => HttpResponse.json(prefs('auto'))),
      http.patch(`${BASE}/api/v1/me/preferences`, () => new HttpResponse(null, { status: 422 }))
    );
    render(Page);
    const select = (await screen.findByLabelText('Thème')) as HTMLSelectElement;
    await userEvent.setup().selectOptions(select, 'Papier et encre — dense');
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(select.value).toBe('bibliotheque');
    expect(invalidateAll).not.toHaveBeenCalled();
  });

  // req: EF-UX-012, EF-USR-006
  it('offers a child the light or dark page and nothing else: no theme names, no language', async () => {
    pageState.data = { user: { name: 'Lou', role: 'child' } };
    server.use(http.get(`${BASE}/api/v1/me/preferences`, () => HttpResponse.json(prefs('auto'))));
    render(Page);
    expect(await screen.findByLabelText('Clair ou sombre')).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Comme ma tablette' })).toBeInTheDocument();
    expect(screen.queryByLabelText('Thème')).toBeNull();
    expect(screen.queryByLabelText('Schéma de couleurs')).toBeNull();
    expect(screen.queryByLabelText(/Langue/)).toBeNull();
    expect(document.body.textContent).not.toMatch(/English|sépia/);
  });
});
