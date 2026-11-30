<script lang="ts">
  // « Ne plus suivre » (EF-SRC-029): the administrator stops following a series from the sheet of
  // the series or of the work. The series stays in the service it comes from unless the person
  // asks to remove it there too, which is asked for a second time in words. One line per source
  // the series is followed through.
  import { unfollow } from '#lib/api/index.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  type Source = { source_key: string; remote_id: string; active: boolean };
  let {
    bindings,
    followed,
    onchanged
  }: { bindings: readonly Source[]; followed: boolean; onchanged?: () => void | Promise<void> } = $props();

  const action = new AdminAction();
  let asking = $state<Source | null>(null);
  let open = $state(false);
  let removeUpstream = $state(false);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const sources = $derived(
    bindings.filter((b, i) => b.active && bindings.findIndex((o) => o.source_key === b.source_key && o.remote_id === b.remote_id) === i)
  );

  function ask(source: Source): void {
    asking = source;
    open = true;
  }

  async function stop(): Promise<void> {
    const source = asking;
    if (!source) return;
    const remove = removeUpstream;
    const ok = await action.act(async () => {
      await unfollow({
        headers: headers(),
        body: { source_key: source.source_key, remote_id: source.remote_id, remove_upstream: remove, confirm: remove },
        throwOnError: true
      });
    }, t(remove ? 'admin.follow.stopped_upstream' : 'admin.follow.stopped'));
    if (ok) await onchanged?.();
  }
</script>

{#if followed && sources.length > 0}
  <section class="section" aria-labelledby="follow-title">
    <div class="section-head"><h2 id="follow-title">{t('admin.follow.title')}</h2></div>
    <p class="hint">{t('admin.follow.help')}</p>
    {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
    {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}
    <Checkbox bind:checked={removeUpstream} label={t('admin.follow.remove_upstream')} hint={t('admin.follow.remove_upstream_help')} />
    <ul class="sources" role="list">
      {#each sources as source (source.source_key + source.remote_id)}
        <li>
          <span>{source.source_key}</span>
          <Button size="sm" variant="danger-ghost" icon="x" onclick={() => ask(source)}>{t('admin.follow.stop')}</Button>
        </li>
      {/each}
    </ul>
  </section>
{/if}

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}

{#if asking}
  <ConfirmDialog
    bind:open
    title={t('admin.follow.confirm_title', { source: asking.source_key })}
    message={t(removeUpstream ? 'admin.follow.confirm_message_upstream' : 'admin.follow.confirm_message')}
    confirmLabel={t('admin.follow.stop')}
    onconfirm={stop}
  />
{/if}

<style>
  .sources {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .sources > li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2);
    padding-block: var(--space-2);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
</style>
