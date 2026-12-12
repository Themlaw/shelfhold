<script lang="ts">
  // The library (EF-BIB-020, EF-SRC-039): the volumes of what this reader may see, as a grid or a
  // list, filtered by series and by shelf, in the order she picks, a page at a time. The server
  // decides all of it: the list is already her view (a child gets no hidden Work, no hidden
  // series, no count that includes one), the shelf filter exists only for whoever the server lets
  // read the shelves, and every volume opens the sheet of its book (`/oeuvre/…`), whoever she is:
  // no card is dead, whether or not a file can be read yet. The view (filters, order, layout,
  // page) is in the address, so sharing it and going back work.
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { onMount, untrack } from 'svelte';
  import { SvelteURLSearchParams } from 'svelte/reactivity';
  import { listWorks, me as loadMe, shelves as loadShelves } from '#lib/api/index.ts';
  import type { SeriesChoiceOut, ShelfItemOut, WorkItemOut } from '#lib/api/types.gen.ts';
  import { formatNumber, t, tFor, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { variantProperty } from '#lib/themes/variants.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import { coverKind } from '#lib/ui/atoms/cover.ts';
  import Cover from '#lib/ui/atoms/Cover.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Segmented from '#lib/ui/atoms/Segmented.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { blockKind, type BlockKind } from '#lib/ui/molecules/ProblemAlert.svelte';
  import SearchBar from '#lib/ui/molecules/SearchBar.svelte';
  import SeriesCard from '#lib/ui/molecules/SeriesCard.svelte';
  import UnratedNotice from '#lib/components/UnratedNotice.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import Shelf from '#lib/ui/organisms/Shelf.svelte';

  // The grid is paginated by whole rows: a block is a few rows of the columns the theme draws, so
  // that a page boundary never leaves a half row and the next screen empty (L93). « Afficher
  // plus » appends: what is shown is always one prefix of the list, in the same order.
  const ROWS_PER_BLOCK = 3;
  const DEFAULT_COLUMNS = 9; // the desktop grid (`--cover-min`, `--content-max`), measured below
  const MAX_LIMIT = 200; // the bound of `GET /works`
  type Sort = 'title' | 'recent';
  type Layout = 'grid' | 'list';
  type View = { q: string; series: string; shelf: string; sort: Sort; layout: Layout | null; page: number; check: boolean };

  /** The view the address describes: `q`, `series`, `etagere`, `tri` (`recent`), `vue` (`liste`), `page`, `verifier` (`titres`: the titles to check, the administrator's). */
  function parse(params: Pick<URLSearchParams, 'get'>): View {
    const n = Number.parseInt(params.get('page') ?? '', 10);
    const vue = params.get('vue');
    return {
      q: (params.get('q') ?? '').trim(),
      series: params.get('series') ?? '',
      shelf: params.get('etagere') ?? '',
      sort: params.get('tri') === 'recent' ? 'recent' : 'title',
      layout: vue === 'liste' ? 'list' : vue === 'grille' ? 'grid' : null,
      page: Number.isFinite(n) && n > 1 ? n : 1,
      check: params.get('verifier') === 'titres'
    };
  }

  const same = (a: View, b: View): boolean =>
    a.q === b.q && a.series === b.series && a.shelf === b.shelf && a.sort === b.sort && a.layout === b.layout && a.page === b.page && a.check === b.check;

  let meRole = $state<string | null>(null); // the role `/me` answered: the words of the screen follow it
  const child = $derived((page.data as { user?: { role?: unknown } } | undefined)?.user?.role === 'child' || meRole === 'child');
  let view = $state<View>(parse(page.url.searchParams));
  let works = $state<WorkItemOut[]>([]);
  let total = $state(0);
  let series = $state<SeriesChoiceOut[]>([]);
  let shelfChoices = $state<ShelfItemOut[] | null>(null);
  let loaded = $state(false);
  let ready = false;
  let problem = $state<ProblemView | null>(null);
  let blocked = $state<BlockKind | null>(null);
  let facets = true;
  let themeLayout = $state<Layout>('grid');
  let ticket = 0;
  let loadedFor = ''; // the list the Works shown belong to (its filters, order and check)
  let shelvesEl = $state<HTMLDivElement | null>(null);
  let columns = $state(DEFAULT_COLUMNS); // the columns the grid really draws, read from it

  const layout = $derived<Layout>(view.layout ?? themeLayout);
  const block = $derived(Math.max(1, columns) * ROWS_PER_BLOCK);
  const filtered = $derived(view.q !== '' || view.series !== '' || view.shelf !== '' || view.check);
  const admin = $derived(meRole === 'admin');
  // the titles to check are corrected on the administration sheet (the rename of the title is there)
  const checking = $derived(view.check && admin);
  const from = 1; // the list is shown from its first Work: « Afficher plus » appends
  const to = $derived(works.length);
  const more = $derived(works.length < total);
  const seriesName = $derived(series.find((s) => s.id === view.series)?.title ?? '');
  const shelfName = $derived(shelfChoices?.find((s) => s.id === view.shelf)?.name ?? '');
  const sortOptions = $derived([
    { value: 'title', label: t('library.sort_title') },
    { value: 'recent', label: t('library.sort_recent') }
  ]);
  const layoutOptions = $derived([
    { value: 'grid', label: t('library.view_grid'), icon: 'grid' as const },
    { value: 'list', label: t('library.view_list'), icon: 'list' as const }
  ]);

  const thumb = (hash: string | null | undefined, size: 160 | 320): string | null =>
    hash && /^[0-9a-f]{64}$/.test(hash) ? `/api/v1/thumbnails/${hash}/${size}` : null;
  // every volume opens the sheet of its book, whoever asks (the server already chose what she sees)
  const href = (work: WorkItemOut): string =>
    checking && work.edition_id ? `/serie/${work.edition_id}` : `/oeuvre/${work.work_id}`;
  const kindLabel = (work: WorkItemOut): string => t(`library.kind_${coverKind(work.kind)}` as MessageKey);

  function address(v: View): string {
    const params = new SvelteURLSearchParams();
    if (v.q) params.set('q', v.q);
    if (v.series) params.set('series', v.series);
    if (v.shelf) params.set('etagere', v.shelf);
    if (v.sort !== 'title') params.set('tri', v.sort);
    if (v.check) params.set('verifier', 'titres');
    if (v.layout) params.set('vue', v.layout === 'list' ? 'liste' : 'grille');
    if (v.page > 1) params.set('page', String(v.page));
    const query = params.toString();
    return `${page.url.pathname}${query ? `?${query}` : ''}`;
  }

  /** What the list is made of, but its length: the Works already shown stay when a page is added,
   * and a filter, an order or the titles to check start again from nothing. */
  const signature = (v: View): string =>
    [v.q, v.series, v.shelf, v.sort, v.check].join('\u0000');

  async function load(): Promise<void> {
    const mine = ++ticket;
    const target = block * Math.max(1, view.page);
    const asked = signature(view);
    // the grid keeps what it shows: only the missing whole rows are asked for
    let items = loadedFor === asked && works.length > 0 && works.length <= target ? works : [];
    let wantFacets = facets && items.length === 0;
    loaded = true;
    while (items.length < target) {
      const want = Math.min(block, target - items.length, MAX_LIMIT);
      const { data, error } = await listWorks({
        query: {
          limit: want,
          offset: items.length, // the prefix, not a page: the grid appends, it never reorders
          sort: view.sort,
          ...(view.q ? { q: view.q } : {}),
          ...(view.series ? { series_id: view.series } : {}),
          ...(view.shelf ? { shelf_id: view.shelf } : {}),
          ...(checking ? { check: 'titles' as const } : {}),
          ...(wantFacets ? { facets: true } : {})
        }
      });
      if (mine !== ticket) return; // a newer view was asked for meanwhile
      if (error !== undefined || !data) {
        problem = problemView(error);
        blocked = blockKind(error);
        return;
      }
      problem = null;
      blocked = null;
      items = [...items, ...data.items];
      total = data.total;
      if (data.series) series = data.series;
      wantFacets = false;
      facets = false;
      if (data.items.length < want) break; // the list is shorter than asked for: nothing more
    }
    works = items;
    loadedFor = asked;
  }

  /** Change the view: a new filter, order or layout starts again at the first page. */
  function change(next: Partial<View>, keepPage = false): void {
    view = { ...view, ...(keepPage || 'page' in next ? {} : { page: 1 }), ...next };
    // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
    void goto(address(view), { reset: next.page !== undefined, replace: next.layout !== undefined });
    if (next.layout === undefined || next.page !== undefined) void load();
  }

  function clearFilters(): void {
    draft = '';
    change({ q: '', series: '', shelf: '', check: false });
  }

  // the search follows the typing after a short pause, and at once on Enter
  const DEBOUNCE_MS = 300;
  let draft = $state(parse(page.url.searchParams).q);
  $effect(() => {
    const typed = draft.trim();
    if (typed === untrack(() => view.q)) return;
    const timer = setTimeout(() => change({ q: typed }), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  });

  // back and forward: the address changed under us
  const wanted = $derived(parse(page.url.searchParams));
  $effect(() => {
    const next = wanted;
    untrack(() => {
      if (!ready || same(next, view)) return;
      const reload = next.q !== view.q || next.series !== view.series || next.shelf !== view.shelf || next.sort !== view.sort || next.page !== view.page || next.check !== view.check;
      view = next;
      draft = next.q;
      if (reload) void load();
    });
  });

  /** The columns the grid draws now: read from the grid itself, so that a block is whole rows
   * whatever the theme, the width or the layout. A layout that is not a grid keeps the count. */
  function measure(): number {
    const grid = shelvesEl?.querySelector('[role="list"]');
    if (!grid) return columns;
    const tracks = getComputedStyle(grid).gridTemplateColumns.trim();
    const count = tracks ? tracks.split(/\s+/).filter((track) => track && track !== 'none').length : 0;
    return count > 0 ? count : columns;
  }

  onMount(async () => {
    const value = getComputedStyle(document.documentElement).getPropertyValue(variantProperty('cover_layout')).trim();
    themeLayout = value === 'list' ? 'list' : 'grid';
    ready = true;
    // the shelves are the administrator's (they carry the ceilings and the profiles of each one): the
    // other profiles are not asked, so no refusal is provoked on every visit
    const mine = await loadMe().catch(() => ({ data: undefined }));
    meRole = mine.data?.role ?? null;
    if (mine.data?.role === 'admin') {
      const shelves = await loadShelves();
      shelfChoices = shelves.error === undefined && shelves.data ? shelves.data.items : null;
    }
    await load();
    // the width the theme gives the grid decides the block: a measured count reloads once
    const drawn = measure();
    if (drawn !== columns) {
      columns = drawn;
      await load();
    }
  });

  // a window that changed width draws other columns, hence another block: measured again
  onMount(() => {
    const onResize = (): void => {
      const drawn = measure();
      if (drawn === columns) return;
      columns = drawn;
      void load();
    };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  });
</script>

<svelte:head>
  <title>{t('library.title')}</title>
</svelte:head>

<main class="page">
  <PageHead title={t('library.title')} lede={tFor(child, 'library.lede')}>
    {#snippet actions()}
      {#if admin && !view.check}<Button variant="secondary" icon="filter" onclick={() => change({ check: true })}>{t('library.check_titles')}</Button>{/if}
      {#if !child}<Button href="{page.url.pathname}/selections" icon="bookmark">{t('library.selections')}</Button>{/if}
    {/snippet}
  </PageHead>

  <UnratedNotice />

  <div class="toolbar" role="group" aria-label={t('library.toolbar')}>
    <div class="toolbar__search">
      <SearchBar
        bind:value={draft}
        label={t('library.search')}
        showLabel
        placeholder={t('library.search_placeholder')}
        onsearch={(typed) => change({ q: typed })}
      />
    </div>
    {#if series.length > 0}
      <div class="toolbar__item">
        <Field label={t('library.filter_series')}>
          {#snippet children(control)}
            <Select {...control} value={view.series} onchange={(event) => change({ series: event.currentTarget.value })}>
              <option value="">{t('library.filter_all')}</option>
              {#each series as choice (choice.id)}
                <option value={choice.id}>{choice.title}</option>
              {/each}
            </Select>
          {/snippet}
        </Field>
      </div>
    {/if}
    {#if shelfChoices && shelfChoices.length > 0}
      <div class="toolbar__item">
        <Field label={t('library.filter_shelf')}>
          {#snippet children(control)}
            <Select {...control} value={view.shelf} onchange={(event) => change({ shelf: event.currentTarget.value })}>
              <option value="">{t('library.filter_all')}</option>
              {#each shelfChoices as shelf (shelf.id)}
                <option value={shelf.id}>{shelf.name}</option>
              {/each}
            </Select>
          {/snippet}
        </Field>
      </div>
    {/if}
    <div class="toolbar__item">
      <Field label={t('library.sort')}>
        {#snippet children(control)}
          <Select {...control} value={view.sort} options={sortOptions} onchange={(event) => change({ sort: event.currentTarget.value === 'recent' ? 'recent' : 'title' })} />
        {/snippet}
      </Field>
    </div>
    <div class="toolbar__view">
      <Segmented
        name="library-layout"
        legend={t('library.view')}
        hideLegend
        options={layoutOptions}
        value={layout}
        onchange={(value) => change({ layout: value === 'list' ? 'list' : 'grid' })}
      />
    </div>
  </div>

  {#if view.series || view.shelf || view.check}
    <ul class="chips" aria-label={t('library.active_filters')}>
      {#if view.series}
        <li>
          <button type="button" class="chip" onclick={() => change({ series: '' })}>
            <span class="chip__text">{t('library.filter_series')} : {seriesName || view.series}</span>
            <Icon name="x" size="sm" />
            <span class="visually-hidden">{t('library.remove_filter')}</span>
          </button>
        </li>
      {/if}
      {#if view.check}
        <li>
          <button type="button" class="chip" onclick={() => change({ check: false })}>
            <span class="chip__text">{t('library.check_titles')}</span>
            <Icon name="x" size="sm" />
            <span class="visually-hidden">{t('library.remove_filter')}</span>
          </button>
        </li>
      {/if}
      {#if view.shelf}
        <li>
          <button type="button" class="chip" onclick={() => change({ shelf: '' })}>
            <span class="chip__text">{t('library.filter_shelf')} : {shelfName || view.shelf}</span>
            <Icon name="x" size="sm" />
            <span class="visually-hidden">{t('library.remove_filter')}</span>
          </button>
        </li>
      {/if}
      <li><Button variant="ghost" onclick={clearFilters}>{t('library.clear_filters')}</Button></li>
    </ul>
  {/if}

  {#if checking}<p class="hint check-hint" data-testid="check-titles-hint">{t('library.check_titles_hint')}</p>{/if}

  {#if !loaded}
    <div aria-busy="true" class="library-shelf">
      <p class="hint loading" role="status">{t('library.loading')}</p>
      <Shelf label={t('library.loading')} busy>
        {#each { length: 12 }, index (index)}
          <div role="listitem"><Skeleton shape="cover" /></div>
        {/each}
      </Shelf>
    </div>
  {:else if problem}
    <ProblemAlert {problem} kind={blocked} onretry={() => load()} />
  {:else if works.length === 0 && filtered}
    <EmptyState
      variant="filtered"
      title={t('library.filtered_title')}
      query={view.q || undefined}
      onclear={view.q && !view.series && !view.shelf ? clearFilters : undefined}
    >
      <p>{view.q ? t('library.search_empty_description') : t('library.filtered_description')}</p>
      {#snippet actions()}{#if view.series || view.shelf}<Button onclick={clearFilters}>{t('library.clear_filters')}</Button>{/if}{/snippet}
    </EmptyState>
  {:else if works.length === 0}
    <EmptyState title={t(child ? 'library.empty_child_title' : 'library.empty_title')}>
      <p>{t(child ? 'library.empty_child_description' : 'library.empty_description')}</p>
      {#snippet actions()}<Button href="/chercher" variant={child ? 'secondary' : 'primary'} icon="search">{t('library.empty_action')}</Button>{/snippet}
    </EmptyState>
  {:else}
    <p class="folio total" role="status">
      {#if more || view.page > 1}
        {t('library.range', { from: formatNumber(from), to: formatNumber(to), total: formatNumber(total) })}
      {:else}
        {t('library.total', { count: total })}
      {/if}
    </p>
    {#if layout === 'grid'}
      <div class="library-shelf" bind:this={shelvesEl}>
        <Shelf label={t('library.covers')}>
          {#each works as work (work.work_id)}
            <div role="listitem">
              <SeriesCard
                title={work.title}
                seed={work.work_id}
                author={work.author ?? null}
                src={thumb(work.cover_hash, 320)}
                kind={coverKind(work.kind)}
                href={href(work)}
                headingLevel={2}
              >
                {#snippet meta()}{kindLabel(work)}{/snippet}
              </SeriesCard>
            </div>
          {/each}
        </Shelf>
      </div>
    {:else}
      <ul class="rows" aria-label={t('library.covers')}>
        {#each works as work (work.work_id)}
          <li class="row">
            <!-- the cover opens the sheet as the title does: the same target, so it is no second stop for the keyboard or a reader of the screen -->
            <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
            <a class="row__cover" href={href(work)} tabindex="-1" aria-hidden="true">
              <Cover
                title={work.title}
                seed={work.work_id}
                author={work.author ?? null}
                src={thumb(work.cover_hash, 160)}
                kind={coverKind(work.kind)}
                size="sm"
              />
            </a>
            <div class="row__text">
              {#if href(work)}
                <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
                <a class="row__title" href={href(work)} title={work.title}>{work.title}</a>
              {:else}
                <span class="row__title" title={work.title}>{work.title}</span>
              {/if}
              <span class="row__meta">{work.author ?? t('ui.cover.unknown_author')} · {kindLabel(work)}</span>
            </div>
          </li>
        {/each}
      </ul>
    {/if}
    {#if more}
      <div class="more">
        <Button variant="secondary" onclick={() => change({ page: view.page + 1 })}>{t('library.show_more')}</Button>
      </div>
    {/if}
  {/if}
</main>

<style>
  .check-hint {
    margin: 0 0 var(--space-4);
    max-width: var(--measure);
  }
  .more {
    display: flex;
    justify-content: center;
    margin: var(--space-4) 0 var(--space-6);
  }
  .loading {
    margin: 0 0 var(--space-4);
  }
  .toolbar__search {
    flex: 1 1 16rem;
    min-width: 0;
  }
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: var(--space-4);
    margin-bottom: var(--space-4);
    /* the sticky masthead never covers the view switch when the screen scrolls to it */
    scroll-margin-top: calc(var(--header-h) + var(--space-4));
  }
  .toolbar__item {
    flex: 1 1 12rem;
    max-width: 18rem;
    min-width: 0;
  }
  .toolbar__view {
    margin-left: auto;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
    margin: 0 0 var(--space-6);
    padding: 0;
    list-style: none;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--target);
    padding: 0 var(--space-3);
    border: var(--rule-hair) solid var(--color-rule-strong);
    border-radius: var(--radius-sm);
    background: var(--color-surface);
    color: var(--color-ink);
    font: var(--step--1) / 1 var(--font-ui);
    cursor: pointer;
  }
  .chip:hover {
    border-color: var(--color-ink);
  }
  .chip:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .chip__text {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-inline-size: 16rem;
  }
  .total {
    margin: 0 0 var(--space-4);
  }
  /* two volumes to a row on a phone (about 155 px each), not three narrow ones */
  .library-shelf {
    --cover-min: 8.5rem;
  }
  @media (max-width: 40rem) {
    .library-shelf {
      --cover-min: 9.5rem;
    }
  }
  .rows {
    display: grid;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .row {
    display: flex;
    align-items: center;
    gap: var(--space-4);
    min-height: var(--target);
    padding: var(--space-3) 0;
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .row__cover {
    display: block;
    flex: none;
  }
  .row__text {
    display: grid;
    gap: var(--space-1);
    min-width: 0;
  }
  .row__title {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--color-ink);
    font: 600 var(--step-1) / 1.25 var(--font-text);
    text-decoration: none;
  }
  a.row__title {
    display: inline-flex;
    align-items: center;
    min-height: var(--target);
  }
  a.row__title:hover {
    text-decoration: underline;
  }
  a.row__title:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .row__meta {
    color: var(--color-muted);
    font: var(--step--1) / 1.3 var(--font-text);
  }
</style>
