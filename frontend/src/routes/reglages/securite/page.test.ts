import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const PHRASE = ['synthetic', 'export', 'words', '0049'].join('-'); // no literal: gitleaks
const ARCHIVE = 'shelfhold-backup-20261108T014000Z.tar.age';

const stale = () =>
  HttpResponse.json(
    {
      type: '/api/v1/problems/reauth-required', title: 'x', status: 401, code: 'reauth_required',
      auth_age_s: 2000, max_age_s: 900, reauth_methods: ['password']
    },
    { status: 401 }
  );
const backup = (extra: Record<string, unknown> = {}) => ({
  dir_set: true, passphrase_set: true, passphrase_readable: true, folder: 'ok', retention: 7,
  stale_hours: 36, last_ok_at: '2026-11-08T01:41:00Z', next_due_at: '2026-11-09T01:40:00Z',
  running: false, colocated_accepted: false, warnings: [], last_verified: null,
  archives: [ARCHIVE], runs: [], ...extra
});
const config = (country = 'FR') => ({
  items: [{ key: 'instance.jurisdiction', value: country, source: 'default', default: 'FR', overridden_by: null,
            warning: null, level: 'essential', locked: false, secret: false }]
});

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
  as('admin');
});
afterEach(() => {
  server.resetHandlers();
  vi.useRealTimers();
});
afterAll(() => server.close());

function as(role: string, state: Record<string, unknown> = backup(), warnings: unknown[] = []): void {
  server.use(
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'u1', role, username: 'x', nav: [] })),
    http.get(`${BASE}/api/v1/backup`, () => HttpResponse.json(state)),
    http.get(`${BASE}/api/v1/secrets/status`, () => HttpResponse.json({ warnings })),
    http.get(`${BASE}/api/v1/config`, () => HttpResponse.json(config())),
    http.get(`${BASE}/api/v1/setup/steps`, () =>
      HttpResponse.json({ steps: [{ id: 'jurisdiction', state: 'todo' }], remaining: 1 })
    )
  );
}

