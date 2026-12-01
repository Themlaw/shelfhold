import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
// no literal: gitleaks scans every commit
const VALUE = ['shk', 'synthetic', 'value', '0005'].join('_');
const key = (prefix: string, extra: Record<string, unknown> = {}) => ({
  prefix, name: `key ${prefix}`, scopes: ['read'], subject: null, created_at: '2026-11-01T10:00:00Z',
  expires_at: null, last_used_at: null, revoked_at: null, ...extra
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("Clés d'API", () => {
  // req: EF-USR-003
  it('says what an empty list means and shows a new key once, then forgets it', async () => {
    let items: unknown[] = [];
    let body: Record<string, unknown> = {};
    server.use(
      http.get(`${BASE}/api/v1/admin/keys`, () => HttpResponse.json({ items })),
      http.post(`${BASE}/api/v1/admin/keys`, async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        items = [key('ab12cd34', { name: 'Tableau' })];
        return HttpResponse.json(
          { prefix: 'ab12cd34', value: VALUE, expires_at: null },
          { status: 201 }
        );
      })
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByText('Aucune clé en service')).toBeTruthy();
    await user.type(screen.getByLabelText('Nom'), 'Tableau');
    await user.click(screen.getByRole('button', { name: 'Créer la clé' }));
    expect((await screen.findByTestId('key-value')).textContent).toBe(VALUE);
    // how a script uses it: the key in the Authorization header, with a command to copy
    expect(screen.getByTestId('key-example').textContent).toBe(
      `curl -H "Authorization: Bearer ${VALUE}" ${window.location.origin}/api/v1/works`
    );
    expect(screen.getByText(/dans l’en-tête « Authorization: Bearer »/)).toBeTruthy();
    expect(body).toEqual({ name: 'Tableau', scope: 'read', subject: null, expires_days: null });
    expect(await screen.findByText('Tableau')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: "C'est noté" }));
    await waitFor(() => expect(screen.queryByTestId('key-value')).toBeNull());
    expect(document.body.textContent).not.toContain(VALUE);
  });

  // req: EF-USR-024
  it('revokes a key only after the confirmation', async () => {
    let revoked = 0;
    server.use(
      http.get(`${BASE}/api/v1/admin/keys`, () =>
        HttpResponse.json({ items: revoked ? [] : [key('ab12cd34')] })
      ),
      http.delete(`${BASE}/api/v1/admin/keys/:prefix`, ({ params }) => {
        expect(params.prefix).toBe('ab12cd34');
        revoked += 1;
        return new HttpResponse(null, { status: 204 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Révoquer' }));
    expect(revoked).toBe(0);
    const buttons = await screen.findAllByRole('button', { name: 'Révoquer' });
    await user.click(buttons[buttons.length - 1] as HTMLElement);
    expect(await screen.findByText('La clé « key ab12cd34 » est révoquée.')).toBeTruthy();
    expect(revoked).toBe(1);
  });

  // req: EF-USR-003, ENF-SEC-010
  it('shows nothing of the keys to a member: the server refused the list', async () => {
    server.use(
      http.get(`${BASE}/api/v1/admin/keys`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/forbidden', title: 'x', status: 403, code: 'forbidden' },
          { status: 403 }
        )
      )
    );
    render(Page);
    expect(await screen.findByText("Réservé à l'administrateur")).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Créer la clé' })).toBeNull();
  });
});
