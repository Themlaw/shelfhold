import { render, screen } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

const source = (key: string, state: string, over: Record<string, unknown> = {}) => ({
  key,
  kind: 'service',
  state,
  code: null,
  since: null,
  loaded: true,
  active: true,
  family: false,
  family_proposed: false,
  reason: null,
  auth_mode: null,
  base_url: null,
  roles_unverified: false,
  has_settings: false,
  ...over
});
const serve = (items: unknown[]) =>
  http.get(`${BASE}/api/v1/sources`, () => HttpResponse.json({ items } as never));

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Sources page', () => {
  // req: EF-SRC-014, EF-UX-001
  it('lists the kinds of source, each inactive until the instance holds one, with « Voir la source »', async () => {
    server.use(serve([])); // nothing held: the kinds are known in advance all the same
    render(Page);
    expect(await screen.findByRole('heading', { level: 2, name: 'Suwayomi' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Catalogue OPDS' })).toBeInTheDocument();
    expect(screen.getAllByText('Inactive')).toHaveLength(2);
    const open = screen.getAllByRole('link', { name: /Voir la source/ });
    expect(open.map((link) => link.getAttribute('href'))).toEqual(['/sources/suwayomi', '/sources/opds']);
    // nothing is added from this page: the kinds are fixed
    expect(screen.queryByRole('link', { name: /Ajouter/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /Ajouter/ })).toBeNull();
    expect(screen.queryByText("Aucune source n'est encore ajoutée")).toBeNull();
  });

  // req: EF-SRC-014
  it('says the state of a kind that is held, and folds the free libraries into OPDS', async () => {
    server.use(
      serve([
        source('suwayomi', 'degraded', { base_url: 'http://suwayomi:4567', code: 'source.broken' }),
        source('gutenberg', 'ok', { kind: 'library' }),
        source('wikisource', 'off', { kind: 'library', active: false }),
        source('lncrawl', 'ok')
      ])
    );
    render(Page);
    expect(await screen.findByText('Dégradée')).toBeInTheDocument();
    expect(screen.getByText('Une source ne répond pas comme il faut')).toBeInTheDocument();
    // the libraries are no kind of their own: one OPDS entry says how many are on
    expect(screen.queryByRole('heading', { level: 2, name: /Gutenberg/ })).toBeNull();
    expect(screen.getByText(/Un est actif\./)).toBeInTheDocument();
    // a kind the server names beyond the two known ones follows them
    expect(screen.getByRole('heading', { level: 2, name: 'Lightnovel Crawler' })).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: /Voir la source/ }).map((l) => l.getAttribute('href'))).toEqual([
      '/sources/suwayomi',
      '/sources/opds',
      '/sources/lncrawl'
    ]);
  });

  // req: EF-UX-001
  it('shows Suwayomi inactive once it is switched off, whatever it was connected to', async () => {
    server.use(serve([source('suwayomi', 'off', { active: false, base_url: 'http://suwayomi:4567' })]));
    render(Page);
    expect(await screen.findAllByText('Inactive')).toHaveLength(2);
  });

  // req: EF-UX-001
  it('leads the old « add a source » address to the catalogue of kinds', async () => {
    const { load } = await import('./ajouter/+page.ts');
    let thrown: { status?: number; location?: string } = {};
    try {
      load();
    } catch (error) {
      thrown = error as typeof thrown;
    }
    expect(thrown).toMatchObject({ status: 307, location: '/sources' });
  });

  // req: EF-UX-001
  it('keeps a sheet for a free library (its settings) and sends a catalogue to its list', async () => {
    const { load } = await import('./[kind]/+page.ts');
    const visit = (kind: string) => {
      try {
        load({ params: { kind } });
        return null;
      } catch (error) {
        return error as { status?: number; location?: string };
      }
    };
    expect(visit('gutenberg')).toBeNull(); // its mirror is set there: no redirection
    expect(visit('wikisource')).toBeNull();
    expect(visit('suwayomi')).toBeNull();
    expect(visit('opds')).toMatchObject({ status: 307, location: '/sources/opds' });
    expect(visit('opds-1a2b3c4d')).toMatchObject({ status: 307, location: '/sources/opds' });
  });

  // req: EF-SRC-014
  it('shows the refusal to a role the server refuses, never an empty list', async () => {
    server.use(
      http.get(`${BASE}/api/v1/sources`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' },
          { status: 403 }
        )
      )
    );
    render(Page);
    expect(await screen.findByRole('heading', { name: /hors de votre portée/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Voir la source/ })).toBeNull();
  });
});
