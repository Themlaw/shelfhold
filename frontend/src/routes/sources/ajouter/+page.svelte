<script lang="ts">
  // "Add a source": the Suwayomi that downloads the series (the form, with the Docker address
  // proposed), and the free libraries as explained switches, with the family search (D13). A free
  // library is switched on at the server, not from this screen: the screen says which ones are on,
  // lets the admin say which may be searched by the family, and says that the others are not
  // available yet (in words: never the name of a setting).
  import { goto } from '$app/navigation';
  import { onMount } from 'svelte';
  import { listSources, markFamily } from '#lib/admin/api.ts';
  import { LIBRARIES, sourceName, type SourceRow } from '#lib/admin/sources.ts';
  import SuwayomiForm from '#lib/components/SuwayomiForm.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  let sources = $state<SourceRow[] | null>(null);
  let problem = $state<ProblemView | null>(null);
  let signedOut = $state(false);
  let familyProblem = $state<ProblemView | null>(null);

  async function load(): Promise<void> {
    try {
      sources = (await listSources()).items;
    } catch (error) {
      problem = problemView(error);
    }
  }
  onMount(load);

  const rowOf = (key: string) => sources?.find((s) => s.key === key);
  const familyKeys = $derived((sources ?? []).filter((s) => s.family).map((s) => s.key));

  async function toggleFamily(key: string, on: boolean): Promise<void> {
    const next = on ? [...new Set([...familyKeys, key])] : familyKeys.filter((k) => k !== key);
    familyProblem = null;
    try {
      await markFamily(next);
      await load();
    } catch (error) {
      familyProblem = problemView(error);
    }
  }

  // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
  const openSheet = () => goto('/sources/suwayomi');
</script>

<svelte:head>
  <title>{t('source_add.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('source_add.title')}
    crumbs={[{ label: t('sources_page.title'), href: '/sources' }, { label: t('source_add.title') }]}
    lede={t('source_add.lede')}
  />
  {#if problem}
    <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
  {/if}
  {#if signedOut}
    <Alert tone="warning" title={t('source_add.signed_out')} />
  {/if}

  <section aria-labelledby="suwayomi-h">
    <h2 id="suwayomi-h">{t('source_add.suwayomi.title')}</h2>
    <p>{t('source_add.suwayomi.lede')}</p>
    {#if rowOf('suwayomi')}
      <Alert tone="info" title={t('source_add.suwayomi.already')}>
        <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
        <a href="/sources/suwayomi">{t('source_add.suwayomi.open_sheet')}</a>
      </Alert>
    {:else}
      <SuwayomiForm ondone={openSheet} onsignedout={() => (signedOut = true)} />
    {/if}
  </section>

  <section aria-labelledby="libraries-h">
    <h2 id="libraries-h">{t('source_add.libraries.title')}</h2>
    <p>{t('source_add.libraries.lede')}</p>
    {#if familyProblem}<ProblemAlert problem={familyProblem} />{/if}
    {#if sources === null && !problem}
      <Skeleton /><Skeleton short />
    {:else}
      <ul class="libraries">
        {#each LIBRARIES as key (key)}
          {@const row = rowOf(key)}
          <li class="library">
            <div>
              <h3>{sourceName(key)}</h3>
              <p>{t(`source_add.libraries.about.${key}` as MessageKey)}</p>
              <p class="hint">
                {#if row?.active}
                  {t('source_add.libraries.is_on')}
                {:else}
                  {t('source_add.libraries.how_to_on')}
                {/if}
              </p>
            </div>
            {#if row?.active}
              <Switch
                checked={row.family}
                label={t('source_add.libraries.family', { name: sourceName(key) })}
                onchange={(event) => toggleFamily(key, event.currentTarget.checked)}
              />
            {/if}
          </li>
        {/each}
      </ul>
      <p class="hint">{t('source_add.libraries.family_help')}</p>
    {/if}
  </section>
</main>

<style>
  .page {
    display: grid;
    gap: var(--space-6);
  }
  section {
    display: grid;
    gap: var(--space-3);
  }
  .libraries {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .library {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: var(--space-3);
    padding: var(--space-4) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .library h3,
  .library p {
    margin: 0;
  }
</style>
