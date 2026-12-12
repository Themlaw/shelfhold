<script lang="ts">
  // Saved selections (EF-BIB-017): a stored query, evaluated by the server each time it is read, in
  // the scope of this profile. The screen draws what the server answers (the covers and the count
  // are already hers: nothing hidden is in them) and writes a query of the closed grammar only:
  // choices and short words, never an expression. A selection is private to the profile.
  import { onMount } from 'svelte';
  import {
    createSelection,
    deleteSelection,
    listSelections,
    readSelection
  } from '#lib/api/index.ts';
  import type { SelectionDetailOut, SelectionOut } from '#lib/api/types.gen.ts';
  import CoverGrid, { type CoverItem } from '#lib/components/CoverGrid.svelte';
  import { t, tFor } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { blockKind, type BlockKind } from '#lib/ui/molecules/ProblemAlert.svelte';
  import Shelf from '#lib/ui/organisms/Shelf.svelte';

  const STATES = ['unread', 'in_progress', 'read'] as const;

  // a child reads « Mes recherches gardées », in her words; the same selections, the same server
  let { data }: { data?: { user?: { role?: string } | null } } = $props();
  const child = $derived(data?.user?.role === 'child');

  let items = $state<SelectionOut[]>([]);
  let loaded = $state(false);
  let problem = $state<ProblemView | null>(null);
  let blocked = $state<BlockKind | null>(null);
  let opening = $state(false);
  let actionProblem = $state<ProblemView | null>(null);
  let busy = $state(false);
  let opened = $state<SelectionDetailOut | null>(null);
  let name = $state('');
  let states = $state<string[]>([]);
  let kinds = $state('');
  let langs = $state('');
  let days = $state<string | number | null>('');

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const words = (raw: string): string[] =>
    raw
      .split(/[\s,]+/)
      .map((w) => w.trim())
      .filter((w) => w !== '');
  const covers = $derived<CoverItem[]>(
    (opened?.items ?? []).map((w) => ({
      id: w.work_id,
      title: w.title,
      coverHash: w.cover_hash ?? null,
      href: null
    }))
  );

  async function load(): Promise<void> {
    const { data, error } = await listSelections();
    if (error !== undefined || !data) {
      problem = problemView(error);
      blocked = blockKind(error);
    } else {
      problem = null;
      blocked = null;
      items = data.items;
    }
    loaded = true;
  }

  async function open(id: string): Promise<void> {
    actionProblem = null;
    opening = true;
    try {
      const { data, error } = await readSelection({ path: { selection_id: id } });
      if (error !== undefined || !data) {
        actionProblem = problemView(error);
        opened = null;
      } else opened = data;
    } finally {
      opening = false;
    }
  }

  function toggleState(state: string, on: boolean): void {
    states = on ? [...states, state] : states.filter((s) => s !== state);
  }

  async function create(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    actionProblem = null;
    const query: Record<string, unknown> = {};
    if (states.length) query.reading_state = states;
    if (words(kinds).length) query.kind = words(kinds);
    if (words(langs).length) query.lang = words(langs);
    if (String(days ?? '').trim() !== '') query.added_within_days = Number(days);
    try {
      const { error } = await createSelection({ headers: headers(), body: { name, query } });
      if (error !== undefined) actionProblem = problemView(error);
      else {
        name = '';
        states = [];
        kinds = langs = days = '';
        await load();
      }
    } finally {
      busy = false;
    }
  }

  async function remove(id: string): Promise<void> {
    busy = true;
    actionProblem = null;
    try {
      const { error } = await deleteSelection({ headers: headers(), path: { selection_id: id } });
      if (error !== undefined) actionProblem = problemView(error);
      else {
        if (opened?.id === id) opened = null;
        await load();
      }
    } finally {
      busy = false;
    }
  }

  /** A group of sibling series the server proposes (L93): a label and the Works it gathers. */
  type Sibling = { work_id: string; title: string };
  type Group = { label: string; series: Sibling[] };
  let groups = $state<Group[]>([]);

  async function suggest(): Promise<void> {
    const answer = await fetch('/api/v1/selections/suggestions', { credentials: 'same-origin' });
    if (!answer.ok) return; // no proposal is no problem: the screen simply shows none
    const body = (await answer.json()) as { groups?: Group[] };
    groups = Array.isArray(body.groups) ? body.groups : [];
  }

  /** « Regrouper ces N séries » : one selection on the Works of the group, and no merge of them. */
  async function group(label: string, series: Sibling[]): Promise<void> {
    busy = true;
    actionProblem = null;
    // the query of a selection is the closed structure of the server: a list of Works, nothing else
    const query: Record<string, unknown> = { work: series.map((member) => member.work_id) };
    try {
      const { error } = await createSelection({ headers: headers(), body: { name: label, query } });
      if (error !== undefined) actionProblem = problemView(error);
      else {
        await load();
        await suggest(); // the group is a selection now: it is no longer proposed
      }
    } finally {
      busy = false;
    }
  }

  onMount(() => {
    void load();
    void suggest();
  });
</script>

<svelte:head>
  <title>{tFor(child, 'selections.title')}</title>
</svelte:head>

