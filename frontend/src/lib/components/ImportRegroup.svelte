<script lang="ts">
  // The files imported one by one before the folder understood series, gathered into series
  // (EF-BIB-025): the plan is read first (nothing written), then applied on a confirmed gesture,
  // call after call until the server says nothing remains. The same method as `import regroup`
  // on the command line; the action is reserved to a fresh administrator session.
  import { regroup } from '#lib/api/index.ts';
  import type { RegroupOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  let { ondone }: { ondone?: () => void | Promise<void> } = $props();

  const SHOWN = 20; // the series of the plan listed by name; the rest are counted
  const MAX_CALLS = 50; // a guard: each call does at most its budget, the screen stops after this
  const action = new AdminAction();
  let plan = $state<RegroupOut | null>(null);
  let confirmOpen = $state(false);
  const groups = $derived(plan?.groups ?? []);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function preview(): Promise<void> {
    await action.act(async () => {
      const { data } = await regroup({ headers: headers(), body: { apply: false }, throwOnError: true });
      plan = data;
    });
  }

  async function apply(): Promise<void> {
    let series = 0;
    const ok = await action.act(async () => {
      for (let call = 0; call < MAX_CALLS; call += 1) {
        const { data } = await regroup({ headers: headers(), body: { apply: true }, throwOnError: true });
        series += data.series ?? 0;
        if ((data.remaining ?? 0) <= 0) return;
      }
    });
    if (ok) {
      plan = null;
      action.notice = t('admin.import.flatten_done', { count: series });
      await ondone?.();
    }
  }
</script>

<section class="section" aria-labelledby="import-flatten">
  <div class="section-head"><h2 id="import-flatten">{t('admin.import.flatten_title')}</h2></div>
  <p class="hint">{t('admin.import.flatten_lede')}</p>
  <div class="btn-row">
    <Button icon="search" onclick={preview} loading={action.busy}>{t('admin.import.flatten_check')}</Button>
  </div>

  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}
    <ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />
  {/if}

  {#if plan}
    <div class="report" data-testid="regroup-plan">
      <p role="status">
        {groups.length === 0
          ? t('admin.import.flatten_nothing')
          : t('admin.import.flatten_plan', { series: groups.length, works: plan.merged_works })}
      </p>
      {#if groups.length > 0}
        <ul>
          {#each groups.slice(0, SHOWN) as group (group.works.join(' ') || group.title)}
            <li>
              <strong>{group.title}</strong>
              <span class="muted">
                {t('admin.import.flatten_group', { count: group.units })}{group.joins_existing ? ` · ${t('admin.import.flatten_joins')}` : ''}
              </span>
            </li>
          {/each}
        </ul>
        {#if groups.length > SHOWN}
          <p class="hint">{t('admin.import.flatten_more', { count: groups.length - SHOWN })}</p>
        {/if}
        <div class="btn-row">
          <Button variant="primary" onclick={() => (confirmOpen = true)}>{t('admin.import.flatten')}</Button>
        </div>
      {/if}
    </div>
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}

<ConfirmDialog
  bind:open={confirmOpen}
  title={t('admin.import.flatten_confirm_title', { count: groups.length })}
  message={t('admin.import.flatten_confirm_message')}
  confirmLabel={t('admin.import.flatten')}
  tone="primary"
  onconfirm={apply}
/>

<style>
  .report ul {
    margin: 0;
    padding-left: var(--space-4);
  }
  .muted {
    color: var(--color-muted);
  }
</style>
