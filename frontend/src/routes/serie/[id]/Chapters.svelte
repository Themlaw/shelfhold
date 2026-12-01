<script lang="ts">
  // The chapters of an Edition, in reading order (EF-BIB-005): one page of the units the server
  // lists, each a row of the table of contents. A readable unit opens in the reader; the read
  // state (read, in progress) is shown when the server gives one, and nothing is made up for the
  // others.
  import { editionUnits } from '#lib/api/index.ts';
  import { chapterLabel, chapterNumber } from '#lib/chapters.ts';
  import type { EditionUnitOut } from '#lib/api/types.gen.ts';
  import { t } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import ChapterRow from '#lib/ui/molecules/ChapterRow.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import Pagination from '#lib/ui/molecules/Pagination.svelte';

  const PAGE_SIZE = 50;

  // `workId`: the sheet the reader brings her back to when a chapter cannot be opened
  // `linked`: false when nothing of the book can be opened: the chapters are plain text (their progress stays)
  // `single`: a lone book (one EPUB or PDF) has no chapters to list: nothing is shown for one file or none
  // `series`: the name of the book, so that a title that is only it and a code of the file reads « Chapitre N »
  let {
    editionId,
    workId,
    linked = true,
    single = false,
    count = $bindable<number | null>(null),
    series = null
  }: { editionId: string; workId?: string; linked?: boolean; single?: boolean; count?: number | null; series?: string | null } = $props();

  let items = $state<EditionUnitOut[]>([]);
  let total = $state(0);
  let page = $state(1);
  let loading = $state(true);
  let problem = $state<ProblemView | null>(null);

  // volumes, not chapters: the words say so (« Tomes », « Tome 1 »)
  const volumes = $derived(items.length > 0 && items.every((unit) => unit.kind === 'volume'));
  const pages = $derived(Math.max(1, Math.ceil(total / PAGE_SIZE)));

  async function load(target: number): Promise<void> {
    loading = true;
    const { data, error } = await editionUnits({
      path: { edition_id: editionId },
      query: { limit: PAGE_SIZE, offset: (target - 1) * PAGE_SIZE }
    });
    loading = false;
    if (error !== undefined || !data) {
      problem = problemView(error);
      return;
    }
    problem = null;
    items = data.items;
    total = data.total;
    count = data.total;
    page = target;
  }

  const rowState = (unit: EditionUnitOut) =>
    !unit.readable && linked ? 'locked' : unit.read_state === 'read' ? 'read' : unit.read_state === 'in_progress' ? 'current' : undefined;

  $effect(() => {
    void editionId;
    void load(1);
  });
</script>

{#if !single || problem || total > 1}
<section class="section" aria-labelledby="chapters-title">
  <div class="section-head">
    <h2 id="chapters-title">{volumes ? t('chapters.title_volumes') : t('chapters.title')}</h2>
    {#if !problem && total > 0}<span class="folio">{t(volumes ? 'chapters.count_volumes' : 'chapters.count', { count: total })}</span>{/if}
  </div>
  {#if problem}
    <ErrorState kind="server" title={t('chapters.error_title')} headingLevel={2}>
      {t('chapters.error')}
      {#snippet actions()}<Button icon="refresh" onclick={() => void load(page)}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else if loading && items.length === 0}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('chapters.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else if items.length === 0}
    <EmptyState title={t('chapters.empty')} headingLevel={3} art={false} />
  {:else}
    <ol class="toc" aria-busy={loading} aria-label={volumes ? t('chapters.title_volumes') : t('chapters.title')}>
      {#each items as unit (unit.id)}
        <ChapterRow
          number={chapterNumber(unit.number)}
          title={chapterLabel(unit.title, unit.number, series, volumes)}
          href={unit.readable && linked ? `/lire/unit/${unit.id}${workId ? `?from=${workId}` : ''}` : null}
          state={rowState(unit)}
        >
          {#snippet end()}
            {#if unit.read_state === 'read'}{t('chapters.read')}{:else if unit.read_state === 'in_progress'}{t('chapters.in_progress')}{/if}
          {/snippet}
        </ChapterRow>
      {/each}
    </ol>
    {#if pages > 1}
      <Pagination {page} {pages} label={t('chapters.pagination')} onpage={(target) => void load(target)} />
    {/if}
  {/if}
</section>
{/if}
