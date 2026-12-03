<script lang="ts">
  // The sheet of a book for whoever is signed in (EF-USR-015, EF-UX-006): cover, title, authors,
  // type, summary, the volumes with where the reader stands, and « Lire » on what can be read.
  // The server says what this profile may see and open (the same filter as the library: a book
  // above a child's ceiling is not here, exactly as one that does not exist); the screen shows
  // nothing it was not given. The administrator keeps a door to the administration sheet.
  import { page } from '$app/state';
  import { editionSheet, editionUnits, me as loadMe, readerEditionProgress, workSheet } from '#lib/api/index.ts';
  import type { EditionProgressOut, SheetOut, WorkSheetOut } from '#lib/api/types.gen.ts';
  import FollowControl from '#lib/components/FollowControl.svelte';
  import ShelfPicker from '#lib/components/ShelfPicker.svelte';
  import WorkMarks from '#lib/components/WorkMarks.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import { coverKind } from '#lib/ui/atoms/cover.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Cover from '#lib/ui/atoms/Cover.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import Chapters from '../../serie/[id]/Chapters.svelte';
  import ReadButton from '../../serie/[id]/ReadButton.svelte';

  let sheet = $state<WorkSheetOut | null>(null);
  let problem = $state<ProblemView | null>(null);
  let role = $state<string | null>(null);
  let progress = $state<EditionProgressOut | null>(null); // the chapter under way, when there is one
  let next = $state<{ unit_id: string; number: string } | null>(null); // the chapter after the last one read
  let readScope = $state<'full' | 'excerpt' | null>(null);
  let settled = $state(false);
  let followSheet = $state<SheetOut | null>(null); // the administrator's view of what follows this book
  let unitCount = $state<number | null>(null); // how many chapters the book has, once the list is read
  let ticket = 0;

  const workId = $derived(page.params.id ?? '');
  const child = $derived(role === 'child');
  const admin = $derived(role === 'admin');
  // nothing to open: no unit to read, or the server answered that its copy cannot be read here
  const unreadable = $derived(sheet !== null && (!sheet.read_unit_id || (settled && !readScope)));

  async function load(id: string): Promise<void> {
    const mine = ++ticket;
    sheet = null;
    problem = null;
    progress = null;
    next = null;
    unitCount = null;
    const [got, mineRole] = await Promise.all([
      workSheet({ path: { work_id: id } }),
      loadMe().catch(() => ({ data: undefined }))
    ]);
    if (mine !== ticket) return; // another book was asked for meanwhile
    role = mineRole.data?.role ?? null;
    if (got.error !== undefined || !got.data) {
      problem = problemView(got.error);
      return;
    }
    sheet = got.data;
    void loadProgress(got.data.edition_id, mine);
    await loadFollow();
  }

  /** Where this profile stands in the book: her own reading only, asked of the edition the sheet is of. */
  async function loadProgress(editionId: string | null | undefined, mine: number): Promise<void> {
    if (!editionId) return;
    try {
      const { data } = await readerEditionProgress({ path: { edition_id: editionId } });
      if (mine !== ticket) return;
      progress = data?.progress?.state === 'in_progress' ? data.progress : null;
      // the last chapter touched is finished: « Continuer » goes to the first one not read yet
      if (data?.progress?.state === 'read') {
        const { data: units } = await editionUnits({ path: { edition_id: editionId }, query: { limit: 50, offset: 0 } });
        const following = units?.items.find((unit) => unit.track === 'main' && unit.readable && unit.read_state !== 'read');
        if (mine === ticket && following) next = { unit_id: following.id, number: following.number };
      }
    } catch {
      /* « Reprendre » is a help: the book stays readable without it */
    }
  }

  /** Who follows this book is the administrator's to see; the others are not asked. */
  async function loadFollow(): Promise<void> {
    followSheet = null;
    if (role !== 'admin' || !sheet?.edition_id) return;
    try {
      const { data } = await editionSheet({ path: { edition_id: sheet.edition_id } });
      followSheet = data ?? null;
    } catch {
      followSheet = null; // the follow section is a help: the book stays readable without it
    }
  }

  /** After a filing: the sheet read again in place, so the shelf section stays where it is. */
  async function refreshShelf(): Promise<void> {
    if (!sheet?.edition_id) return;
    try {
      const { data } = await editionSheet({ path: { edition_id: sheet.edition_id } });
      if (data) followSheet = data;
    } catch {
      /* the filing is done; the shelf shown is read again at the next visit */
    }
  }

  $effect(() => {
    void load(workId);
  });
</script>

<svelte:head>
  <title>{sheet ? `${sheet.title} · ${t('work.title')}` : t('work.title')}</title>
</svelte:head>

