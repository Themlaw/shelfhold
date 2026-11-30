<script lang="ts">
  // « En attente » (EF-INT-023, EF-EXP-018): the two waits an administrator leaves with a word, not
  // a command. A series paused because another program wrote in its folder is resumed once what
  // is on disk is the new baseline (`series resume`); a file that went missing is either put back
  // by the next export or left behind for good (`missing resolve`). The rest of what waits is on
  // the health page.
  import { onMount } from 'svelte';
  import { missingResolve, seriesResume, status } from '#lib/api/index.ts';
  import type { WaitingOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const guard = new Guard();
  const action = new AdminAction();
  let waiting = $state<WaitingOut[] | null>(null);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  const paused = $derived((waiting ?? []).filter((w) => w.state === 'paused_foreign_writer'));
  const missing = $derived((waiting ?? []).filter((w) => w.state === 'missing' && destinationOf(w) !== null));
  const others = $derived((waiting ?? []).length - paused.length - missing.length);

  /** The destination of a missing file: the one the command names (`missing resolve <dest> <item>`). */
  function destinationOf(item: WaitingOut): string | null {
    const words = item.command.split(/\s+/);
    const at = words.indexOf('resolve');
    const found = at >= 0 ? words[at + 1] : undefined;
    return found && !found.startsWith('-') && !found.startsWith('(') ? found : null;
  }

  async function load(): Promise<void> {
    await guard.run(async () => {
      const { data } = await status({ throwOnError: true });
      waiting = data.waiting;
    });
  }
  onMount(load);

  async function resume(item: WaitingOut): Promise<void> {
    const ok = await action.act(async () => {
      await seriesResume({ headers: headers(), path: { export_series_id: item.subject }, throwOnError: true });
    }, t('admin.waits.resumed'));
    if (ok) await load();
  }

  async function resolve(item: WaitingOut, choice: 'reexport' | 'unfollow'): Promise<void> {
    const destination = destinationOf(item);
    if (!destination) return;
    const ok = await action.act(
      async () => {
        await missingResolve({
          headers: headers(),
          path: { destination_id: destination, export_item_id: item.subject },
          body: { action: choice },
          throwOnError: true
        });
      },
      t(choice === 'reexport' ? 'admin.waits.reexport_done' : 'admin.waits.unfollow_done')
    );
    if (ok) await load();
  }
</script>

<svelte:head><title>{t('admin.waits.title')}</title></svelte:head>

<main class="page">
  <PageHead
    title={t('admin.waits.title')}
    lede={t('admin.waits.lede')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('admin.waits.title') }]}
  />

  {#if guard.state === 'forbidden'}
    <ErrorState kind="forbidden" title={t('admin.noms.forbidden_title')} headingLevel={2}>{t('admin.waits.forbidden')}</ErrorState>
  {:else if guard.state === 'signed_out'}
    <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>{t('admin.signed_out')}</ErrorState>
  {:else if guard.state === 'failed'}
    <ErrorState kind="server" title={t('admin.waits.failed_title')} headingLevel={2}>
      {t('admin.import.failed')}
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else if !waiting}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('admin.waits.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else}
    {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
    {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}

    {#if paused.length === 0 && missing.length === 0}
      <EmptyState title={t('admin.waits.none')} headingLevel={2}>
        {t('admin.waits.none_next')}
        {#snippet actions()}<Button href="/sante">{t('nav.health')}</Button>{/snippet}
      </EmptyState>
    {/if}

    {#if paused.length > 0}
      <section class="section" aria-labelledby="waits-paused">
        <div class="section-head"><h2 id="waits-paused">{t('admin.waits.paused_title', { count: paused.length })}</h2></div>
        <p class="hint">{t('admin.waits.paused_help')}</p>
        <ul class="rows" role="list">
          {#each paused as item (item.subject)}
            <li>
              <span class="what"><code>{item.subject}</code> <span class="muted">{item.reason}</span></span>
              <Button size="sm" variant="primary" icon="play" onclick={() => resume(item)}>{t('admin.waits.resume')}</Button>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    {#if missing.length > 0}
      <section class="section" aria-labelledby="waits-missing">
        <div class="section-head"><h2 id="waits-missing">{t('admin.waits.missing_title', { count: missing.length })}</h2></div>
        <p class="hint">{t('admin.waits.missing_help')}</p>
        <ul class="rows" role="list">
          {#each missing as item (item.subject)}
            <li>
              <span class="what"><code>{item.reason}</code></span>
              <span class="btns">
                <Button size="sm" variant="primary" onclick={() => resolve(item, 'reexport')}>{t('admin.waits.reexport')}</Button>
                <Button size="sm" variant="danger-ghost" onclick={() => resolve(item, 'unfollow')}>{t('admin.waits.unfollow')}</Button>
              </span>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    {#if others > 0}
      <p class="hint">
        {t('admin.waits.others', { count: others })}
        <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
        <a href="/sante">{t('nav.health')}</a>
      </p>
    {/if}
  {/if}

  {#if guard.reauthMethods}
    <ReauthPrompt methods={guard.reauthMethods} ondone={() => guard.afterReauth()} oncancel={() => guard.cancelReauth()} />
  {/if}
  {#if action.reauthMethods}
    <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
  {/if}
</main>

<style>
  .rows {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .rows > li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding-block: var(--space-3);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .what {
    overflow-wrap: anywhere;
    min-inline-size: 0;
  }
  .btns {
    display: inline-flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }
  .muted {
    color: var(--color-muted);
  }
</style>
