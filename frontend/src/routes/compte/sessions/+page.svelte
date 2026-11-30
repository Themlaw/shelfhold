<script lang="ts">
  // « Sessions de tout le monde » (EF-USR-022): the administrator sees every device signed in to the
  // instance and closes one; the answer is immediate, and the person is signed out on that device.
  import { onMount } from 'svelte';
  import { adminSessionRevoke, adminSessionsList } from '#lib/api/index.ts';
  import type { AdminSessionItem } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { formatDateTime } from '#lib/i18n/format.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import type { Column } from '#lib/ui/molecules/TableRow.svelte';
  import DataTable from '#lib/ui/organisms/DataTable.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const guard = new Guard();
  const action = new AdminAction();
  let sessions = $state<AdminSessionItem[] | null>(null);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const columns: readonly Column[] = [
    { key: 'username', label: t('account.col_profile'), primary: true },
    { key: 'device', label: t('account.col_device') },
    { key: 'seen', label: t('account.col_seen') },
    { key: 'actions', label: t('account.col_actions'), actions: true, hideLabel: true }
  ];

  async function load(): Promise<void> {
    await guard.run(async () => {
      const { data } = await adminSessionsList({ throwOnError: true });
      sessions = data.items;
    });
  }
  onMount(load);

  async function close(session: AdminSessionItem): Promise<void> {
    const ok = await action.act(async () => {
      await adminSessionRevoke({ headers: headers(), path: { session_id: session.id }, throwOnError: true });
    }, t('account.closed_for', { name: session.username }));
    if (ok) await load();
  }
</script>

<svelte:head><title>{t('account.all_sessions')}</title></svelte:head>

<main class="page">
  <PageHead
    title={t('account.all_sessions')}
    lede={t('account.all_lede')}
    crumbs={[{ label: t('nav.account'), href: '/compte' }, { label: t('account.all_sessions') }]}
  />
  {#if guard.state === 'forbidden'}
    <ErrorState kind="forbidden" title={t('admin.noms.forbidden_title')} headingLevel={2}>{t('account.all_forbidden')}</ErrorState>
  {:else if guard.state === 'signed_out'}
    <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>{t('admin.signed_out')}</ErrorState>
  {:else if guard.state === 'failed'}
    <ErrorState kind="server" title={t('account.failed_title')} headingLevel={2}>
      {t('account.failed')}
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else if sessions === null}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('account.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else}
    {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
    {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}
    <DataTable
      caption={t('account.all_sessions')}
      captionHidden
      {columns}
      rows={sessions.map((s) => ({ ...s }))}
      key={(row) => String(row.id)}
    >
      {#snippet cell(column, row)}
        {@const session = row as unknown as AdminSessionItem}
        {#if column.key === 'username'}
          {session.username}
          {#if session.current}<Badge tone="accent">{t('account.this_one')}</Badge>{/if}
        {:else if column.key === 'device'}
          {session.device ?? t('account.device_unknown')}
        {:else if column.key === 'seen'}
          {formatDateTime(session.last_seen_at)}
        {:else if !session.current}
          <Button
            size="sm"
            variant="danger-ghost"
            aria-label={t('account.close_named_admin', { name: session.username, device: session.device ?? t('account.device_unknown') })}
            onclick={() => close(session)}>{t('account.close')}</Button
          >
        {/if}
      {/snippet}
      {#snippet empty()}
        <EmptyState title={t('account.sessions_none')} headingLevel={3} art={false} />
      {/snippet}
    </DataTable>
  {/if}
  {#if guard.reauthMethods}
    <ReauthPrompt methods={guard.reauthMethods} ondone={() => guard.afterReauth()} oncancel={() => guard.cancelReauth()} />
  {/if}
  {#if action.reauthMethods}
    <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
  {/if}
</main>
