<script lang="ts">
  // « Récupérer l'historique » (EF-EXP-053): look at what the backfill would bring (volumes, size,
  // free space), then start it. Above 100 volumes or 5 Gio the figures seen are sent back, so that a
  // series that grew in between is not started blind.
  import { backfillEstimate, backfillStart } from '#lib/api/index.ts';
  import type { EstimateOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { formatBytes } from '#lib/bytes.ts';
  import { formatNumber } from '#lib/i18n/format.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  let { editionId }: { editionId: string } = $props();

  const action = new AdminAction();
  let estimate = $state<EstimateOut | null>(null);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function look(mode: 'gaps' | 'all'): Promise<void> {
    estimate = null;
    await action.act(async () => {
      const { data } = await backfillEstimate({ path: { edition_id: editionId }, query: { mode }, throwOnError: true });
      estimate = data;
    });
  }

  async function start(): Promise<void> {
    const seen = estimate;
    if (!seen) return;
    const ok = await action.act(async () => {
      await backfillStart({
        headers: headers(),
        path: { edition_id: editionId },
        body: { mode: seen.mode, confirm_units: seen.units, confirm_bytes: seen.size_bytes },
        throwOnError: true
      });
    }, t('admin.backfill.started'));
    if (ok) estimate = null;
  }
</script>

<section class="section" aria-labelledby="backfill-title">
  <div class="section-head"><h2 id="backfill-title">{t('admin.backfill.title')}</h2></div>
  <p class="hint">{t('admin.backfill.help')}</p>
  <div class="btn-row">
    <Button icon="search" onclick={() => look('gaps')}>{t('admin.backfill.gaps')}</Button>
    <Button icon="search" onclick={() => look('all')}>{t('admin.backfill.all')}</Button>
  </div>
  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}
  {#if estimate}
    <div class="estimate" data-testid="backfill-estimate">
      <p role="status">
        {t('admin.backfill.estimate', {
          units: formatNumber(estimate.units),
          size: formatBytes(estimate.size_bytes),
          free: formatBytes(estimate.free_bytes)
        })}
      </p>
      {#if estimate.units === 0}
        <p class="hint">{t('admin.backfill.nothing')}</p>
      {:else if estimate.size_bytes > estimate.free_bytes}
        <Alert tone="warning" title={t('admin.backfill.no_room')} />
      {:else}
        <Button variant="primary" icon="download" onclick={start} loading={action.busy}>{t('admin.backfill.start')}</Button>
      {/if}
    </div>
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}
