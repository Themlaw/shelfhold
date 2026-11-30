<script lang="ts">
  // The files a family shelf refuses (an age ceiling lowered, a series rated stricter): looked at
  // first, taken out only on a second, confirmed gesture. It is the screen of what
  // `shelf withdraw` does on the command line, with the same plan and the same version check.
  import { withdrawalApply, withdrawalPlan } from '#lib/api/index.ts';
  import type { ShelfItemOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  type Item = { edition_id: string; shelf_id: string; reason: string; files: string[] };
  type Plan = { version: string; items: Item[] };

  let { shelves }: { shelves: ShelfItemOut[] } = $props();

  const action = new AdminAction();
  let plan = $state<Plan | null>(null);
  let confirmOpen = $state(false);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const shelfName = (id: string) => shelves.find((s) => s.id === id)?.name ?? id;
  const fileCount = $derived((plan?.items ?? []).reduce((n, item) => n + item.files.length, 0));

  async function look(): Promise<void> {
    plan = null;
    await action.act(async () => {
      const { data } = await withdrawalPlan({ throwOnError: true });
      plan = data as unknown as Plan;
    });
  }

  async function apply(): Promise<void> {
    const current = plan;
    if (!current) return;
    const ok = await action.act(async () => {
      const { data } = await withdrawalApply({
        headers: headers(),
        body: { if_match: current.version },
        throwOnError: true
      });
      const files = (data as { files?: number }).files ?? 0;
      plan = null;
      action.notice = t('admin.withdrawals.done', { count: files });
    });
    if (!ok && action.problem?.code === 'plan.stale') plan = null; // look again: the library moved
  }
</script>

<section class="section" aria-labelledby="withdrawals">
  <div class="section-head"><h2 id="withdrawals">{t('admin.withdrawals.title')}</h2></div>
  <p class="hint">{t('admin.withdrawals.lede')}</p>
  <div class="btn-row">
    <Button icon="search" onclick={look} loading={action.busy && plan === null}>{t('admin.withdrawals.look')}</Button>
  </div>
  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}
    <ProblemAlert
      problem={action.problem}
      kind={refusalOf(action.problem)}
      level={3}
      note={action.problem.code === 'plan.stale' ? t('admin.withdrawals.stale') : null}
    />
  {/if}
  {#if plan}
    {#if plan.items.length === 0}
      <EmptyState title={t('admin.withdrawals.none')} headingLevel={3} art={false}>
        {t('admin.withdrawals.none_next')}
      </EmptyState>
    {:else}
      <p role="status">{t('admin.withdrawals.found', { count: fileCount, editions: plan.items.length })}</p>
      <ul class="list" role="list" data-testid="withdrawal-items">
        {#each plan.items as item (item.edition_id + item.shelf_id)}
          <li>
            <strong>{shelfName(item.shelf_id)}</strong>
            <span class="muted">{item.reason}</span>
            <ul class="files">
              {#each item.files.slice(0, 5) as file (file)}<li><code>{file}</code></li>{/each}
              {#if item.files.length > 5}
                <li class="muted">{t('admin.withdrawals.more', { count: item.files.length - 5 })}</li>
              {/if}
            </ul>
          </li>
        {/each}
      </ul>
      <div class="btn-row">
        <Button variant="danger" icon="trash" onclick={() => (confirmOpen = true)}>{t('admin.withdrawals.apply')}</Button>
      </div>
    {/if}
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}

<ConfirmDialog
  bind:open={confirmOpen}
  title={t('admin.withdrawals.confirm_title', { count: fileCount })}
  message={t('admin.withdrawals.confirm_message')}
  confirmLabel={t('admin.withdrawals.apply')}
  onconfirm={apply}
/>

<style>
  .list,
  .files {
    margin: 0;
    padding: 0;
    list-style: none;
    display: grid;
    gap: var(--space-2);
  }
  .list > li {
    padding-block: var(--space-2);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .files {
    padding-left: var(--space-4);
    font-size: var(--step--1);
  }
  code {
    overflow-wrap: anywhere;
  }
  .muted {
    color: var(--color-muted);
  }
</style>
