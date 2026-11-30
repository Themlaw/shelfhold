<script lang="ts">
  // Did the books arrive? Right after a reader is connected nothing says whether anything was sent
  // (« Fichiers envoyés : 0 », « Exports : nulle part »). This block says it in words, with the
  // next action: link a shelf when none is, or send now when books wait for the next pass.
  import { onMount } from 'svelte';
  import { healthPage, jobsRun } from '#lib/api/index.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { formatNumber } from '#lib/i18n/format.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let { shelves, readerName, shelfHref }: { shelves: readonly string[]; readerName: string; shelfHref: string } = $props();

  let sent = $state<number | null>(null);
  let waiting = $state(0);
  let busy = $state(false);
  let asked = $state(false);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);

  async function load(): Promise<void> {
    try {
      const { data, error } = await healthPage({ throwOnError: false });
      if (error !== undefined || data === undefined) return; // the block stays silent: nothing is claimed
      sent = Number(data.stats.units_exported) || 0;
      waiting = Number(data.stats.arrivals_pending) || 0;
    } catch {
      /* the same: the block stays silent */
    }
  }
  onMount(load);

  async function sendNow(): Promise<void> {
    busy = true;
    problem = null;
    try {
      await jobsRun({ headers: { 'X-CSRF-Token': csrfToken() }, body: { kind: 'export.run' }, throwOnError: true });
      asked = true;
    } catch (error) {
      if (needsReauth(error)) reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }

  async function afterReauth(): Promise<void> {
    reauthMethods = null;
    await sendNow();
  }

  const phase = $derived(shelves.length === 0 ? 'no_shelf' : (sent ?? 0) > 0 || waiting > 0 ? 'sent' : 'none_yet');
</script>

{#if sent !== null}
  <section aria-labelledby="delivery-h" data-testid="delivery">
    <h2 id="delivery-h">{t('readers.delivery.title')}</h2>
    {#if problem}<ProblemAlert {problem} />{/if}
    {#if phase === 'no_shelf'}
      <Alert tone="info" title={t('readers.delivery.no_shelf', { reader: readerName })}>
        <p>{t('readers.delivery.no_shelf_next')}</p>
        {#snippet actions()}<Button href={shelfHref} size="sm" icon="books">{t('readers.delivery.link_shelf')}</Button>{/snippet}
      </Alert>
    {:else if phase === 'sent'}
      <p role="status">{t('readers.delivery.sent', { sent: formatNumber(sent ?? 0), waiting: formatNumber(waiting) })}</p>
    {:else}
      <Alert tone="info" title={t('readers.delivery.none_yet')}>
        <p>{t('readers.delivery.none_yet_next', { reader: readerName })}</p>
      </Alert>
    {/if}
    {#if phase !== 'no_shelf'}
      <div class="btn-row">
        <Button icon="send" loading={busy} disabled={asked} onclick={sendNow}>{t('readers.delivery.send_now')}</Button>
      </div>
      {#if asked}<p class="hint" role="status">{t('readers.delivery.asked')}</p>{/if}
    {/if}
    {#if reauthMethods}
      <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => (reauthMethods = null)} />
    {/if}
  </section>
{/if}
