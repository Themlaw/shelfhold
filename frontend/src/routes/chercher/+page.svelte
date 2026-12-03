<script lang="ts">
  // The Search screen (EF-UX-006, EF-UX-011, EF-USR-014). The admin sees what the sources found,
  // where it looked, and the verbs « Ajouter à ma bibliothèque » and « Demander »; the child sees a
  // title and « Demander », nothing else. The screen decides nothing: the shape of the answer says
  // which one it is, and it makes no call the person's role has no use for (an unhandled call fails).
  import { replaceState } from '$app/navigation';
  import { page } from '$app/state';
  import { untrack } from 'svelte';
  import { create as createRequest, search as apiSearch } from '#lib/api/index.ts';
  import type { EditionOut, FamilyItemOut, FamilyOut, FederatedOut, RequestOut, SearchHitOut, SearchedInOut, WorkOut } from '#lib/api/types.gen.ts';
  import type { ShelfholdInterfacesHttpApiSearchSearchOut as SearchOut } from '#lib/api/types.gen.ts';
  import AddSheet from '#lib/components/AddSheet.svelte';
  import SearchedIn from '#lib/components/SearchedIn.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { placeHref } from '#lib/nav.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, requestProblem, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import { coverKind } from '#lib/ui/atoms/cover.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Spinner from '#lib/ui/atoms/Spinner.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ProblemAlert, { blockKind, type BlockKind } from '#lib/ui/molecules/ProblemAlert.svelte';
  import SearchBar from '#lib/ui/molecules/SearchBar.svelte';
  import SeriesCard from '#lib/ui/molecules/SeriesCard.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import Shelf from '#lib/ui/organisms/Shelf.svelte';

  let query = $state('');
  let loading = $state(false);
  let problem = $state<ProblemView | null>(null);
  let blocked = $state<BlockKind | null>(null);
  let raw = $state<object | null>(null);
  let currentScope = $state<'all' | 'local'>('all');
  let groups = $state<WorkOut[]>([]);
  let familyItems = $state<FamilyItemOut[]>([]);
  let hits = $state<SearchHitOut[]>([]);
  let searchedIn = $state<SearchedInOut[]>([]);
  let local = $state<SearchHitOut[]>([]);
  let status = $state<string>('');
  let action = $state<string | null>(null);
  let nextCursor = $state<string | null>(null);
  let added = $state<Set<string>>(new Set());
  let requested = $state(false);
  let openUrl = $state<string | null>(null);
  let familyStatus = $state<Record<string, string>>({});
  let openSheet = $state<{ edition: EditionOut; sourceName: string } | null>(null);
  let focusReturn = $state<HTMLElement | null>(null);

  const isAdminView = $derived(raw !== null && 'searched_in' in raw);
  const childReader = $derived((page.data as { user?: { role?: unknown } } | undefined)?.user?.role === 'child');
  const isFamilyView = $derived(raw !== null && 'local' in raw);
  // some sources did not answer while others did: the list is shown, said to be incomplete
  const partial = $derived(status === 'results' && searchedIn.some((source) => source.status === 'error'));

  const thumb = (hash: string | null | undefined): string | null =>
    hash && /^[0-9a-f]{64}$/.test(hash) ? `/api/v1/thumbnails/${hash}/320` : null;
  // what the library already holds, whoever searches: its own hits, or those beside the child's
  const held = $derived(isFamilyView ? local : hits);

  function sourceNameOf(key: string): string {
    // a series of a connected service carries `service:upstream source`: the service names it
    const known = searchedIn.find((s) => s.source_key === key) ?? searchedIn.find((s) => s.source_key === key.split(':')[0]);
    const name = known?.name ?? key.split(':')[0] ?? key;
    // a connected service names itself in English ("Suwayomi (connected service)"): the person reads the name
    return name.replace(/\s*\(connected service\)\s*$/i, '');
  }

  function formatLabel(format: string): string {
    if (format === 'text') return t('format.text');
    if (format === 'images') return t('format.images');
    if (format === 'file') return t('format.file');
    return format;
  }

  function clear(): void {
    query = '';
    groups = [];
    familyItems = [];
    hits = [];
    searchedIn = [];
    local = [];
    nextCursor = null;
    currentScope = 'all';
    status = '';
    action = null;
    problem = null;
    blocked = null;
    raw = null;
    requested = false;
    openUrl = null;
    added = new Set();
    familyStatus = {};
    // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
    replaceState(page.url.pathname, {});
  }

  async function doSearch(append: boolean) {
    const q = query.trim();
    if (!q) return;
    if (!append) searched = q;
    if (!append) {
      groups = [];
      familyItems = [];
      hits = [];
      searchedIn = [];
      local = [];
      nextCursor = null;
      currentScope = 'all';
      status = '';
      action = null;
      problem = null;
      raw = null;
      requested = false;
      openUrl = null;
      added = new Set();
      familyStatus = {};
    }
    if (!append) {
      // the address says what was searched, to share it or come back to it
      // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
      replaceState(`${page.url.pathname}?q=${encodeURIComponent(q)}`, {});
    }
    loading = true;
    problem = null;
    blocked = null;
    // the sources are searched on the administrator's behalf, and a child has her own form of it: an
    // adult member is not asked for it (the server would refuse, with an error on every search)
    const role = (page.data as { user?: { role?: string } | null } | undefined)?.user?.role;
    let scope: 'all' | 'local' = append ? currentScope : role === 'member' ? 'local' : 'all';
    let cursorParam = append ? nextCursor : null;
    let resp = await apiSearch({
      query: {
        q,
        scope,
        ...(cursorParam ? { cursor: cursorParam } : {})
      },
      throwOnError: false
    });
    if (resp.error !== undefined) {
      if (!append && scope === 'all' && resp.error.status === 403) {
        scope = 'local';
        resp = await apiSearch({
          query: { q, scope: 'local' },
          throwOnError: false
        });
      }
      if (resp.error !== undefined) {
        problem = problemView(resp.error);
        blocked = blockKind(resp.error);
        loading = false;
        return;
      }
    }
    currentScope = scope;
    const data = resp.data as FederatedOut | FamilyOut | SearchOut;
    raw = data;
    if ('searched_in' in data) {
      groups = append ? [...groups, ...data.items] : data.items;
      searchedIn = data.searched_in;
      status = data.state;
      action = data.action;
      requested = data.requested === true;
      nextCursor = data.next_cursor;
    } else if ('local' in data) {
      familyItems = append ? [...familyItems, ...data.items] : data.items;
      // what the server already holds as a waiting request stays « Demandé » after a reload
      familyStatus = {
        ...familyStatus,
        ...Object.fromEntries(data.items.filter((i) => i.requested).map((i) => [i.request_ref, t('search.requested')]))
      };
      if (!append) local = data.local;
      status = data.state;
      nextCursor = data.next_cursor;
    } else {
      hits = data.items;
      // a catalogue with nothing is told as nothing, and a profile that may ask can ask
      status = data.items.length > 0 ? 'results' : 'empty';
      action = 'request';
      requested = 'requested' in data && data.requested === true;
      nextCursor = null;
    }
    loading = false;
  }

  async function requestFreeText() {
    if (requested) return;
    const { data, error } = await createRequest({
      headers: { 'X-CSRF-Token': csrfToken() },
      body: { target_kind: 'free_text', target_value: query.trim() },
      throwOnError: false
    });
    if (error !== undefined) {
      problem = requestProblem(problemView(error));
      return;
    }
    requested = true;
    const url = (data as RequestOut | undefined)?.open_url;
    if (typeof url === 'string' && /^https?:\/\//.test(url)) {
      openUrl = url;
    }
  }

  async function requestFamily(item: FamilyItemOut) {
    const { data, error } = await createRequest({
      headers: { 'X-CSRF-Token': csrfToken() },
      body: { request_ref: item.request_ref },
      throwOnError: false
    });
    if (error !== undefined) {
      problem = requestProblem(problemView(error));
      return;
    }
    familyStatus = { ...familyStatus, [item.request_ref]: t('search.requested') };
    const url = (data as RequestOut | undefined)?.open_url;
    if (typeof url === 'string' && /^https?:\/\//.test(url)) {
      openUrl = url;
    }
  }

  function openAdd(edition: EditionOut, event: Event) {
    const target = event.currentTarget as HTMLElement;
    focusReturn = target;
    openSheet = { edition, sourceName: sourceNameOf(edition.source_key) };
  }

  function closeSheet() {
    openSheet = null;
    focusReturn?.focus();
  }

  function onAdded(outcome: string) {
    if (openSheet && outcome === 'followed') {
      const key = `${openSheet.edition.source_key}:${openSheet.edition.remote_id}`;
      added = new Set([...added, key]);
    }
  }

  // The address asks for a search: when the screen opens on it, and again when the search of the
  // header sends the reader here while this screen is already open (the screen is then not opened
  // anew: without this the field stayed empty and nothing was searched).
  let searched = '';
  $effect(() => {
    const typed = page.url.searchParams.get('q')?.trim() ?? '';
    untrack(() => {
      if (typed && typed !== searched) {
        query = typed;
        void doSearch(false);
      }
    });
  });

  function editionKey(edition: EditionOut): string {
    return `${edition.source_key}:${edition.remote_id}`;
  }
