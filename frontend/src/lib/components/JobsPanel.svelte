<script lang="ts">
  // The queue seen from the advanced settings (EF-INT-017, EF-INT-023): the jobs that gave up, to
  // bring back (`jobs retry`), and the periodic jobs, each of which can be started now (`jobs run`:
  // the next tick of the server starts it, within the minute). Bringing a job back may ask for a
  // fresh password when the job applies something reserved; the server says which.
  import { onMount } from 'svelte';
  import { jobsList, jobsRetry, jobsRun, schedule } from '#lib/api/index.ts';
  import type { JobOut, ScheduledJobOut } from '#lib/api/types.gen.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { formatDateTime } from '#lib/i18n/format.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { jobKindHelp, jobKindLabel } from '#lib/jobKinds.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let dead = $state<JobOut[]>([]);
  let periodic = $state<ScheduledJobOut[]>([]);
  let loaded = $state(false);
  let busy = $state(false);
  let notice = $state<MessageKey | null>(null);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const kindLabel = jobKindLabel;
  const stamp = (value: string | null): string => (value ? formatDateTime(value) : t('jobs.never'));

  async function load(): Promise<void> {
    const failed = await jobsList({ query: { status: 'dead_letter' }, throwOnError: false });
    const planned = await schedule({ throwOnError: false });
    if (failed.error || planned.error) problem = problemView(failed.error ?? planned.error);
    dead = failed.data?.items ?? [];
    periodic = planned.data?.items ?? [];
    loaded = true;
  }
  onMount(load);

  async function act(action: () => Promise<void>, done: MessageKey): Promise<void> {
    busy = true;
    problem = null;
    notice = null;
    retry = () => act(action, done);
    try {
      await action();
      notice = done;
      await load();
    } catch (error) {
      if (needsReauth(error)) reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }

  const bringBack = (job: JobOut) =>
    act(async () => {
      await jobsRetry({ path: { job_id: job.id }, headers: headers(), throwOnError: true });
    }, 'jobs.retried');
  const runNow = (kind: string) =>
    act(async () => {
      await jobsRun({ headers: headers(), body: { kind }, throwOnError: true });
    }, 'jobs.started');

  async function afterReauth(): Promise<void> {
    const again = retry;
    retry = null;
    reauthMethods = null;
    if (again) await again();
  }
</script>

<section class="panel" aria-labelledby="jobs-title" data-testid="jobs-panel">
  <h2 id="jobs-title">{t('jobs.title')}</h2>
  <p class="lede">{t('jobs.lede')}</p>

  {#if problem}<ProblemAlert {problem} />{/if}
  {#if notice}<Alert tone="success" title={t(notice)} live="polite" />{/if}

  {#if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('jobs.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else}
    <h3>{t('jobs.dead.title')}</h3>
    {#if dead.length === 0}
      <EmptyState title={t('jobs.dead.none')} headingLevel={3} art={false}>
        <p>{t('jobs.dead.none_body')}</p>
        {#snippet actions()}<Button href="/activite/file" icon="tasks">{t('jobs.see_queue')}</Button>{/snippet}
      </EmptyState>
    {:else}
      <ul class="rows" data-testid="jobs-dead">
        {#each dead as job (job.id)}
          <li>
            <span>
              <strong>{kindLabel(job.kind)}</strong>
              <span class="muted">{t('jobs.dead.attempts', { count: job.attempts })}</span>
            </span>
            <Button size="sm" icon="refresh" disabled={busy} onclick={() => bringBack(job)}>{t('jobs.retry')}</Button>
          </li>
        {/each}
      </ul>
    {/if}

    <h3>{t('jobs.periodic.title')}</h3>
    {#if periodic.length === 0}
      <p class="muted">{t('jobs.periodic.none')}</p>
    {:else}
      <ul class="rows" data-testid="jobs-periodic">
        {#each periodic as job (job.kind)}
          <li>
            <span>
              <strong>{kindLabel(job.kind)}</strong>
              {#if jobKindHelp(job.kind)}<span class="muted">{jobKindHelp(job.kind)}</span>{/if}
              <span class="muted">{t('jobs.periodic.when', { last: stamp(job.last_run_at), next: stamp(job.next_due_at) })}</span>
            </span>
            <Button size="sm" icon="play" disabled={busy || !job.enabled} aria-label={`${t('jobs.run')} : ${kindLabel(job.kind)}`} onclick={() => runNow(job.kind)}>
              {t('jobs.run')}
            </Button>
          </li>
        {/each}
      </ul>
    {/if}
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
  .rows {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .rows li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding: var(--space-2) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .rows li > span {
    display: grid;
    min-width: 0;
    overflow-wrap: anywhere;
  }
</style>
