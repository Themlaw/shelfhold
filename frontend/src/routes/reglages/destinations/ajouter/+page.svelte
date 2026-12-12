<script lang="ts">
  // "Add a reader": « Avec quoi lisez-vous ? ». Kavita, Komga, Calibre-Web Automated, Kobo, a simple
  // folder, or none (the built-in reader and the OPDS feed need nothing added). The server is the
  // gate: a Komga key and a folder map are reserved actions (a fresh password may be asked, and
  // the same call is sent again); the keys typed here live in memory for the time of the request.
  // While the first-run journey is underway (the reader step still waits), the « Sommaire » of the
  // journey stands in the margin as on the getting-started page, so the person knows where they
  // are and how to come back; once the journey is over, the screen is a settings page like the
  // others, without the frame.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { gettingStarted } from '#lib/api/index.ts';
  import type { GettingStartedOut } from '#lib/api/types.gen.ts';
  import { READER_KINDS, type ReaderKind } from '#lib/admin/readers.ts';
  import KavitaConnect from '#lib/components/KavitaConnect.svelte';
  import ReaderForm from '#lib/components/ReaderForm.svelte';
  import { journeyCount, journeySteps } from '#lib/gettingStarted.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import JourneySummary from '#lib/ui/organisms/JourneySummary.svelte';

  const asked = page.url.searchParams.get('kind');
  let kind = $state<ReaderKind | null>(
    asked && (READER_KINDS as readonly string[]).includes(asked) ? (asked as ReaderKind) : null
  );
  let signedOut = $state(false);
  let journey = $state<GettingStartedOut | null>(null);

  // the frame of the journey is drawn only while its reader step still waits: later, from the
  // settings, the same screen stands alone (the call may fail or say nothing: no frame then)
  onMount(async () => {
    const { data } = await gettingStarted({ throwOnError: false });
    journey = data ?? null;
  });
  const summary = $derived.by(() => {
    if (!journey) return null;
    const readers = journey.steps.find((step) => step.id === 'readers');
    if (!readers || readers.state === 'done' || readers.state === 'chosen') return null;
    return journeySteps(journey, 'readers');
  });
  const countLine = $derived(summary ? journeyCount(summary) : '');

  /** the kind the shared form draws, when the choice is one of its own */
  const formKind = $derived(
    kind === 'komga' || kind === 'cwa' || kind === 'kobo' || kind === 'native-folder' ? kind : null
  );

  function choose(next: ReaderKind): void {
    kind = next;
  }

  // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
  const done = (id: string) => goto(`/reglages/destinations/${encodeURIComponent(id)}`);

</script>

<svelte:head>
  <title>{t('readers.add.title')}</title>
</svelte:head>

<main class="page">
  <div class="frame" class:frame--wide={summary !== null}>
    {#if summary}
      {@const steps = summary}
      <JourneySummary
        steps={steps}
        title={t('setup.summary.title')}
        folio={t('setup.summary.folio')}
        count={countLine}
        foot={t('setup.summary.foot')}
        barTitle={t('setup.title')}
        barSub={countLine}
        navLabel={t('setup.summary.nav')}
      />
    {/if}
    <div class="content">
      <PageHead
        title={t('readers.add.title')}
        crumbs={[
          { label: t('settings.title'), href: '/reglages' },
          { label: t('destinations.title'), href: '/reglages/destinations' },
          { label: t('readers.add.title') }
        ]}
        lede={t('readers.add.lede')}
      />

      <fieldset class="choice">
        <legend>{t('readers.add.question')}</legend>
        {#each READER_KINDS as option (option)}
          <label class="choice__item">
            <input type="radio" name="reader" value={option} checked={kind === option} onchange={() => choose(option)} />
            <span>
              <strong>{t(`readers.kind.${option}` as MessageKey)}</strong>
              <span class="hint">{t(`readers.about.${option}` as MessageKey)}</span>
            </span>
          </label>
        {/each}
      </fieldset>

      {#if signedOut}
        <Alert tone="warning" title={t('readers.add.signed_out')} />
      {/if}

      {#if kind === 'kavita'}
        <KavitaConnect askLevel={2} onsignedout={() => (signedOut = true)} />
      {:else if formKind}
        <ReaderForm kind={formKind} onadded={(id) => void done(id)} />
      {:else if kind === 'none'}
        <section aria-labelledby="form-h">
          <h2 id="form-h">{t('readers.none.title')}</h2>
          <p>{t('readers.none.body')}</p>
          <ul>
            <li>{t('readers.none.builtin')}</li>
            <li>{t('readers.none.opds')}</li>
            <li>{t('readers.none.kobo')}</li>
          </ul>
          <p>{t('readers.none.nothing_added')}</p>
          <div class="btn-row">
            <Button href="/" variant="primary">{t('readers.none.back')}</Button>
            <Button href="/appareils" variant="secondary">{t('readers.none.devices')}</Button>
          </div>
        </section>
      {/if}
    </div>
  </div>
</main>

<style>
  .page {
    display: grid;
    gap: var(--space-5);
  }
  /* the notebook: while the journey is underway, the summary stands in the margin, sticky */
  .frame {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-5);
  }
  @media (min-width: 60rem) {
    .frame--wide {
      grid-template-columns: 21.5rem minmax(0, 1fr);
      gap: var(--space-7);
      align-items: start;
    }
  }
  .content {
    min-width: 0;
    display: grid;
    gap: var(--space-5);
  }
  section {
    display: grid;
    gap: var(--space-4);
  }
  .choice {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    display: grid;
    gap: var(--space-3);
  }
  .choice legend {
    font-weight: 600;
  }
  .choice__item {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-3);
    align-items: start;
    min-height: var(--target);
  }
  .choice__item span span {
    display: block;
  }
</style>