describe('Sécurité', () => {
  // req: EF-INT-014, EF-INT-015
  it('tells a fresh instance how to set the backup, with the compose lines, and offers no button that would fail', async () => {
    as('admin', backup({
      dir_set: false, passphrase_set: false, passphrase_readable: false, folder: 'not_set',
      last_ok_at: null, next_due_at: null, archives: [], warnings: ['backup_not_configured']
    }));
    render(Page);
    expect(await screen.findByText("La sauvegarde n'est pas encore activée")).toBeTruthy();
    // one sentence says why the screen cannot do it, and what to do
    expect(screen.getByText(/que seul le fichier compose de votre serveur peut régler/)).toBeTruthy();
    const compose = screen.getByTestId('backup-compose').textContent ?? '';
    expect(compose).toMatch(/SHELFHOLD_BACKUP_DIR/);
    expect(compose).toMatch(/SHELFHOLD_BACKUP_PASSPHRASE_FILE/);
    expect(screen.queryByRole('button', { name: 'Sauvegarder maintenant' })).toBeNull();
    // the warning is not said twice: the explanation above already says it
    expect(screen.queryAllByText("Aucune sauvegarde n'est réglée")).toHaveLength(0);
    // restoring stays on the command line, and the page says why
    expect(screen.getByText(/machine où Shelfhold ne tourne pas/)).toBeTruthy();
  });

  // req: EF-INT-015
  it('shows the last good backup, the next one and the warnings as sentences with what to do', async () => {
    as('admin', backup({ warnings: ['backup_same_device'] }));
    render(Page);
    expect((await screen.findByTestId('backup-last-ok')).textContent).not.toMatch(/Aucune/);
    expect(screen.getByText('Les sauvegardes sont sur le même disque que vos données')).toBeTruthy();
    expect(screen.getByText(/Montez un autre disque/)).toBeTruthy();
    expect(screen.queryByText('backup_same_device')).toBeNull();
  });

  // req: EF-INT-015, EF-USR-022
  it('runs a backup now after the password is asked again, with the options the admin chose', async () => {
    let body: unknown = null;
    let calls = 0;
    server.use(
      http.post(`${BASE}/api/v1/backup/run`, async ({ request }) => {
        calls += 1;
        if (calls === 1) return stale();
        body = await request.json();
        return HttpResponse.json({ job_id: 'J1', status: 'queued' }, { status: 202 });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () => HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' }))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByText('Options de cette sauvegarde'));
    await user.click(screen.getByLabelText('Joindre la liste des fichiers'));
    await user.click(screen.getByRole('button', { name: 'Sauvegarder maintenant' }));
    await user.type(await screen.findByLabelText(/mot de passe/i), PHRASE);
    await user.click(screen.getByRole('button', { name: 'Confirmer' }));
    await vi.waitFor(() => expect(body).toEqual({ accept_colocated: false, with_manifests: true }));
    expect(calls).toBe(2);
  });

  // req: EF-INT-015
  it('shows, once the backup is over, the name of the archive, its size and its date', async () => {
    let done = false;
    server.use(
      http.get(`${BASE}/api/v1/backup`, () =>
        HttpResponse.json(backup(done
          ? { runs: [{ id: 'R1', state: 'ok', cause: null, file_name: ARCHIVE, size: 3145728,
                       started_at: '2026-11-08T01:40:00Z', finished_at: '2026-11-08T01:41:00Z' }] }
          : {}))
      ),
      http.post(`${BASE}/api/v1/backup/run`, () => {
        done = true;
        return HttpResponse.json({ job_id: 'J1', status: 'queued' }, { status: 202 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Sauvegarder maintenant' }));
    const result = await screen.findByTestId('backup-result', {}, { timeout: 5000 });
    expect(result.textContent).toContain(ARCHIVE);
    expect(result.textContent).toMatch(/3\s?Mo/);
    expect(result.textContent).toMatch(/2026/);
  });

  // req: EF-INT-015
  it('says which setting is missing when only the passphrase is', async () => {
    as('admin', backup({
      passphrase_set: false, passphrase_readable: false, warnings: ['backup_not_configured']
    }));
    render(Page);
    expect((await screen.findByTestId('backup-missing')).textContent).toMatch(/phrase de passe/);
    expect(screen.queryByRole('button', { name: 'Sauvegarder maintenant' })).toBeNull();
  });

  // req: EF-INT-015
  it('checks an archive of the folder by its name and says when the check failed, in words', async () => {
    let asked: unknown = null;
    let verified = false;
    server.use(
      http.get(`${BASE}/api/v1/backup`, () =>
        HttpResponse.json(backup(verified
          ? { last_verified: { ok: false, at: '2026-11-08T09:00:00Z', name: ARCHIVE, cause: 'passphrase_invalid' } }
          : {}))
      ),
      http.post(`${BASE}/api/v1/backup/verify`, async ({ request }) => {
        asked = await request.json();
        verified = true;
        return HttpResponse.json({ job_id: 'J2', status: 'queued' }, { status: 202 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Vérifier' }));
    expect(asked).toEqual({ name: ARCHIVE });
    expect(await screen.findByText(/Vérification échouée/, {}, { timeout: 4000 })).toBeTruthy();
    expect(screen.queryByText('passphrase_invalid')).toBeNull();
  });

  // req: ENF-SEC-005
  it('turns the keyring warnings into sentences, and exports the keyring once with a passphrase', async () => {
    as('admin', backup(), [{ code: 'key_in_data', detail: '' }, { code: 'never_exported', detail: '' }]);
    let posted: unknown = null;
    server.use(
      http.post(`${BASE}/api/v1/setup/keyring-export`, async ({ request }) => {
        posted = await request.json();
        return new HttpResponse('age-encrypted-file', { status: 200, headers: { 'Content-Type': 'text/plain' } });
      })
    );
    const created = vi.fn(() => 'blob:x');
    const revoked = vi.fn();
    Object.assign(URL, { createObjectURL: created, revokeObjectURL: revoked });
    render(Page);
    expect(await screen.findByText('La clé du trousseau est rangée dans le dossier de données')).toBeTruthy();
    expect(screen.getByText("Le trousseau n'a jamais été exporté")).toBeTruthy();
    const user = userEvent.setup();
    const button = screen.getByRole('button', { name: 'Télécharger la copie chiffrée' });
    expect(button.getAttribute('aria-disabled')).toBe('true'); // too short: nothing leaves
    const field = screen.getByLabelText(/Phrase de passe de la copie/) as HTMLInputElement;
    expect(field.type).toBe('password');
    await user.type(field, PHRASE);
    await user.click(button);
    expect(await screen.findByText('Copie du trousseau téléchargée')).toBeTruthy();
    expect(posted).toEqual({ passphrase: PHRASE });
    expect(field.value).toBe(''); // cleared at once, never shown again
    expect(created).toHaveBeenCalledOnce();
    expect(revoked).toHaveBeenCalledOnce();
  });

  // req: EF-SRC-024
  it('offers the jurisdiction as a list of countries by name, and saves the code', async () => {
    let body: unknown = null;
    server.use(
      http.patch(`${BASE}/api/v1/config`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(config('BE'));
      })
    );
    render(Page);
    const panel = await screen.findByTestId('jurisdiction-panel');
    expect(await within(panel).findByText('Pays à confirmer')).toBeTruthy();
    const select = within(panel).getByLabelText('Pays') as HTMLSelectElement;
    expect(select.tagName).toBe('SELECT');
    expect(select.value).toBe('FR');
    const user = userEvent.setup();
    await user.selectOptions(select, 'BE');
    await user.click(within(panel).getByRole('button', { name: 'Confirmer ce pays' }));
    expect(await within(panel).findByText('Pays enregistré.')).toBeTruthy();
    expect(body).toEqual({ values: { 'instance.jurisdiction': 'BE' } });
  });

  // req: ENF-SEC-010
  it('shows a member a refusal with the way back, and asks nothing of the backup', async () => {
    let asked = false;
    as('member');
    server.use(http.get(`${BASE}/api/v1/backup`, () => { asked = true; return HttpResponse.json(backup()); }));
    render(Page);
    expect(await screen.findByRole('heading', { name: "Réservé à l'administrateur" })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Revenir aux réglages' }).getAttribute('href')).toBe('/reglages');
    expect(screen.queryByTestId('backup-panel')).toBeNull();
    expect(asked).toBe(false);
  });

  // req: ENF-SEC-010
  it('tells a child to ask a parent, with no admin action', async () => {
    as('child');
    render(Page);
    expect(await screen.findByText(/demande à un parent/)).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
  });
});
