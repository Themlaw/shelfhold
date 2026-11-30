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
  // req: EF-SRC-014
  it('lists every source with its state, not only the unwell ones, each with a way to its sheet', async () => {
    server.use(
      serve([
        source('suwayomi', 'ok', { base_url: 'http://suwayomi:4567' }),
        source('gutenberg', 'degraded', { kind: 'library', code: 'source.broken' }),
        source('wikisource', 'off', { kind: 'library', active: false })
      ])
    );
    render(Page);
    expect(await screen.findByText('Project Gutenberg (libre de droits aux États-Unis)')).toBeInTheDocument();
    expect(screen.getByText('Suwayomi')).toBeInTheDocument();
    expect(screen.getByText('Wikisource')).toBeInTheDocument();
    expect(screen.getByText('http://suwayomi:4567')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Suwayomi' })).toHaveAttribute('href', '/sources/suwayomi');
    expect(screen.getByText('Une source ne répond pas comme il faut')).toBeInTheDocument();
    expect(screen.queryByText('Toutes les sources répondent')).toBeNull();
    expect(screen.getByRole('link', { name: 'Ajouter une source' })).toHaveAttribute('href', '/sources/ajouter');
  });

  // req: EF-UX-008
  it('says every source answers only when there is at least one and none is unwell', async () => {
    server.use(serve([source('suwayomi', 'ok')]));
    render(Page);
    expect(await screen.findByText('Toutes les sources répondent')).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('with no source, says what that means and offers to add one (no loop to Santé)', async () => {
    server.use(serve([]));
    render(Page);
    expect(await screen.findByText("Aucune source n'est encore ajoutée")).toBeInTheDocument();
    expect(screen.queryByText('Toutes les sources répondent')).toBeNull();
    const add = screen.getAllByRole('link', { name: 'Ajouter une source' });
    expect(add[0]).toHaveAttribute('href', '/sources/ajouter');
    expect(screen.queryByRole('link', { name: 'Ouvrir la page Santé' })).toBeNull();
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
    expect(screen.queryByText('Toutes les sources répondent')).toBeNull();
    expect(screen.queryByText("Aucune source n'est encore ajoutée")).toBeNull();
  });
});
