import { render, screen, within } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();

const action = (command: string, over: Record<string, unknown> = {}) => ({
  command,
  reserved: false,
  text: `Texte de ${command}`,
  ...over
});
const page = (over: Record<string, unknown> = {}) => ({
  generated_at: '2026-11-13T09:00:00Z',
  sources: [
    { plugin_id: 'good', state: 'ok', code: null, since: null, action: null },
    { plugin_id: 'down', state: 'degraded', code: 'source.broken', since: null, action: action('shelfhold source recheck') }
  ],
  irreplaceable: {
    count: 3,
    without_kept_copy: 1,
    single_copy: 1,
    store_backup: { declared: true, age_days: 4 }
  },
  lost_originals: [
    { code: 'content.original_lost', unit_id: 'U1', content_id: 'C1', action: action('shelfhold content reneutralize') }
  ],
  withdrawal_pending: { count: 2, action: action('shelfhold shelf withdraw', { reserved: true }) },
  kavita_audit: [{ code: 'child_exposure', subject: '01TG', action: action('shelfhold target recheck 01TG') }],
  write_access: [],
  destinations: [{ id: '01TG', kind: 'kavita', name: 'Kavita du salon' }],
  getting_started: { remaining: 0 },
  unreadable_webhooks: [],
  library_type_changes: [
    { code: 'library_type_changed', subject: '01TH', action: action('shelfhold target reconnect 01TH') }
  ],
  page_map_warnings: [{ code: 'relay.page_count_mismatch', subject: '01ED', chapters: 2 }],
  kosync_unknown: [{ code: 'kosync.unknown', token: 'tok-public', count: 3 }],
  jurisdiction: null,
  backup: {
    last_ok_at: '2026-11-12T01:00:00Z',
    age_hours: 32,
    warnings: [{ code: 'backup_stale', action: action('shelfhold backup run') }]
  },
  stats: { human_interventions: { a: 2, b: 1 }, units_exported: 12, arrivals_pending: 0 },
  caches: [
    { kind: 'thumbnails', entries: 12, used_bytes: 1000, quota_bytes: 2000, over: false },
    { kind: 'renditions', entries: 3, used_bytes: 5000, quota_bytes: 4000, over: true },
    { kind: 'web_responses', entries: 7, used_bytes: null, quota_bytes: 3000, over: false },
    { kind: 'metadata', entries: 100, used_bytes: 2000, quota_bytes: 268435456, quota_entries: 4096, over: false }
  ],
  ...over
});
const serve = (body: unknown) => http.get(`${BASE}/api/v1/health/page`, () => HttpResponse.json(body as never));

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('Health page', () => {
  // req: EF-SRC-014
  it('says "désactivée" for a source that is switched off and counts only the ones that are on', async () => {
    server.use(
      serve(
        page({
          sources: [
            { plugin_id: 'gutenberg', state: 'off', code: null, since: null, action: null },
            { plugin_id: 'wikisource', state: 'off', code: null, since: null, action: null }
          ]
        })
      )
    );
    render(Page);
    const sources = await screen.findByRole('region', { name: 'Sources' });
    expect(within(sources).getByText(/Gutenberg — désactivée/)).toBeInTheDocument();
    expect(within(sources).getByText(/Wikisource — désactivée/)).toBeInTheDocument();
    expect(screen.queryByText(/en bon état/)).not.toBeInTheDocument();
    expect(screen.queryByText('0 sur 0')).not.toBeInTheDocument();
    expect(screen.getByText('aucune n’est activée pour l’instant')).toBeInTheDocument();
  });

  // req: EF-BIB-031
  it('does not say there is nothing to save once books were imported', async () => {
    server.use(
      serve(
        page({
          irreplaceable: { count: 0, held_units: 17, without_kept_copy: 0, single_copy: 0, store_backup: { declared: false, age_days: null } },
          backup: { last_ok_at: null, age_hours: null, warnings: [] },
          lost_originals: [],
          caches: []
        })
      )
    );
    render(Page);
    expect(await screen.findByText(/votre bibliothèque n’est pas protégée/)).toBeInTheDocument();
    expect(screen.queryByText(/rien à protéger/)).not.toBeInTheDocument();
  });

  // req: ENF-OBS-005
  // req: EF-INT-025
  it('lists every entry with its code and the command that leaves it', async () => {
    server.use(serve(page()));
    render(Page);
    const sources = await screen.findByRole('region', { name: 'Sources' });
    expect(within(sources).getByText('source.broken')).toBeInTheDocument();
    expect(within(sources).getByText('shelfhold source recheck')).toBeInTheDocument();
    expect(screen.getAllByText('content.original_lost').length).toBeGreaterThan(0);
    expect(screen.getAllByText('shelfhold content reneutralize').length).toBeGreaterThan(0);
    expect(screen.getAllByText('backup_stale').length).toBeGreaterThan(0);
    expect(screen.getAllByText('shelfhold backup run').length).toBeGreaterThan(0);
    expect(screen.getAllByText('shelfhold target recheck 01TG').length).toBeGreaterThan(0);
    expect(screen.getAllByText('shelfhold target reconnect 01TH').length).toBeGreaterThan(0);
  });

  // req: ENF-OBS-005
  it('classifies the page in one sentence in the head: everything works, points to check, or urgent', async () => {
    server.use(
      serve(
        page({
          sources: [{ plugin_id: 'good', state: 'ok', code: null, since: null, action: null }],
          lost_originals: [],
          backup: { last_ok_at: '2026-11-12T01:00:00Z', age_hours: 1, warnings: [] },
          withdrawal_pending: { count: 0, action: null },
          kavita_audit: [],
          library_type_changes: [],
          unreadable_webhooks: [],
          caches: []
        })
      )
    );
    render(Page);
    expect(await screen.findByText('Tout fonctionne.')).toBeInTheDocument();
  });

  // req: ENF-OBS-005
  it('counts the points to check in the same sentence when some wait, and none is urgent', async () => {
    server.use(
      serve(
        page({
          lost_originals: [],
          sources: [
            { plugin_id: 'good', state: 'ok', code: null, since: null, action: null },
            { plugin_id: 'down', state: 'paused', code: 'source.broken', since: null, action: action('shelfhold source recheck') }
          ]
        })
      )
    );
    render(Page);
    expect(await screen.findByText(/Rien n’est cassé, 6 points à voir\./)).toBeInTheDocument();
  });

  // req: ENF-OBS-005
  it('says « Problème urgent » when an original is lost or a source is down', async () => {
    server.use(serve(page()));
    render(Page);
    expect(await screen.findByText(/Problème urgent : 7 points à traiter\./)).toBeInTheDocument();
  });

  // req: ENF-OBS-005
  it('says each warning in a human sentence first, and folds the code and the command under « Détails techniques »', async () => {
    server.use(serve(page()));
    render(Page);
    const region = await screen.findByRole('region', { name: 'À traiter' });
    expect(within(region).getByText(/La source « Down » est en panne/)).toBeInTheDocument();
    expect(within(region).getByText(/La dernière sauvegarde réussie est trop ancienne/)).toBeInTheDocument();
    const folded = within(region)
      .getAllByText('Détails techniques')
      .map((summary) => summary.closest('details') as HTMLElement);
    expect(folded.length).toBeGreaterThan(0);
    for (const details of folded) expect(details).not.toHaveAttribute('open');
    const withCode = folded.filter((details) => within(details).queryByText('source.broken'));
    expect(withCode).toHaveLength(1);
    expect(within(withCode[0]!).queryByText('shelfhold source recheck')).toBeInTheDocument();
  });

  // req: EF-BIB-031
  it('says how many chapters nothing can give back, without a copy elsewhere, and the age of the backup', async () => {
    server.use(serve(page()));
    render(Page);
    expect(await screen.findByText(/3 chapitres ou volumes sont dans ce cas.*1 sans aucune copie ailleurs, 1 avec une seule/)).toBeInTheDocument();
    expect(screen.getByText(/signalée à Shelfhold : il y a 4 jours/)).toBeInTheDocument();
  });

  // req: EF-BIB-031
  it('marks a reserved action as reserved and never offers a button to run anything', async () => {
    server.use(serve(page()));
    render(Page);
    expect((await screen.findAllByText('shelfhold shelf withdraw')).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Action réservée/).length).toBeGreaterThanOrEqual(1);
    // the only button-like elements of the page are the disclosure toggles of « Détails techniques »
    for (const button of screen.queryAllByRole('button')) {
      expect(button.tagName).toBe('SUMMARY');
    }
  });

  // req: EF-EXP-036
  it('shows the Kavita audit and the library type changes, or says there are none', async () => {
    server.use(serve(page({ kavita_audit: [], library_type_changes: [] })));
    render(Page);
    expect(await screen.findByText(/Aucun compte Kavita ne voit plus/)).toBeInTheDocument();
    expect(screen.getByText('Aucun type de bibliothèque n’a changé.')).toBeInTheDocument();
  });

  // req: EF-LEC-009
  // req: EF-EXP-026
  it('shows the chapters not relayed to Kavita and the positions an e-reader sent that were not taken', async () => {
    server.use(serve(page()));
    render(Page);
    const region = await screen.findByRole('region', { name: 'Liseuses et relais vers Kavita' });
    expect(within(region).getByText('relay.page_count_mismatch')).toBeInTheDocument();
    expect(within(region).getByText(/2 chapitres d'un bloc ne sont pas relayés vers Kavita/)).toBeInTheDocument();
    expect(within(region).getByText('kosync.unknown')).toBeInTheDocument();
    expect(within(region).getByText(/3 positions envoyées par la liseuse tok-public/)).toBeInTheDocument();
  });

  // req: EF-LEC-009
  it('shows no relay section when no e-reader or chapter has a warning', async () => {
    server.use(serve(page({ page_map_warnings: [], kosync_unknown: [] })));
    render(Page);
    await screen.findByRole('region', { name: 'Sources' });
    expect(screen.queryByRole('region', { name: 'Liseuses et relais vers Kavita' })).toBeNull();
  });

  // req: EF-BIB-018
  it('shows the use and the quota of each cache, and which one is over', async () => {
    server.use(serve(page()));
    render(Page);
    const region = await screen.findByRole('region', { name: 'Caches' });
    expect(within(region).getAllByRole('definition')).toHaveLength(4);
    expect(within(region).getByText(/12 entrées, 1.?000.?o sur un quota de 2.?ko/)).toBeInTheDocument();
    expect(within(region).getByText(/3 entrées, 4,9.?ko sur un quota de 3,9.?ko/)).toBeInTheDocument();
    expect(within(region).getByText(/7 entrées \(quota : 2,9.?ko\)/)).toBeInTheDocument();
    expect(within(region).getByText(/100 entrées, 2.?ko sur un quota de 256.?Mo/)).toBeInTheDocument();
    expect(within(region).getAllByText(/quota dépassé/)).toHaveLength(1);
  });

  // req: ENF-OBS-005
  it('offers the diagnostic bundle as a download of the server file', async () => {
    server.use(serve(page()));
    render(Page);
    const link = await screen.findByRole('link', { name: 'Télécharger le paquet de diagnostic' });
    expect(link).toHaveAttribute('href', '/api/v1/diagnostic/bundle');
    expect(link).toHaveAttribute('download');
  });

  // req: ENF-OBS-005
  it('shows the refusal and nothing of the page to a member or a child', async () => {
    server.use(
      http.get(`${BASE}/api/v1/health/page`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/forbidden', title: 'Accès refusé', status: 403, code: 'forbidden' },
          { status: 403 }
        )
      )
    );
    render(Page);
    expect(await screen.findByRole('heading', { level: 2, name: /hors de votre portée/ })).toBeInTheDocument();
    expect(screen.queryByText('forbidden')).toBeNull();
    expect(screen.queryByRole('link', { name: /diagnostic/ })).toBeNull();
    expect(screen.queryByText(/Sources|irremplaçable|Kavita/)).toBeNull();
  });

  // req: ENF-OBS-005
  it('drops an entry that has no stable code instead of showing it half-way', async () => {
    server.use(serve(page({ kavita_audit: [{ subject: '01TG' }, { code: 7 }] })));
    render(Page);
    expect(await screen.findByText(/Aucun compte Kavita ne voit plus/)).toBeInTheDocument();
    expect(screen.queryByText('01TG')).toBeNull();
  });

  // req: ENF-OBS-005, EF-UX-001
  it('gives each point what happens, why it matters and a button to the screen that settles it', async () => {
    server.use(serve(page()));
    render(Page);
    const region = await screen.findByRole('region', { name: 'À traiter' });
    expect(within(region).getByText(/Tant qu’elle ne répond pas/)).toBeInTheDocument();
    expect(within(region).getByRole('link', { name: 'Ouvrir cette source' })).toHaveAttribute('href', '/sources/down');
    expect(within(region).getAllByRole('link', { name: 'Voir comment activer la sauvegarde' })[0]).toHaveAttribute('href', '/reglages/securite');
    expect(within(region).getByRole('link', { name: 'Ouvrir les étagères' })).toHaveAttribute('href', '/reglages/etageres');
    // a command is never the main action: it stays folded in the technical details
    for (const command of within(region).getAllByText(/^shelfhold /)) {
      expect(command.closest('details')).not.toBeNull();
    }
    expect(screen.queryByText(/Demandez à la personne qui a installé/)).toBeNull();
  });

  // req: EF-EXP-036
  it('shows nothing that is specific to Kavita when no Kavita is connected', async () => {
    server.use(
      serve(
        page({
          destinations: [{ id: '01KO', kind: 'komga', name: 'Komga' }],
          kavita_audit: [{ code: 'child_exposure', subject: '01KO', action: action('shelfhold target recheck 01KO') }],
          library_type_changes: [],
          page_map_warnings: [{ code: 'relay.page_count_mismatch', subject: '01ED', chapters: 2 }]
        })
      )
    );
    render(Page);
    await screen.findByRole('region', { name: 'Sources' });
    expect(screen.queryByRole('region', { name: 'Comptes Kavita' })).toBeNull();
    expect(screen.queryByRole('region', { name: /Types de bibliothèque/ })).toBeNull();
    expect(screen.queryByText(/relais vers Kavita/)).toBeNull();
    expect(screen.queryByText(/relay\.page_count_mismatch/)).toBeNull();
    expect(screen.getByRole('region', { name: 'Liseuses' })).toBeInTheDocument(); // the e-readers' own warnings stay
    expect(screen.getByText('Arrivées en attente dans le lecteur')).toBeInTheDocument();
  });

  // req: EF-EXP-036
  it('keeps the write rights of a destination apart from the audit of the Kavita accounts', async () => {
    server.use(
      serve(
        page({
          kavita_audit: [],
          library_type_changes: [],
          write_access: [
            { code: 'permission_denied', subject: '01SE', destination_id: '01TG', action: action('shelfhold target recheck 01TG') }
          ]
        })
      )
    );
    render(Page);
    const readers = await screen.findByRole('region', { name: 'Lecteurs et dossiers' });
    expect(within(readers).getByText(/ne peut pas écrire dans le dossier de « Kavita du salon »/)).toBeInTheDocument();
    const audit = screen.getByRole('region', { name: 'Comptes Kavita' });
    expect(within(audit).queryByText('permission_denied')).toBeNull();
    expect(within(audit).getByText(/Aucun compte Kavita ne voit plus/)).toBeInTheDocument();
    const point = within(await screen.findByRole('region', { name: 'À traiter' })).getByRole('link', {
      name: 'Ouvrir cette destination'
    });
    expect(point).toHaveAttribute('href', '/reglages/destinations/01TG');
  });

  // req: EF-UX-001, ENF-OBS-005
  it('shows a new instance as calm: a line about the steps left, a way to add a source, no alarm', async () => {
    server.use(
      serve(
        page({
          sources: [],
          lost_originals: [],
          withdrawal_pending: { count: 0, action: null },
          kavita_audit: [],
          library_type_changes: [],
          page_map_warnings: [],
          kosync_unknown: [],
          destinations: [],
          caches: [],
          irreplaceable: { count: 0, without_kept_copy: 0, single_copy: 0, store_backup: { declared: false, age_days: null } },
          backup: { last_ok_at: null, age_hours: null, warnings: [{ code: 'backup_not_configured', action: action('shelfhold config set') }] },
          jurisdiction: { country: 'FR', confirmed: false, action: action('shelfhold config set instance.jurisdiction <country>') },
          stats: { human_interventions: {}, units_exported: 0, arrivals_pending: 0 },
          getting_started: { remaining: 7 }
        })
      )
    );
    render(Page);
    // never "everything works" while getting-started steps are missing
    expect(await screen.findByText('Rien n’est cassé, mais 7 choses restent à faire.')).toBeInTheDocument();
    expect(screen.queryByText('Tout fonctionne.')).toBeNull();
    expect(screen.getByText('Il reste 7 étapes de mise en route')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Reprendre la mise en route' })).toHaveAttribute('href', '/mise-en-route');
    expect(screen.queryByRole('region', { name: 'À traiter' })).toBeNull();
    expect(screen.getByRole('link', { name: 'Ajouter une source' })).toHaveAttribute('href', '/sources/ajouter');
    expect(screen.queryByRole('region', { name: 'Lecteurs et dossiers' })).toBeNull();
    expect(screen.queryByText('Arrivées en attente dans le lecteur')).toBeNull();
  });
});
