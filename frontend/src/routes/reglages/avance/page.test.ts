import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

const job = (extra: Record<string, unknown> = {}) => ({
  id: 'J1', kind: 'export.run', status: 'dead_letter', attempts: 3, ...extra
});
const periodic = (kind: string, extra: Record<string, unknown> = {}) => ({
  kind, cron: '0 3 * * *', enabled: true, last_run_at: null, next_due_at: '2026-11-09T03:00:00Z', ...extra
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  as('admin');
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function as(role: string, dead: unknown[] = [], planned: unknown[] = [periodic('integrity_rolling')]): void {
  server.use(
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'u1', role, username: 'x', nav: [] })),
    http.get(`${BASE}/api/v1/jobs`, () => HttpResponse.json({ items: dead })),
    http.get(`${BASE}/api/v1/schedule`, () => HttpResponse.json({ items: planned })),
    http.get(`${BASE}/api/v1/config`, () => HttpResponse.json({ items: [] }))
  );
}

describe('Avancé', () => {
  // req: EF-UX-009
  it('links the other advanced screens, each with a sentence of what it is for', async () => {
    render(Page);
    const nav = await screen.findByRole('navigation', { name: 'Autres écrans avancés' });
    const hrefs = within(nav).getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(['/reglages/modules', '/reglages/webhooks', '/reglages/avance/cles-api', '/sante#h-diagnostic', '/sources']);
    expect(within(nav).getByText(/demande d'aide/)).toBeTruthy();
  });

  // req: EF-INT-017
  it('says there is nothing to bring back when no job gave up, and where to look instead', async () => {
    render(Page);
    expect(await screen.findByText('Aucune tâche abandonnée')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Voir la file' }).getAttribute('href')).toBe('/activite/file');
  });

  // req: EF-INT-017, EF-INT-023
  it('brings back a job that gave up, and starts a periodic job now', async () => {
    const asked: string[] = [];
    as('admin', [job()], [periodic('integrity_rolling')]);
    server.use(
      http.post(`${BASE}/api/v1/jobs/J1/retry`, () => {
        asked.push('retry');
        return HttpResponse.json({ ok: true });
      }),
      http.post(`${BASE}/api/v1/jobs/run`, async ({ request }) => {
        asked.push(`run:${((await request.json()) as { kind: string }).kind}`);
        return HttpResponse.json({ ok: true });
      })
    );
    render(Page);
    const user = userEvent.setup();
    const dead = await screen.findByTestId('jobs-dead');
    expect(within(dead).getByText('3 essais')).toBeTruthy();
    await user.click(within(dead).getByRole('button', { name: 'Relancer' }));
    expect(await screen.findByText('Tâche relancée.')).toBeTruthy();
    await user.click(within(screen.getByTestId('jobs-periodic')).getByRole('button', { name: /^Lancer maintenant/ }));
    expect(await screen.findByText(/commence dans la minute/)).toBeTruthy();
    expect(asked).toEqual(['retry', 'run:integrity_rolling']);
  });

  // req: ENF-GOV-004
  it('asks for an update only when told, and says how to turn it on when it is off', async () => {
    let asked = 0;
    server.use(
      http.post(`${BASE}/api/v1/update/check`, () => {
        asked += 1;
        return HttpResponse.json({ state: 'off', current: '1.4.0', latest: null, newer: false });
      })
    );
    render(Page);
    await screen.findByTestId('update-panel');
    expect(asked).toBe(0); // no request leaves the house on its own
    await userEvent.click(screen.getByRole('button', { name: 'Chercher une mise à jour' }));
    expect(await screen.findByText(/n'est pas activée/)).toBeTruthy();
    expect(screen.getByText(/Aucune connexion n'a été faite/)).toBeTruthy();
    expect(asked).toBe(1);
  });

  // req: ENF-GOV-004
  it('names the newer version and how to take it', async () => {
    server.use(
      http.post(`${BASE}/api/v1/update/check`, () =>
        HttpResponse.json({ state: 'ok', current: '1.4.0', latest: '1.5.0', newer: true })
      )
    );
    render(Page);
    await userEvent.click(await screen.findByRole('button', { name: 'Chercher une mise à jour' }));
    expect(await screen.findByText(/La version 1\.5\.0 est disponible/)).toBeTruthy();
    expect(screen.getByText(/docker compose pull/)).toBeTruthy();
  });

  // req: ENF-SEC-010
  it('shows a member a refusal and nothing of the queue or the settings', async () => {
    as('member');
    render(Page);
    expect(await screen.findByRole('heading', { name: "Réservé à l'administrateur" })).toBeTruthy();
    expect(screen.queryByTestId('jobs-panel')).toBeNull();
    expect(screen.queryByTestId('raw-settings')).toBeNull();
  });
});
