<script lang="ts">
  // "Is a newer version out?" (ENF-GOV-004): one request, only when the admin asks, to the address
  // the environment names. With no address the server makes no connection and the screen says so
  // and how to turn it on. Nothing is installed from here: updating is `docker compose pull`.
  import { updateCheck } from '#lib/api/index.ts';
  import type { UpdateCheckOut } from '#lib/api/types.gen.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let answer = $state<UpdateCheckOut | null>(null);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);

  async function check(): Promise<void> {
    busy = true;
    problem = null;
    const { data, error } = await updateCheck({ headers: { 'X-CSRF-Token': csrfToken() }, throwOnError: false });
    if (error || !data) problem = problemView(error);
    else answer = data;
    busy = false;
  }
</script>

<section class="panel" aria-labelledby="update-title" data-testid="update-panel">
  <h2 id="update-title">{t('update.title')}</h2>
  <p class="lede">{t('update.lede')}</p>
  {#if problem}<ProblemAlert {problem} />{/if}
  <div><Button icon="refresh" loading={busy} onclick={check}>{t('update.check')}</Button></div>

  {#if answer?.state === 'off'}
    <Alert tone="info" title={t('update.off')} live="polite">
      <p>{t('update.off_body')}</p>
    </Alert>
  {:else if answer?.state === 'ok' && answer.newer}
    <Alert tone="warning" title={t('update.newer', { latest: answer.latest ?? '', current: answer.current })} live="polite">
      <p>{t('update.newer_body')}</p>
    </Alert>
  {:else if answer?.state === 'ok'}
    <Alert tone="success" title={t('update.current', { current: answer.current })} live="polite" />
  {:else if answer?.state === 'failed'}
    <Alert tone="danger" title={t('update.failed')} live="assertive">
      <p>{t('update.failed_body')}</p>
    </Alert>
  {/if}
</section>

<style>
  .panel {
    display: grid;
    gap: var(--space-4);
    margin-bottom: var(--space-6);
  }
  .panel h2 {
    margin: 0;
  }
  .lede {
    color: var(--color-muted);
    margin: 0;
  }
</style>
