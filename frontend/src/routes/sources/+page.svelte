<script lang="ts">
  // "Sources" (EF-SRC-014): every source Shelfhold knows, with its state and the way into its sheet,
  // not only the ones that are unwell. An instance with no source says so and offers to add one;
  // « Toutes les sources répondent » is said only when there is at least one and none is unwell.
  // The server is the gate (the list is the administrator's): a refusal is shown, never an empty
  // list.
  import { onMount } from 'svelte';
  import { listSources } from '#lib/admin/api.ts';
  import { sourceName, stateLabel, stateSentence, stateTone, type SourceRow } from '#lib/admin/sources.ts';
  import { t } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  let sources = $state<SourceRow[] | null>(null);
  let problem = $state<ProblemView | null>(null);

  async function load(): Promise<void> {
    problem = null;
    try {
      sources = (await listSources()).items;
    } catch (error) {
      problem = problemView(error);
    }
  }
  onMount(load);

  const unwell = $derived((sources ?? []).filter((s) => s.state === 'degraded' || s.state === 'paused'));
</script>

<svelte:head>
  <title>{t('sources_page.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('sources_page.title')}
    crumbs={[{ label: t('health_page.crumb'), href: '/reglages' }, { label: t('sources_page.title') }]}
    lede={sources && sources.length > 0 ? t('sources_page.lede_all') : undefined}
  >
    {#snippet actions()}
      {#if sources}
        <Button href="/sources/ajouter" variant="primary" icon="plus">{t('sources_page.add')}</Button>
      {/if}
    {/snippet}
  </PageHead>
  {#if problem}
    <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
  {:else if sources === null}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('sources_page.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else if sources.length === 0}
    <EmptyState title={t('sources_page.empty')}>
      {t('sources_page.empty_help')}
      {#snippet actions()}
        <Button href="/sources/ajouter" variant="primary" icon="plus">{t('sources_page.add')}</Button>
      {/snippet}
    </EmptyState>
  {:else}
    {#if unwell.length === 0}
      <Alert tone="success" title={t('sources_page.none')} live="polite">
        <p>{t('sources_page.none_help')}</p>
      </Alert>
    {:else}
      <Alert tone="warning" title={t('sources_page.unwell', { count: unwell.length })} live="polite" />
    {/if}
    <ul class="sources">
      {#each sources as source (source.key)}
        <li class="source">
          <div class="source__head">
            <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
            <a class="source__name" href={`/sources/${encodeURIComponent(source.key)}`}>{sourceName(source.key)}</a>
            <Badge tone={stateTone(source.state)}>{stateLabel(source.state)}</Badge>
            {#if source.family}<Badge tone="neutral" icon="shield">{t('sources.family_on')}</Badge>{/if}
          </div>
          <p class="source__say">{stateSentence(source)}</p>
          {#if source.base_url}<p class="source__url"><code>{source.base_url}</code></p>{/if}
          <div class="source__way">
            <Button href={`/sources/${encodeURIComponent(source.key)}`} size="sm">{t('sources_page.open')}</Button>
          </div>
        </li>
      {/each}
    </ul>
  {/if}
</main>

<style>
  .page {
    display: grid;
    gap: var(--space-5);
  }
  .sources {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .source {
    padding: var(--space-4) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
    display: grid;
    gap: var(--space-2);
  }
  .source__head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }
  .source__name {
    font-weight: 600;
    font-size: var(--step-1);
    overflow-wrap: anywhere;
  }
  .source__say,
  .source__url {
    margin: 0;
  }
  .source__url code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
    overflow-wrap: anywhere;
  }
</style>
