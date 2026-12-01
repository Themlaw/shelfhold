<script lang="ts">
  // Did the books arrive? Right after a reader is connected nothing says whether anything was sent
  // (« Fichiers envoyés : 0 », « Exports : nulle part »). This block says it in words, with the
  // next action: link a shelf when none is, or send now when books wait for the next pass.
  import { onDestroy, onMount } from 'svelte';
  import { healthPage, jobsRun } from '#lib/api/index.ts';
  import { deliveryResult, FOLLOW_EVERY_MS, FOLLOW_TIMES, isStuck, type DeliveryFacts, type DeliveryResult } from '#lib/admin/delivery.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { formatNumber } from '#lib/i18n/format.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let {
    shelves,
    readerName,
    shelfHref,
    shelfBooks = {},
    unshelved = 0,
    roots = []
  }: {
    shelves: readonly string[];
    readerName: string;
    shelfHref: string;
    /** how many books each linked shelf holds (by name) */
    shelfBooks?: Record<string, number>;
    /** books on no shelf: they leave for no reader until they are shelved */
    unshelved?: number;
    /** the folders: `local` is where Shelfhold writes, `remote` where the reader looks for them */
    roots?: readonly { local: string; remote?: string | null }[];
  } = $props();

  let sent = $state<number | null>(null);
  let waiting = $state(0);
  let waited = $state<number | null>(null);
  let busy = $state(false);
  let asked = $state(false);
  let held = $state(0);
  let result = $state<DeliveryResult | null>(null);
  let timer: ReturnType<typeof setTimeout> | null = null;
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);

  async function load(): Promise<void> {
    try {
      const { data, error } = await healthPage({ throwOnError: false });
      if (error !== undefined || data === undefined) return; // the block stays silent: nothing is claimed
      sent = Number(data.stats.units_exported) || 0;
      waiting = Number(data.stats.arrivals_pending) || 0;
      const oldest = Number(data.stats.oldest_arrival_wait_s);
      waited = Number.isFinite(oldest) ? oldest : null;
      held = Number(data.irreplaceable?.held_units) || 0;
    } catch {
      /* the same: the block stays silent */
    }
  }
  onMount(load);
  onDestroy(() => {
    if (timer) clearTimeout(timer);
  });

  const facts = (): DeliveryFacts => ({ sent: sent ?? 0, waiting, held });

  /** After the click: look at the counts again for a bounded time and say what came of it. */
  function follow(before: DeliveryFacts): void {
    let times = 0;
    let previous: number | null = null;
    const tick = async (): Promise<void> => {
      await load();
      times += 1;
      const over = times >= FOLLOW_TIMES;
      result = deliveryResult(before, facts(), over, previous);
      previous = sent ?? 0;
      if (result === null) timer = setTimeout(() => void tick(), FOLLOW_EVERY_MS);
    };
    timer = setTimeout(() => void tick(), FOLLOW_EVERY_MS);
  }

  async function sendNow(): Promise<void> {
    busy = true;
    problem = null;
    result = null;
    try {
      const before = facts();
      await jobsRun({ headers: { 'X-CSRF-Token': csrfToken() }, body: { kind: 'export.run' }, throwOnError: true });
      asked = true;
      follow(before);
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

  // the linked shelves hold nothing: that, not a fault of the reader, is why nothing leaves
  const emptyShelves = $derived(shelves.filter((name) => shelfBooks[name] === 0));
  const allEmpty = $derived(shelves.length > 0 && emptyShelves.length === shelves.length);

  // files written long ago that the reader never saw: it does not look where they are put
  const stuck = $derived(isStuck(waiting, waited));
  const pair = $derived(roots.find((root) => root.remote && root.remote !== root.local) ?? roots[0]);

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
    {:else if allEmpty && phase !== 'sent'}
      <Alert tone="warning" title={t('readers.delivery.shelf_empty', { count: emptyShelves.length, names: emptyShelves.join(', ') })}>
        <p>{unshelved > 0 ? t('readers.delivery.shelf_empty_unshelved', { count: unshelved }) : t('readers.delivery.shelf_empty_import')}</p>
        {#snippet actions()}
          {#if unshelved > 0}
            <Button href="/a-ranger" size="sm" variant="primary" icon="books">{t('readers.delivery.go_shelve')}</Button>
          {:else}
            <Button href="/import" size="sm" icon="plus">{t('readers.delivery.go_import')}</Button>
          {/if}
        {/snippet}
      </Alert>
    {:else if phase === 'sent'}
      <p role="status">{t('readers.delivery.sent', { sent: formatNumber(sent ?? 0), waiting: formatNumber(waiting) })}</p>
      {#if stuck}
        <Alert tone="warning" title={t('readers.delivery.stuck', { reader: readerName })} live="polite">
          <p>
            {pair
              ? t('readers.delivery.stuck_folders', { theirs: pair.remote || pair.local, ours: pair.local, reader: readerName })
              : t('readers.delivery.stuck_next', { reader: readerName })}
          </p>
        </Alert>
      {/if}
    {:else}
      <Alert tone="info" title={t('readers.delivery.none_yet')}>
        <p>{t('readers.delivery.none_yet_next', { reader: readerName })}</p>
      </Alert>
    {/if}
    {#if phase !== 'no_shelf'}
      <div class="btn-row">
        <Button icon="send" loading={busy} disabled={asked} onclick={sendNow}>{t('readers.delivery.send_now')}</Button>
      </div>
      {#if asked && result === null}<p class="hint" role="status">{t('readers.delivery.asked')}</p>{/if}
      {#if result}
        <p role="status" data-testid="delivery-result">
          {#if result.kind === 'sent'}
            {t('readers.delivery.result_sent', { count: result.count })}
          {:else if allEmpty}
            {t('readers.delivery.result_shelf_empty', { count: emptyShelves.length, names: emptyShelves.join(', ') })}
          {:else if result.kind === 'nothing_empty'}
            {t('readers.delivery.result_empty')}
          {:else}
            {t('readers.delivery.result_nothing_new')}
          {/if}
        </p>
      {/if}
    {/if}
    {#if reauthMethods}
      <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => (reauthMethods = null)} />
    {/if}
  </section>
{/if}
