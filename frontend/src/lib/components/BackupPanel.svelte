<script lang="ts">
  // The backup of the instance (EF-INT-014, EF-INT-015): what is set, the last good one, the next
  // one, the warnings in sentences, "back up now" and "check this one". Running and checking are
  // reserved actions (a stale password is asked in place) and are jobs: the screen follows them
  // until they end. Restoring stays on the host's command line, and the screen says why.
  // The passphrase never passes through here: it is a file the environment names, read by the job.
  import { onDestroy, onMount } from 'svelte';
  import { backupRun, backupState, backupVerify } from '#lib/api/index.ts';
  import type { BackupOut } from '#lib/api/types.gen.ts';
  import { archiveDate, BACKUP_WARNINGS, causeText } from '#lib/adminAdvanced.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { formatBytes } from '#lib/bytes.ts';
  import { formatDateTime } from '#lib/i18n/format.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { notify } from '#lib/ui/toast.svelte.ts';
  import { needsReauth, problemOf } from '#lib/triage.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  const POLL_MS = 2000;
  const COMPOSE = [
    'services:',
    '  shelfhold:',
    '    environment:',
    '      SHELFHOLD_BACKUP_DIR: /backup',
    '      SHELFHOLD_BACKUP_PASSPHRASE_FILE: /run/secrets/backup_passphrase',
    '    volumes:',
    '      - /chemin/sur/votre/hote/sauvegardes:/backup',
    '    secrets:',
    '      - backup_passphrase',
    'secrets:',
    '  backup_passphrase:',
    '    file: ./backup_passphrase.txt'
  ].join('\n');

  let info = $state<BackupOut | null>(null);
  let loadFailed = $state(false);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;
  let busy = $state(false);
  let acceptColocated = $state(false);
  let withManifests = $state(false);
  // what was asked, so that its end can be told: the run or the check we are waiting for
  let waiting = $state<'run' | 'verify' | null>(null);
  let timer: ReturnType<typeof setTimeout> | null = null;

  async function copyCompose(): Promise<void> {
    try {
      await navigator.clipboard.writeText(COMPOSE);
      notify({ title: t('security.backup.copied') });
    } catch {
      notify({ title: t('ui.secret.copy_failed'), tone: 'warning' });
    }
  }

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function load(): Promise<void> {
    const { data, error } = await backupState({ throwOnError: false });
    if (error || !data) {
      loadFailed = true;
      problem = problemView(error);
      return;
    }
    loadFailed = false;
    info = data;
  }

  function stop(): void {
    if (timer) clearTimeout(timer);
    timer = null;
  }

  /** Ask again until the job that was queued is over: a run is over when no run is `running`, a
   * check when the server's last outcome is no longer the one seen before asking (both instants
   * are the server's: the browser's clock is never compared with them). */
  function follow(): void {
    stop();
    timer = setTimeout(async () => {
      await load();
      const over = waiting === 'run' ? !info?.running : (info?.last_verified?.at ?? '') !== since;
      if (waiting && !over) follow();
      else waiting = null;
    }, POLL_MS);
  }
  let since = ''; // the instant of the outcome shown when a check was asked

  onMount(load);
  onDestroy(stop);

  async function act(action: () => Promise<void>): Promise<void> {
    busy = true;
    problem = null;
    retry = () => act(action);
    try {
      await action();
    } catch (error) {
      if (needsReauth(error)) reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      else problem = problemView(error); // no session, or a refusal: the problem says which
    } finally {
      busy = false;
    }
  }

  const runNow = () =>
    act(async () => {
      await backupRun({
        headers: headers(),
        body: { accept_colocated: acceptColocated, with_manifests: withManifests },
        throwOnError: true
      });
      waiting = 'run';
      await load();
      follow();
    });

  const verify = (name: string) =>
    act(async () => {
      since = info?.last_verified?.at ?? '';
      await backupVerify({ headers: headers(), body: { name }, throwOnError: true });
      waiting = 'verify';
      follow();
    });

  async function afterReauth(): Promise<void> {
    const again = retry;
    retry = null;
    reauthMethods = null;
    if (again) await again();
  }

  const configured = $derived(Boolean(info?.dir_set && info?.passphrase_set));
  const newest = $derived(info?.runs[0] ?? null);
  const stamp = (value: string | null | undefined): string => (value ? formatDateTime(value) : '');
  const when = (name: string): string => {
    const date = archiveDate(name);
    return date ? formatDateTime(date.toISOString()) : name;
  };
</script>