</script>

<svelte:head>
  <title>{t('search.title')}</title>
</svelte:head>

<main class="page">
  <PageHead title={t('search.title')} lede={t(childReader ? 'search.lede_child' : 'search.lede')} />

  <div class="query">
    <div class="query__bar">
      <SearchBar bind:value={query} label={t('search.query_label')} size="lg" shortcut onsearch={() => void doSearch(false)} />
    </div>
    <Button variant="primary" size="lg" icon="search" onclick={() => void doSearch(false)}>{t('search.submit')}</Button>
  </div>

  {#if loading}
    <p class="searching" role="status"><Spinner size="sm" /> {t('search.searching')}</p>
  {/if}

  {#if problem}
    <div class="section"><ProblemAlert {problem} kind={blocked} level={2} /></div>
  {/if}

  {#snippet heldBooks()}
    {#if held.length > 0}
      <section class="held" aria-labelledby="held-title">
        <h2 id="held-title" class="local-title">{t('search.local_title')}</h2>
        <Shelf label={t('search.local_title')}>
          {#each held as hit (hit.work_id)}
            <div role="listitem" data-testid="local-result">
              <SeriesCard
                title={hit.title}
                seed={hit.work_id}
                author={hit.author ?? null}
                src={thumb(hit.cover_hash)}
                kind={coverKind(hit.kind)}
                href={`/oeuvre/${hit.work_id}`}
              />
            </div>
          {/each}
        </Shelf>
      </section>
    {/if}
  {/snippet}

  <div class="results" data-testid="search-results" aria-busy={loading}>
    {#if loading && groups.length === 0 && familyItems.length === 0 && hits.length === 0}
      <div class="skeleton-rows">
        <Skeleton /><Skeleton /><Skeleton short />
      </div>
    {/if}

    {#if partial}
      <Alert tone="warning" title={t('search.partial')}>
        <p>{t('search.partial_body')}</p>
      </Alert>
    {/if}

    {#if isFamilyView}
      {#each familyItems as item (item.request_ref)}
        <article class="entry" data-testid="family-result">
          <p class="entry__title">{item.title}</p>
          <!-- the button stays (and keeps the focus) and says « Demandé »: never offered twice -->
          <Button size="sm" disabled={!!familyStatus[item.request_ref]} onclick={() => requestFamily(item)}>
            {familyStatus[item.request_ref] ? t('search.requested_short') : t('search.request')}
          </Button>
          {#if familyStatus[item.request_ref]}
            <p class="done" role="status"><Icon name="check" size="sm" /> {familyStatus[item.request_ref]}</p>
          {/if}
        </article>
      {/each}
      {@render heldBooks()}
    {:else if isAdminView}
      {#each groups as group (group.group_id)}
        <section class="group" data-testid="search-result">
          <h2 class="group__title">{group.title}</h2>
          <ul class="entries">
            {#each group.editions as edition (edition.source_key + edition.remote_id)}
              <li class="edition">
                <span class="edition__source">
                  <span class="edition__title">{edition.title}</span>
                  <span class="edition__via">{t('search.via', { source: sourceNameOf(edition.source_key) })}</span>
                </span>
                <span class="edition__format"><Badge>{formatLabel(edition.format)}</Badge></span>
                {#if edition.followed || added.has(editionKey(edition))}
                  <span class="edition__done"><Badge tone="success">{t(edition.followed ? 'search.followed' : 'search.added')}</Badge></span>
                {:else}
                  <Button
                    size="sm"
                    icon="plus"
                    aria-label={`${t('search.add')} — ${edition.title} (${sourceNameOf(edition.source_key)})`}
                    onclick={(e: Event) => openAdd(edition, e)}
                  >
                    {t('search.add')}
                  </Button>
                {/if}
              </li>
            {/each}
          </ul>
        </section>
      {/each}
      <SearchedIn sources={searchedIn} />
    {:else}
      {@render heldBooks()}
    {/if}

    {#if status === 'empty' && groups.length === 0 && !isFamilyView}
      {#if requested}
        <!-- above the empty state, where the eye already is: not under the fold -->
        <Alert tone="success" title={t('search.requested')} live="polite">
          {t('search.requested_body')}
          <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
          <a href={placeHref('requests')}>{t('search.requested_link')}</a>
        </Alert>
      {/if}
      <EmptyState variant="filtered" title={t('search.empty')} query={query} onclear={clear}>
        {#snippet actions()}
          {#if action === 'request'}
            <Button variant="primary" disabled={requested} onclick={requestFreeText}>
              {requested ? t('search.requested_short') : t('search.request')}
            </Button>
          {/if}
          {#if openUrl}
            <Button href={openUrl} rel="noopener noreferrer" target="_blank" iconEnd="external">{t('search.open_kavita')}</Button>
          {/if}
        {/snippet}
      </EmptyState>
    {/if}

    {#if status === 'empty' && isFamilyView && familyItems.length === 0 && local.length === 0}
      <!-- a child cannot ask for a title that is not one of her results: she is told who can -->
      <EmptyState variant="filtered" title={t('search.empty_child', { query })} onclear={clear}>
        {t('search.ask_a_parent')}
      </EmptyState>
    {/if}

    {#if status === 'unavailable'}
      <Alert tone="warning" title={t('search.unavailable')} />
    {/if}

    {#if status === 'no_sources'}
      <EmptyState title={t('search.no_sources')}>
        <p>{t('search.no_sources_body')}</p>
        {#snippet actions()}<Button href="/sources/ajouter" variant="primary">{t('search.open_settings')}</Button>{/snippet}
      </EmptyState>
    {/if}

    {#if nextCursor}
      <div class="more">
        <Button {loading} onclick={() => doSearch(true)}>{t('search.more')}</Button>
      </div>
    {/if}
  </div>

  {#if openSheet}
    <AddSheet
      edition={openSheet.edition}
      sourceName={openSheet.sourceName}
      onclose={closeSheet}
      onadded={onAdded}
    />
  {/if}
</main>

<style>
  .query {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
    margin-bottom: var(--space-6);
  }
  .query__bar {
    flex: 1 1 18rem;
    min-width: 0;
  }
  .searching {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    margin: 0 0 var(--space-4);
    color: var(--color-muted);
  }
  .results {
    display: grid;
    gap: var(--space-6);
  }
  .skeleton-rows {
    display: grid;
    gap: var(--space-3);
    max-width: 28rem;
  }
  .group__title {
    margin: 0 0 var(--space-3);
    font-size: var(--step-2);
    overflow-wrap: anywhere;
  }
  .edition {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    padding: var(--space-3) 0;
  }
  .edition__source {
    display: grid;
    flex: 1 1 10rem;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .edition__title {
    font-weight: 600;
  }
  .edition__via {
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  .edition > :global(.btn) {
    margin-left: auto;
  }
  .entry {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding: var(--space-3) 0;
    overflow-wrap: anywhere;
  }
  article.entry {
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .entry__title {
    flex: 1 1 12rem;
    min-width: 0;
    margin: 0;
    font-weight: 600;
  }
  .held {
    display: grid;
    gap: var(--space-4);
  }
  .local-title {
    margin: 0;
    font-size: var(--step-1);
  }
  .done {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    margin: 0;
    color: var(--color-ok);
    font-weight: 500;
  }
  .more {
    display: flex;
    justify-content: center;
  }
</style>