<main class="page">
  <div class="page-head">
    <div class="page-head__text">
      <h1 class="page-title">{tFor(child, 'selections.title')}</h1>
      <p class="lede">{tFor(child, 'selections.intro')}</p>
    </div>
    <div class="page-head__actions">
      <Button href="/bibliotheque" variant="ghost" icon="left">{t('selections.back')}</Button>
    </div>
  </div>

  {#if groups.length > 0}
    <section class="section" aria-labelledby="siblings-title">
      <div class="section-head">
        <h2 id="siblings-title">{t('selections.suggestions_title')}</h2>
      </div>
      <p class="lede">{t('selections.suggestions_lede')}</p>
      <ul class="entries" role="list">
        {#each groups as sibling (sibling.label)}
          <li class="entry">
            <div class="entry__name">
              <span>{sibling.label}</span>
              <span class="folio">{sibling.series.length}</span>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onclick={() => group(sibling.label, sibling.series)}
            >{t('selections.suggest', { count: sibling.series.length })}</Button>
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  <section class="section" aria-labelledby="mine-title">
    <div class="section-head">
      <h2 id="mine-title">{tFor(child, 'selections.mine')}</h2>
      {#if loaded && !problem && items.length > 0}<span class="folio">{items.length}</span>{/if}
    </div>
    {#if !loaded}
      <div aria-busy="true">
        <p class="visually-hidden" role="status">{tFor(child, 'selections.loading')}</p>
        <div class="skeleton-rows"><Skeleton /><Skeleton /><Skeleton short /></div>
      </div>
    {:else if problem}
      <ProblemAlert {problem} kind={blocked} onretry={load} />
    {:else if items.length === 0}
      <EmptyState title={tFor(child, 'selections.empty')} headingLevel={3} art={false} />
    {:else}
      <ul class="entries" role="list">
        {#each items as item (item.id)}
          <li class="entry">
            <div class="entry__name">
              <Button variant="ghost" aria-current={opened?.id === item.id ? 'true' : undefined} onclick={() => open(item.id)}>{item.name}</Button>
              {#if !item.valid}<Badge tone="warning">{tFor(child, 'selections.invalid')}</Badge>{/if}
            </div>
            <Button variant="danger-ghost" size="sm" icon="trash" disabled={busy} onclick={() => remove(item.id)}>
              {t('selections.delete', { name: item.name })}
            </Button>
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  {#if actionProblem}
    <div class="section"><ProblemAlert problem={actionProblem} /></div>
  {/if}

  {#if opening}
    <div class="section" aria-busy="true">
      <Shelf label={tFor(child, 'selections.loading')} busy>
        {#each { length: 6 }, index (index)}
          <div role="listitem"><Skeleton shape="cover" /></div>
        {/each}
      </Shelf>
    </div>
  {:else if opened}
    <section class="section" aria-labelledby="opened-title">
      <div class="section-head">
        <h2 id="opened-title">{opened.name}</h2>
        <p class="folio" role="status">
          {t('selections.total', { count: opened.total })}{opened.capped ? ' +' : ''}
        </p>
      </div>
      {#if opened.items.length === 0}
        <EmptyState variant="filtered" title={tFor(child, 'selections.nothing')} headingLevel={3} />
      {:else}
        <CoverGrid items={covers} label={t('library.covers')} />
      {/if}
    </section>
  {/if}

  <section class="section" aria-labelledby="new-title">
    <form class="panel form" onsubmit={create}>
      <h2 id="new-title">{tFor(child, 'selections.new')}</h2>
      <Field label={t('selections.name')}>
        {#snippet children(control)}
          <Input {...control} bind:value={name} required maxlength={200} />
        {/snippet}
      </Field>
      <fieldset class="states">
        <legend>{t('selections.state')}</legend>
        {#each STATES as state (state)}
          <Checkbox
            label={t(`selections.state.${state}`)}
            checked={states.includes(state)}
            onchange={(event) => toggleState(state, event.currentTarget.checked)}
          />
        {/each}
      </fieldset>
      <Field label={tFor(child, 'selections.kind')}>
        {#snippet children(control)}
          <Input {...control} bind:value={kinds} />
        {/snippet}
      </Field>
      <Field label={t('selections.lang')}>
        {#snippet children(control)}
          <Input {...control} bind:value={langs} />
        {/snippet}
      </Field>
      <Field label={tFor(child, 'selections.days')}>
        {#snippet children(control)}
          <Input {...control} type="number" min={1} max={3650} width="short" bind:value={days} />
        {/snippet}
      </Field>
      <div class="btn-row">
        <Button type="submit" variant="primary" loading={busy}>{tFor(child, 'selections.create')}</Button>
      </div>
    </form>
  </section>
</main>

<style>
  .skeleton-rows {
    display: grid;
    gap: var(--space-3);
    max-width: 24rem;
  }
  .entry {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding: var(--space-2) 0;
  }
  .entry__name {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .entry__name :global(a),
  .entry__name :global(button) {
    text-align: left;
  }
  .form {
    display: grid;
    gap: var(--space-5);
    max-width: 36rem;
  }
  .form h2 {
    margin: 0;
  }
  .form :global(.field + .field) {
    margin-top: 0;
  }
  .states {
    display: grid;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    border: 0;
    min-width: 0;
  }
  .states legend {
    padding: 0;
    margin-bottom: var(--space-2);
    font-weight: 700;
  }
</style>