<main class="page work">
  {#if problem}
    <div class="running-head"><span>{t('work.title')}</span></div>
    <h1 class="visually-hidden">{t('work.title')}</h1>
    <ProblemAlert {problem} kind={refusalOf(problem)} />
  {:else if !sheet}
    <div class="running-head"><span>{t('work.title')}</span></div>
    <h1 class="visually-hidden">{t('work.title')}</h1>
    <div class="page-head" role="status" aria-busy="true">
      <span class="visually-hidden">{t('work.loading')}</span>
      <div class="work__cover"><Skeleton shape="cover" /></div>
      <div class="page-head__text work__skeleton">
        <Skeleton />
        <Skeleton short />
        <Skeleton shape="block" />
      </div>
    </div>
  {:else}
    <div class="running-head">
      <nav aria-label={t('work.title')}>
        <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
        <a href="/bibliotheque">{t('nav.library')}</a><span class="crumb-sep" aria-hidden="true">›</span><span
          aria-current="page">{sheet.title}</span
        >
      </nav>
    </div>
    <div class="page-head work__head">
      <div class="work__cover">
        <Cover
          title={sheet.title}
          seed={sheet.work_id}
          author={sheet.authors[0] ?? null}
          src={sheet.cover_hash ? `/api/v1/thumbnails/${sheet.cover_hash}/320` : null}
          kind={coverKind(sheet.kind)}
          size="fill"
        />
      </div>
      <div class="page-head__text">
        <h1 class="page-title page-title--work work__title">{sheet.title}</h1>
        {#if sheet.authors.length > 0}
          <p class="work__by"><span class="visually-hidden">{t('sheet.authors')} : </span>{sheet.authors.join(', ')}</p>
        {/if}
        <p class="work__meta"><Badge>{t(`library.kind_${coverKind(sheet.kind)}` as MessageKey)}</Badge></p>
        <div class="btn-row work__actions">
          <ReadButton unitId={sheet.read_unit_id} from={sheet.work_id} progress={progress ?? undefined} {next} single={coverKind(sheet.kind) === 'book' && unitCount !== null && unitCount <= 1} bind:scope={readScope} bind:settled />
          {#if admin && sheet.edition_id}
            <Button href="/serie/{sheet.edition_id}" variant="secondary" size="lg" icon="gear">{t('work.admin_sheet')}</Button>
          {/if}
        </div>
        {#if unreadable}
          {@const adminSheet = sheet.edition_id}
          <div class="work__empty">
            {#if admin}
              <Alert tone="warning" title={t('work.unreadable')} live="polite">
                {t('work.unreadable_admin')}
                {#snippet actions()}
                  {#if adminSheet}
                    <Button href="/serie/{adminSheet}" size="sm" icon="gear">{t('work.unreadable_admin_action')}</Button>
                  {/if}
                {/snippet}
              </Alert>
            {:else}
              <Alert tone="warning" title={child ? t('work.unreadable_child') : t('work.unreadable')} live="polite">
                {#if !child}{t('work.unreadable_hint')}{/if}
              </Alert>
            {/if}
          </div>
        {/if}
        {#if sheet.summary}<p class="work__summary">{sheet.summary}</p>{/if}
      </div>
    </div>
    <WorkMarks workId={sheet.work_id} {child} single={coverKind(sheet.kind) === 'book' && unitCount !== null && unitCount <= 1} />
    {#if followSheet}
      <FollowControl bindings={followSheet.bindings} followed={followSheet.followed} onchanged={loadFollow} />
    {/if}
    {#if admin && followSheet}
      <ShelfPicker
        editionId={followSheet.edition_id}
        shelfId={followSheet.shelf_id}
        shelfName={followSheet.shelf_name}
        onchanged={refreshShelf}
      />
    {/if}
    {#if sheet.edition_id}
      <Chapters editionId={sheet.edition_id} workId={sheet.work_id} linked={!unreadable} single={coverKind(sheet.kind) === 'book'} bind:count={unitCount} series={sheet.title} />
    {/if}
  {/if}
</main>

<style>
  .work__head,
  .work__skeleton {
    align-items: start;
  }
  .work__cover {
    flex: 0 0 auto;
    width: min(100%, 14rem);
  }
  /* a short window (200 % zoom): a smaller cover, so that "Lire" shows without scrolling */
  @media (max-height: 30rem) {
    .work__cover {
      width: min(100%, 6rem);
    }
  }
  .work__title {
    overflow-wrap: anywhere;
  }
  .work__actions {
    margin-top: var(--space-5);
  }
  /* the way back is a link on its own: a 44 px target (ENF-A11Y-004) */
  .running-head a {
    display: inline-flex;
    align-items: center;
    min-block-size: var(--target);
    min-inline-size: var(--target);
  }
  .crumb-sep {
    margin-inline: var(--space-2);
  }
  .work__by {
    margin: var(--space-2) 0 0;
    font: italic var(--step-1) / 1.3 var(--font-text);
    color: var(--color-muted);
  }
  .work__meta {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    margin: var(--space-3) 0 0;
  }
  .work__summary {
    max-width: var(--measure);
    margin: var(--space-4) 0 0;
  }
  .work__empty {
    max-width: var(--measure);
    margin-top: var(--space-4);
  }
  .work__skeleton {
    display: grid;
    gap: var(--space-3);
  }
</style>
