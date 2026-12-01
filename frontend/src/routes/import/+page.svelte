<script lang="ts">
  // « Import »: what the import folder received, what waits and what was refused (with the
  // reason in words), a button to look at the folder now, the import of a Suwayomi tree and of a
  // Mihon backup. Administrator only: the server refuses the rest, and the screen says so.
  import { onDestroy, onMount } from 'svelte';
  import { importFolderState, importScanNow } from '#lib/api/index.ts';
  import type { ImportEntryOut, ImportFolderOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ImportBackup from '#lib/components/ImportBackup.svelte';
  import ImportRegroup from '#lib/components/ImportRegroup.svelte';
  import ImportTree from '#lib/components/ImportTree.svelte';
  import UnratedNotice from '#lib/components/UnratedNotice.svelte';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { formatBytes } from '#lib/bytes.ts';
  import { reloadOnStream } from '#lib/live.ts';
  import { formatDateTime, formatNumber } from '#lib/i18n/format.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import DataTable from '#lib/ui/organisms/DataTable.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const guard = new Guard();
  const scan = new AdminAction();
  let folder = $state<ImportFolderOut | null>(null);
  const STATES = ['refused', 'seen', 'stored', 'removed'] as const;
  const COLUMNS = [
    { key: 'path', label: t('admin.import.col_file') },
    { key: 'state', label: t('admin.import.col_state') },
    { key: 'reason', label: t('admin.import.col_reason') },
    { key: 'size', label: t('admin.import.col_size'), num: true },
    { key: 'when', label: t('admin.import.col_when') }
  ];
  const TONES = { refused: 'danger', seen: 'warning', stored: 'success', removed: 'neutral' } as const;
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function load(): Promise<void> {
    await guard.run(async () => {
      const { data } = await importFolderState({ throwOnError: true });
      folder = data;
    });
  }

  // After "Scan now" the list follows the import by itself: the job starts on the server's next
  // tick (within a minute), so the page asks again every few seconds until the folder stops
  // changing, or the time is up. Nobody has to reload by hand.
  const FOLLOW_MS = 3000;
  const FOLLOW_TICKS = 50; // 2 minutes and a half
  let following = $state(false);
  let timer: ReturnType<typeof setTimeout> | null = null;
  const signature = (f: ImportFolderOut | null): string =>
    f ? STATES.map((s) => f.counts[s] ?? 0).join('/') : '';

  function stopFollowing(): void {
    if (timer) clearTimeout(timer);
    timer = null;
    following = false;
  }

  function follow(): void {
    stopFollowing();
    following = true;
    let ticks = 0;
    let moved = false;
    let calm = 0;
    let before = signature(folder);
    const tick = async (): Promise<void> => {
      await load();
      ticks += 1;
      const now = signature(folder);
      if (now !== before) {
        moved = true;
        calm = 0;
        before = now;
      } else if (moved) {
        calm += 1;
      }
      // done: something came in and nothing waits any more, or the time is up
      const settled = moved && calm >= 2 && (folder?.counts.seen ?? 0) === 0;
      if (settled || ticks >= FOLLOW_TICKS) stopFollowing();
      else timer = setTimeout(() => void tick(), FOLLOW_MS);
    };
    timer = setTimeout(() => void tick(), FOLLOW_MS);
  }
  onDestroy(stopFollowing);

  async function scanNow(): Promise<void> {
    const ok = await scan.act(async () => {
      await importScanNow({ headers: headers(), throwOnError: true });
    }, t('admin.import.scan_started'));
    if (ok) follow();
  }

  const reasonOf = (entry: ImportEntryOut): string =>
    entry.state === 'refused' ? (entry.message ?? entry.reason ?? t('admin.import.reason_unknown')) : '';
  const total = $derived(folder ? STATES.reduce((n, s) => n + (folder?.counts[s] ?? 0), 0) : 0);

  onMount(() => {
    void load();
    // a book stored anywhere refreshes the list at once, without waiting for the next look
    return reloadOnStream(load);
  });
</script>

<svelte:head><title>{t('admin.import.title')}</title></svelte:head>

<main class="page">
  <PageHead
    title={t('admin.import.title')}
    lede={t('admin.import.lede')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('admin.import.title') }]}
  />

  <UnratedNotice />

  {#if guard.state === 'forbidden'}
    <ErrorState kind="forbidden" title={t('admin.import.forbidden_title')} headingLevel={2}>{t('admin.import.forbidden')}</ErrorState>
  {:else if guard.state === 'signed_out'}
    <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>{t('admin.signed_out')}</ErrorState>
  {:else if guard.state === 'failed'}
    <ErrorState kind="server" title={t('admin.import.failed_title')} headingLevel={2}>
      {t('admin.import.failed')}
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else if !folder}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('admin.import.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else}
    <section class="section" aria-labelledby="import-folder">
      <div class="section-head">
        <h2 id="import-folder">{t('admin.import.folder_title')}</h2>
        {#if folder.configured}
          <div class="btn-row">
            <Button variant="secondary" icon="refresh" onclick={load}>{t('admin.import.refresh')}</Button>
            <Button icon="refresh" onclick={scanNow} loading={scan.busy}>{t('admin.import.scan')}</Button>
          </div>
        {/if}
      </div>
      {#if folder.folder}
        <p class="hint" data-testid="import-folder-path">{t('admin.import.folder_is')} <code class="path">{folder.folder}</code></p>
      {/if}
      {#if scan.notice}<Alert tone="success" title={scan.notice} live="polite" />{/if}
      {#if following}
        <p class="hint" role="status" data-testid="import-following">{t('admin.import.following')}</p>
      {/if}
      {#if scan.problem}<ProblemAlert problem={scan.problem} kind={refusalOf(scan.problem)} level={3} />{/if}

      {#if !folder.configured}
        <EmptyState title={t('admin.import.not_configured')} headingLevel={3} art={false}>
          {t('admin.import.not_configured_next')}
        </EmptyState>
      {:else if total === 0 && following}
        <p class="hint" data-testid="import-waiting">{t('admin.import.waiting')}</p>
      {:else if total === 0}
        <EmptyState title={t('admin.import.empty')} headingLevel={3} art={false}>
          {t('admin.import.empty_next')}
          {#snippet actions()}<Button variant="primary" icon="refresh" onclick={scanNow}>{t('admin.import.scan')}</Button>{/snippet}
        </EmptyState>
      {:else}
        <ul class="counts" role="list">
          {#each STATES as state (state)}
            <li><strong>{formatNumber(folder.counts[state] ?? 0)}</strong> {t(`admin.import.state.${state}` as MessageKey)}</li>
          {/each}
        </ul>
        <DataTable
          caption={t('admin.import.folder_title')}
          captionHidden
          columns={COLUMNS}
          rows={folder.entries.map((e) => ({ ...e }))}
          key={(row) => String(row.path)}
          tone={(row) => (row.state === 'refused' ? 'danger' : undefined)}
        >
          {#snippet cell(column, row)}
            {@const entry = row as unknown as ImportEntryOut}
            {#if column.key === 'path'}
              <code class="path">{entry.path}</code>
            {:else if column.key === 'state'}
              <Badge tone={TONES[entry.state]}>{t(`admin.import.badge.${entry.state}` as MessageKey)}</Badge>
            {:else if column.key === 'reason'}
              {reasonOf(entry)}
            {:else if column.key === 'size'}
              {formatBytes(entry.size)}
            {:else}
              {formatDateTime(entry.decided_at ?? entry.first_seen_at)}
            {/if}
          {/snippet}
        </DataTable>
        {#if folder.truncated}<p class="hint">{t('admin.import.truncated')}</p>{/if}
      {/if}
    </section>

    <ImportRegroup ondone={load} />

    <ImportTree onimported={load} />
    <ImportBackup />
  {/if}

  {#if guard.reauthMethods}
    <ReauthPrompt methods={guard.reauthMethods} ondone={() => guard.afterReauth()} oncancel={() => guard.cancelReauth()} />
  {/if}
  {#if scan.reauthMethods}
    <ReauthPrompt methods={scan.reauthMethods} ondone={() => scan.afterReauth()} oncancel={() => scan.cancelReauth()} />
  {/if}
</main>

<style>
  .counts {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-5);
    margin: 0 0 var(--space-4);
    padding: 0;
    list-style: none;
  }
  .path {
    overflow-wrap: anywhere;
  }
</style>
