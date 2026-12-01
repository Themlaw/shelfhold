<script lang="ts">
  // The "À ranger" view (EF-EXP-046): the Editions on no shelf. They are not exported; their
  // copy is kept as received. An adult chooses the shelf of each one here, or lets the kind of the
  // series choose it (the proposal); a shelf below 18+ takes it only through the admission, and
  // the answer says when it did not.
  import { onMount } from 'svelte';
  import { fileEdition, shelfProposal, shelves as listShelves, toShelveList } from '#lib/api/index.ts';
  import type { ShelfItemOut, ToShelveItem } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import type { Column } from '#lib/ui/molecules/TableRow.svelte';
  import DataTable from '#lib/ui/organisms/DataTable.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  let items = $state<ToShelveItem[]>([]);
  let loaded = $state(false);
  let signedOut = $state(false);
  let failed = $state(false);
  let shelves = $state<ShelfItemOut[]>([]);
  let chosen = $state<Record<string, string>>({});
  let hint = $state<Record<string, string>>({});
  const action = new AdminAction();
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const DEFAULT = '__default'; // no shelf named: the one the kind of the series proposes

  const columns: readonly Column[] = [
    { key: 'title', label: t('toShelve.col.title'), primary: true },
    { key: 'lang', label: t('toShelve.col.lang') },
    { key: 'media', label: t('toShelve.col.media') },
    { key: 'shelf', label: t('admin.toshelve.col_shelf') }
  ];

  async function proposal(item: ToShelveItem): Promise<void> {
    await action.act(async () => {
      const { data } = await shelfProposal({ path: { edition_id: item.edition_id }, throwOnError: true });
      const id = (data as { shelf_id: string | null }).shelf_id;
      if (id) {
        chosen[item.edition_id] = id;
        hint[item.edition_id] = '';
      } else {
        hint[item.edition_id] = t('admin.toshelve.no_proposal');
      }
    });
  }

  async function file(item: ToShelveItem): Promise<void> {
    const pick = chosen[item.edition_id];
    if (!pick) return;
    const ok = await action.act(async () => {
      const { data } = await fileEdition({
        headers: headers(),
        path: { edition_id: item.edition_id },
        body: { shelf_id: pick === DEFAULT ? null : pick },
        throwOnError: true
      });
      const answer = data as { filed: boolean; reason?: string | null };
      if (!answer.filed) {
        hint[item.edition_id] = t('admin.toshelve.not_filed');
        throw Object.assign(new Error('not filed'), { code: 'not_filed' });
      }
      items = items.filter((x) => x.edition_id !== item.edition_id);
      action.notice = t('admin.toshelve.filed', { title: item.title });
    });
    if (!ok && action.problem?.code === 'not_filed') action.problem = null; // said on the row
  }

  /** "Tout ranger selon le type": each edition on the shelf its kind proposes, one by one through
   * the same admission; what a shelf refuses stays listed, and the count says so. */
  async function fileAll(): Promise<void> {
    const queue = [...items];
    let done = 0;
    await action.act(async () => {
      for (const item of queue) {
        const { data } = await fileEdition({
          headers: headers(),
          path: { edition_id: item.edition_id },
          body: { shelf_id: null },
          throwOnError: true
        });
        if ((data as { filed: boolean }).filed) {
          done += 1;
          items = items.filter((x) => x.edition_id !== item.edition_id);
        } else {
          hint[item.edition_id] = t('admin.toshelve.not_filed');
        }
      }
      action.notice = t('admin.toshelve.filed_all', { done, left: queue.length - done });
    });
  }

  onMount(async () => {
    try {
      const { data } = await toShelveList({ throwOnError: true });
      items = data.items;
      try {
        const found = await listShelves({ throwOnError: false });
        shelves = found.data?.items ?? [];
      } catch {
        shelves = []; // the list of shelves is a help: the proposal still files
      }
      loaded = true;
    } catch (error) {
      if (needsSession(error)) signedOut = true;
      else failed = true;
    }
  });
</script>

<svelte:head>
  <title>{t('toShelve.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('toShelve.title')}
    lede={t('toShelve.explain')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('toShelve.title') }]}
  >
    {#snippet actions()}
      {#if items.length > 0}
        <Button variant="primary" disabled={action.busy} onclick={fileAll}>{t('admin.toshelve.file_all')}</Button>
      {/if}
      <Button href="/a-ranger/meme-oeuvre">{t('toShelve.same_work')}</Button>
    {/snippet}
  </PageHead>

  {#if signedOut}
    <Alert tone="danger" live="assertive" title={t('toRate.signed_out')} />
  {:else if failed}
    <Alert tone="danger" live="assertive" title={t('toShelve.error')} />
  {:else if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('toShelve.loading')}</p>
      <div class="loading">
        {#each { length: 5 }, index (index)}
          <Skeleton />
        {/each}
      </div>
    </div>
  {:else}
    {#if action.notice}<Alert tone="success" live="polite" title={action.notice} />{/if}
    {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}
    <DataTable
      caption={t('toShelve.caption')}
      captionHidden
      {columns}
      rows={items}
      key={(item) => item.edition_id}
      compact
    >
      {#snippet cell(column, item)}
        {#if column.key === 'title'}
          <span class="long">{item.title}</span>
        {:else if column.key === 'lang'}
          {item.lang}
        {:else if column.key === 'media'}
          {item.media}
        {:else}
          <div class="file">
            <Select
              aria-label={t('admin.toshelve.pick', { title: item.title })}
              value={chosen[item.edition_id] ?? ''}
              options={[
                { value: '', label: t('admin.toshelve.choose'), disabled: true },
                { value: DEFAULT, label: t('admin.toshelve.by_kind') },
                ...shelves.map((s) => ({ value: s.id, label: s.name }))
              ]}
              onchange={(e) => (chosen[item.edition_id] = (e.target as HTMLSelectElement).value)}
            />
            <Button size="sm" variant="primary" disabled={!chosen[item.edition_id]} onclick={() => file(item)}>
              {t('admin.toshelve.file')}
            </Button>
            <Button size="sm" variant="ghost" onclick={() => proposal(item)}>{t('admin.toshelve.proposal')}</Button>
            {#if hint[item.edition_id]}<span class="hint" role="status">{hint[item.edition_id]}</span>{/if}
          </div>
        {/if}
      {/snippet}
      {#snippet empty()}
        <EmptyState title={t('toShelve.none')}>
          {t('admin.toshelve.none_next')}
        </EmptyState>
      {/snippet}
    </DataTable>
  {/if}
  {#if action.reauthMethods}
    <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
  {/if}
</main>

<style>
  .loading {
    display: grid;
    gap: var(--space-4);
  }
  .file {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }
  .long {
    overflow-wrap: anywhere;
  }
</style>
