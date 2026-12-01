<script lang="ts">
  // « Mes favoris et séries suivies » (EF-USR-007): the two marks of the sheet of a book, gathered
  // where they can be found again. The marks are the profile's own (the server lists hers and no
  // one else's); the title, the cover and the opening of each book come from its sheet, which the
  // server refuses for a book she may not see: such a book is left out, never named.
  import { onMount } from 'svelte';
  import { listState, workSheet } from '#lib/api/index.ts';
  import type { WorkSheetOut } from '#lib/api/types.gen.ts';
  import { t, tFor } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { coverKind } from '#lib/ui/atoms/cover.ts';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';
  import SeriesCard from '#lib/ui/molecules/SeriesCard.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import Shelf from '#lib/ui/organisms/Shelf.svelte';

  type User = { name: string; role: 'admin' | 'member' | 'child' } | null;
  let { data }: { data?: { user?: User } } = $props();
  const child = $derived(data?.user?.role === 'child');

  /** More than this many marks: the first ones only (each one asks for its sheet). */
  const MAX = 60;

  let favorites = $state<WorkSheetOut[]>([]);
  let followed = $state<WorkSheetOut[]>([]);
  let loaded = $state(false);
  let problem = $state<ProblemView | null>(null);

  async function load(): Promise<void> {
    const { data: marks, error } = await listState();
    if (error !== undefined || !marks) {
      problem = problemView(error);
      loaded = true;
      return;
    }
    problem = null;
    const kept = marks.items.filter((mark) => mark.favorite || mark.followed).slice(0, MAX);
    const sheets: Record<string, WorkSheetOut> = {};
    await Promise.all(
      kept.map(async (mark) => {
        try {
          const { data: sheet } = await workSheet({ path: { work_id: mark.work_id } });
          if (sheet) sheets[mark.work_id] = sheet;
        } catch {
          /* a sheet that cannot be read leaves the book out */
        }
      })
    );
    const pick = (flag: 'favorite' | 'followed') =>
      kept.filter((mark) => mark[flag]).flatMap((mark) => sheets[mark.work_id] ?? []);
    favorites = pick('favorite');
    followed = pick('followed');
    loaded = true;
  }

  onMount(() => void load());

  const thumb = (hash: string | null | undefined) => (hash ? `/api/v1/thumbnails/${hash}/320` : null);
</script>

<svelte:head>
  <title>{tFor(child, 'marks.title')}</title>
</svelte:head>

<main class="page">
  <PageHead title={tFor(child, 'marks.title')} lede={child ? t('marks.lede_child') : t('marks.lede')} />

  {#if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{tFor(child, 'marks.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else if problem}
    <ProblemAlert {problem} onretry={load} />
  {:else if favorites.length === 0 && followed.length === 0}
    <EmptyState title={child ? t('marks.empty_title_child') : t('marks.empty_title')} headingLevel={2}>
      <p>{child ? t('marks.empty_body_child') : t('marks.empty_body')}</p>
      {#snippet actions()}<Button href="/bibliotheque" icon="books">{t('marks.empty_action')}</Button>{/snippet}
    </EmptyState>
  {:else}
    {#each [{ id: 'favorites', title: t('marks.favorites'), hint: tFor(child, 'marks.favorites_hint'), items: favorites }, { id: 'followed', title: tFor(child, 'marks.followed'), hint: tFor(child, 'marks.followed_hint'), items: followed }] as group (group.id)}
      {#if group.items.length > 0}
        <section class="section" aria-labelledby="marks-{group.id}">
          <div class="section-head">
            <h2 id="marks-{group.id}">{group.title}</h2>
            <span class="folio">{group.hint}</span>
          </div>
          <Shelf label={group.title} {child}>
            {#each group.items as work (work.work_id)}
              <div role="listitem">
                <SeriesCard
                  title={work.title}
                  seed={work.work_id}
                  author={work.authors[0] ?? null}
                  src={thumb(work.cover_hash)}
                  kind={coverKind(work.kind)}
                  href="/oeuvre/{work.work_id}"
                  headingLevel={3}
                />
              </div>
            {/each}
          </Shelf>
        </section>
      {/if}
    {/each}
  {/if}
</main>