<section class="panel" aria-labelledby="backup-title" data-testid="backup-panel">
  <h2 id="backup-title">{t('security.backup.title')}</h2>
  <p class="lede">{t('security.backup.lede')}</p>

  {#if problem}<ProblemAlert {problem} />{/if}

  {#if !info && !loadFailed}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('security.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else if loadFailed || !info}
    <Alert tone="danger" title={t('security.backup.load_failed')}>
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('security.retry')}</Button>{/snippet}
    </Alert>
  {:else}
    <!-- what is set: the two lines of the compose file, and whether the server sees them -->
    <ul class="checks" aria-label={t('security.backup.setup')}>
      <li>
        <Badge tone={info.dir_set ? 'success' : 'warning'}>
          {info.dir_set ? t('security.backup.dir_set') : t('security.backup.dir_missing')}
        </Badge>
        {#if info.dir_set && info.folder !== 'ok'}
          <span class="muted">{t(`security.backup.folder.${info.folder}` as 'security.backup.folder.unavailable')}</span>
        {/if}
      </li>
      <li>
        <Badge tone={info.passphrase_set && info.passphrase_readable ? 'success' : 'warning'}>
          {#if !info.passphrase_set}{t('security.backup.phrase_missing')}
          {:else if !info.passphrase_readable}{t('security.backup.phrase_unreadable')}
          {:else}{t('security.backup.phrase_set')}{/if}
        </Badge>
      </li>
    </ul>

    {#if !configured}
      <Alert tone="info" title={t('security.backup.none_title')}>
        <p data-testid="backup-missing">
          {#if !info.dir_set && !info.passphrase_set}{t('security.backup.missing_both')}
          {:else if !info.dir_set}{t('security.backup.missing_dir')}
          {:else}{t('security.backup.missing_phrase')}{/if}
        </p>
        <p>{t('security.backup.none_body')}</p>
        <p>{t('security.backup.compose_intro')}</p>
        <pre class="compose" data-testid="backup-compose"><code>{COMPOSE}</code></pre>
        <p><Button size="sm" icon="copy" onclick={copyCompose}>{t('security.backup.copy')}</Button></p>
        <p class="muted">{t('security.backup.compose_why')}</p>
      </Alert>
    {:else}
      <dl class="facts">
        <dt>{t('security.backup.last_ok')}</dt>
        <dd data-testid="backup-last-ok">
          {info.last_ok_at ? stamp(info.last_ok_at) : t('security.backup.never')}
        </dd>
        <dt>{t('security.backup.next')}</dt>
        <dd>{info.next_due_at ? stamp(info.next_due_at) : t('security.backup.next_unknown')}</dd>
        <dt>{t('security.backup.kept')}</dt>
        <dd>{t('security.backup.kept_value', { count: info.retention })}</dd>
      </dl>
    {/if}

    {#each info.warnings as code (code)}
      {@const say = BACKUP_WARNINGS[code]}
      {#if say && !(code === 'backup_not_configured' && !configured)}
        <Alert tone="warning" title={t(say.say)}>
          <p>{t(say.todo)}</p>
        </Alert>
      {/if}
    {/each}

    {#if configured}
      <div class="actions">
        <Button variant="primary" icon="archive" loading={busy || waiting === 'run' || info.running} onclick={runNow}>
          {waiting === 'run' || info.running ? t('security.backup.running') : t('security.backup.run')}
        </Button>
      </div>
      <details class="options">
        <summary>{t('security.backup.options')}</summary>
        <Checkbox
          bind:checked={acceptColocated}
          label={t('security.backup.colocated')}
          hint={t('security.backup.colocated_help')}
        />
        <Checkbox
          bind:checked={withManifests}
          label={t('security.backup.manifests')}
          hint={t('security.backup.manifests_help')}
        />
      </details>

      {#if newest && newest.state === 'failed' && !waiting}
        <Alert tone="danger" title={t('security.backup.failed')} live="polite">
          <p>{t(causeText(newest.cause))}</p>
        </Alert>
      {:else if newest && newest.state === 'ok' && !waiting}
        <p class="muted" role="status" data-testid="backup-result">
          {#if newest.file_name && newest.size != null}
            {t('security.backup.done_with', {
              when: stamp(newest.finished_at),
              name: newest.file_name,
              size: formatBytes(newest.size)
            })}
          {:else}
            {t('security.backup.done', { when: stamp(newest.finished_at) })}
          {/if}
        </p>
      {/if}

      <h3>{t('security.backup.archives')}</h3>
      {#if info.archives.length === 0}
        <p class="muted" data-testid="backup-no-archive">{t('security.backup.no_archive')}</p>
      {:else}
        <ul class="archives">
          {#each [...info.archives].reverse() as name (name)}
            <li>
              <span>{when(name)}</span>
              <Button size="sm" variant="ghost" icon="shield" disabled={busy || waiting === 'verify'} onclick={() => verify(name)}>
                {t('security.backup.verify')}
              </Button>
            </li>
          {/each}
        </ul>
      {/if}
      {#if waiting === 'verify'}
        <p class="muted" role="status">{t('security.backup.verifying')}</p>
      {:else if info.last_verified}
        {#if info.last_verified.ok}
          <Alert tone="success" title={t('security.backup.verified', { when: stamp(info.last_verified.at) })}>
            <p>{t('security.backup.verified_body', { count: info.last_verified.members ?? 0 })}</p>
          </Alert>
        {:else}
          <Alert tone="danger" title={t('security.backup.verify_failed', { when: stamp(info.last_verified.at) })}>
            <p>{t(causeText(info.last_verified.cause))}</p>
          </Alert>
        {/if}
      {/if}
    {/if}

    <div class="restore">
      <h3>{t('security.restore.title')}</h3>
      <p>{t('security.restore.why')}</p>
      <p>{t('security.restore.how')}</p>
      <pre class="compose"><code>shelfhold backup restore --from &lt;archive&gt; --to &lt;{t('security.restore.new_folder')}&gt;</code></pre>
    </div>
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => (reauthMethods = null)} />
  {/if}
</section>

<style>
  .panel {
    display: grid;
    gap: var(--space-4);
    margin-bottom: var(--space-6);
  }
  .panel h2,
  .panel h3 {
    margin: 0;
  }
  .lede,
  .muted {
    color: var(--color-muted);
    margin: 0;
  }
  .checks {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-4);
  }
  .facts {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: var(--space-1) var(--space-4);
    margin: 0;
  }
  .facts dt {
    color: var(--color-muted);
  }
  .facts dd {
    margin: 0;
  }
  .compose {
    margin: var(--space-2) 0;
    padding: var(--space-3);
    overflow-x: auto;
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-md);
    background: var(--color-surface);
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
  }
  .options {
    display: grid;
    gap: var(--space-2);
  }
  .options summary {
    cursor: pointer;
    min-height: 2.75rem;
    display: flex;
    align-items: center;
  }
  .archives {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .archives li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2);
    padding: var(--space-1) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .restore {
    display: grid;
    gap: var(--space-2);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
</style>
