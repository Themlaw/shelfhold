<script lang="ts">
  // "Sources": the kinds of source Shelfhold knows in advance (Suwayomi, OPDS, and any other the
  // server names), each one inactive until the instance holds an active one of it. Nothing is
  // added from here: a kind is opened with « Voir la source », and it is its own page that holds
  // its settings (Suwayomi) or its list (OPDS, with the free libraries and one's own catalogues).
  // The server is the gate (the list is the administrator's): a refusal is shown, never an empty
  // list.
  import { onMount } from 'svelte';
  import { listSources } from '#lib/admin/api.ts';
  import { sourceName, sourceTypes, stateLabel, stateTone, type SourceRow, type SourceType } from '#lib/admin/sources.ts';
  import { hasMessage, t, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  let rows = $state<SourceRow[] | null>(null);
  let problem = $state<ProblemView | null>(null);

  async function load(): Promise<void> {
    problem = null;
    try {
      rows = (await listSources()).items;
    } catch (error) {
      problem = problemView(error);
    }
  }
  onMount(load);

  const types = $derived(rows ? sourceTypes(rows) : []);
  const unwell = $derived(types.filter((type) => type.state === 'degraded' || type.state === 'paused'));

  const stateWord = (type: SourceType): string =>
    type.state === 'inactive' ? t('sources_page.state.inactive') : stateLabel(type.state);
  const tone = (type: SourceType) => (type.state === 'inactive' ? 'neutral' : stateTone(type.state));

  /** The sentence of a kind: what it is, and where it stands. */
  function sentence(type: SourceType): string {
    const own = `sources_page.type.${type.key}`;
    const about = hasMessage(own) ? t(own as MessageKey) : t('sources_page.type.other');
    if (type.key === 'opds')
      return `${about} ${t('sources_page.type.opds_count', { count: type.on })}`;
    return about;
  }
</script>

<svelte:head>
  <title>{t('sources_page.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('sources_page.title')}
    crumbs={[{ label: t('health_page.crumb'), href: '/reglages' }, { label: t('sources_page.title') }]}
    lede={rows ? t('sources_page.lede_types') : undefined}
  />
  {#if problem}
    <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
  {:else if rows === null}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('sources_page.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else}
    {#if unwell.length > 0}
      <Alert tone="warning" title={t('sources_page.unwell', { count: unwell.length })} live="polite" />
    {/if}
    <ul class="sources">
      {#each types as type (type.key)}
        <li class="source" data-source={type.key} data-state={type.state}>
          <div class="source__head">
            <h2 class="source__name">{sourceName(type.key)}</h2>
            <Badge tone={tone(type)}>{stateWord(type)}</Badge>
          </div>
          <p class="source__say">{sentence(type)}</p>
          <div class="source__way">
            <Button href={type.href} size="sm" aria-label={t('sources_page.open_named', { name: sourceName(type.key) })}>
              {t('sources_page.open')}
            </Button>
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
    margin: 0;
    font-weight: 600;
    font-size: var(--step-1);
    overflow-wrap: anywhere;
  }
  .source__say {
    margin: 0;
    max-width: var(--measure);
  }
</style>
