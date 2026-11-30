import { render, screen } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import UnratedNotice from './UnratedNotice.svelte';

const pageState = vi.hoisted(() => ({ data: {} as Record<string, unknown> }));
vi.mock('$app/state', () => ({ page: pageState }));

const BASE = 'http://shelfhold.test';
const server = setupServer();
const item = (id: string, state: string, rated = false) => ({ work_id: id, title: id, state, reason: 'x', rated, suggestions: [] });
const list = (items: unknown[]) =>
  server.use(http.get(`${BASE}/api/v1/to-rate`, () => HttpResponse.json({ age: null, items, token: null })));

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  pageState.data = { user: { name: 'Claire', role: 'admin' } };
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('UnratedNotice', () => {
  // req: EF-USR-015, EF-BIB-055
  it('tells the admin how many books are not rated, with the way to rate them in a batch', async () => {
    list([item('a', 'rating_pending'), item('b', 'follow_suspended'), item('c', 'rating_pending', true), item('d', 'suggestion_above', true)]);
    render(UnratedNotice);
    // only the Works nobody rated count: a rated one that waits for an Edition is not « non classé »
    expect(await screen.findByText('2 livres ne sont pas classés')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Classer ces 2 livres' })).toHaveAttribute('href', '/a-classer');
  });

  // req: EF-USR-015
  it('says nothing when everything is rated', async () => {
    list([]);
    render(UnratedNotice);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByRole('link')).toBeNull();
  });

  // req: EF-USR-015, ENF-SEC-010
  it('asks nothing and draws nothing for anyone but the admin', async () => {
    pageState.data = { user: { name: 'Antoine', role: 'member' } }; // an unhandled call would fail
    render(UnratedNotice);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByRole('link')).toBeNull();
  });
});
