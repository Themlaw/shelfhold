<script lang="ts">
  // The import of a Suwayomi tree: a folder of the server read first (nothing written), then taken
  // in on a confirmed gesture. The same method as `import tree` on the command line; the folder
  // is a path of the server, so the action is reserved to a fresh administrator session.
  import { importTree } from '#lib/api/index.ts';
  import type { ImportTreeOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  let { onimported }: { onimported?: () => void | Promise<void> } = $props();

  const action = new AdminAction();
  let path = $state('');
  let pathError = $state('');
  let report = $state<ImportTreeOut | null>(null);
  let confirmOpen = $state(false);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function run(dryRun: boolean): Promise<void> {
    const clean = path.trim();
    pathError = '';
    if (!clean.startsWith('/')) {
      pathError = t('admin.import.tree_path_error');
      return;
    }
    await action.act(async () => {
      const { data } = await importTree({
        headers: headers(),
        body: { path: clean, dry_run: dryRun },
        throwOnError: true
      });
      report = data;
      if (!dryRun) {
        action.notice = t('admin.import.tree_done', { count: data.outcomes.length });
        await onimported?.();
      }
    });
  }
</script>

<section class="section" aria-labelledby="import-tree">
  <div class="section-head"><h2 id="import-tree">{t('admin.import.tree_title')}</h2></div>
  <p class="hint">{t('admin.import.tree_lede')}</p>
  <form
    class="form"
    onsubmit={(event) => {
      event.preventDefault();
      void run(true);
    }}
    novalidate
  >
    <Field label={t('admin.import.tree_path')} hint={t('admin.import.tree_path_help')} error={pathError} required>
      {#snippet children(control)}<Input {...control} mono bind:value={path} autocomplete="off" />{/snippet}
    </Field>
    <div class="btn-row">
      <Button type="submit" icon="search" loading={action.busy}>{t('admin.import.tree_check')}</Button>
    </div>
  </form>

  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}
    <ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />
  {/if}

  {#if report}
    <div class="report" data-testid="tree-report">
      <p role="status">
        {report.dry_run
          ? t('admin.import.tree_ready', { count: report.ready.length })
          : t('admin.import.tree_done', { count: report.outcomes.length })}
      </p>
      {#if report.waiting.length > 0}
        <h3>{t('admin.import.tree_waiting')}</h3>
        <ul>
          {#each report.waiting as item (item.path)}
            <li><code>{item.path}</code> <span class="muted">{item.message ?? item.code}</span></li>
          {/each}
        </ul>
      {/if}
      {#if report.refused.length > 0}
        <h3>{t('admin.import.tree_refused')}</h3>
        <ul>
          {#each report.refused as item (item.path)}
            <li><code>{item.path}</code> <span class="muted">{item.message ?? item.code}</span></li>
          {/each}
        </ul>
      {/if}
      {#if report.dry_run && report.ready.length > 0}
        <div class="btn-row">
          <Button variant="primary" icon="download" onclick={() => (confirmOpen = true)}>
            {t('admin.import.tree_apply', { count: report.ready.length })}
          </Button>
        </div>
      {:else if report.dry_run}
        <p class="hint">{t('admin.import.tree_nothing')}</p>
      {/if}
    </div>
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}

<ConfirmDialog
  bind:open={confirmOpen}
  title={t('admin.import.tree_confirm_title', { count: report?.ready.length ?? 0 })}
  message={t('admin.import.tree_confirm_message')}
  confirmLabel={t('admin.import.tree_confirm')}
  tone="primary"
  onconfirm={() => run(false)}
/>

<style>
  .form {
    display: grid;
    gap: var(--space-3);
    max-inline-size: var(--form-max);
  }
  .report ul {
    margin: 0;
    padding-left: var(--space-4);
  }
  code {
    overflow-wrap: anywhere;
  }
  .muted {
    color: var(--color-muted);
  }
</style>
