<script lang="ts">
  // "Connect a device" (EF-UX-004): the entry page, in three steps — for which profile, which
  // e-reader, which addresses to copy. The addresses come from the same setup call as the tokens
  // screen and are rendered by the same component, so they are the same everywhere. Addresses
  // only: the server gives no key here, the page asks for none.
  import { onMount } from 'svelte';
  import { deviceTokenSetup } from '#lib/api/index.ts';
  import type { DeviceTokenSetup } from '#lib/api/types.gen.ts';
  import ReaderAddresses from '#lib/components/ReaderAddresses.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { t } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import ErrorState, { type ErrorKind } from '#lib/ui/molecules/ErrorState.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const guard = new Guard();
  let setup = $state<DeviceTokenSetup | null>(null);

  onMount(() =>
    guard.run(async () => {
      const { data } = await deviceTokenSetup({ throwOnError: true });
      setup = data;
    })
  );

  const MESSAGES = {
    signed_out: 'devices.signed_out',
    forbidden: 'devices.forbidden',
    failed: 'devices.error'
  } as const;
  const TITLES = {
    signed_out: 'devices.signed_out_title',
    forbidden: 'devices.forbidden_title',
    failed: 'devices.failed_title'
  } as const;
  const KINDS = { signed_out: 'signed-out', forbidden: 'forbidden', failed: 'server' } as const satisfies Record<string, ErrorKind>;
</script>

<svelte:head>
  <title>{t('devices.title')}</title>
</svelte:head>

<main class="page">
  <PageHead title={t('devices.title')} lede={guard.state === 'ok' ? t('devices.lede') : undefined}>
    {#snippet actions()}
      {#if guard.state === 'ok'}
        <Button href="/appareils/jetons" icon="device">{t('devices.manage_link')}</Button>
      {/if}
    {/snippet}
  </PageHead>

  {#if guard.state !== 'ok'}
    <div role="alert">
    <ErrorState kind={KINDS[guard.state]} title={t(TITLES[guard.state])} headingLevel={2}>
      {t(MESSAGES[guard.state])}
    </ErrorState>
    </div>
  {:else if !setup}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('devices.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else}
    <ol class="steps" role="list">
      <li class="step panel" aria-labelledby="step-profile">
        <h2 id="step-profile" class="step__title">{t('devices.step_profile_title')}</h2>
        <p>{t('devices.step_profile_body')}</p>
        <Button href="/appareils/jetons" variant="primary" iconEnd="right">{t('devices.step_profile_link')}</Button>
      </li>
      <li class="step panel" aria-labelledby="step-reader">
        <h2 id="step-reader" class="step__title">{t('devices.step_reader_title')}</h2>
        <p>{t('devices.step_reader_body')}</p>
        <ul class="readers" role="list">
          <li>
            <strong>{t('devices.reader_koreader')}</strong>
            <p>{t('devices.reader_koreader_body')}</p>
          </li>
          <li>
            <strong>{t('devices.reader_kobo')}</strong>
            <p>{t('devices.reader_kobo_body')}</p>
          </li>
          <li>
            <strong>{t('devices.reader_opds')}</strong>
            <p>{t('devices.reader_opds_body')}</p>
          </li>
        </ul>
      </li>
      <li class="step panel" aria-labelledby="step-addresses">
        <h2 id="step-addresses" class="step__title">{t('devices.step_addresses_title')}</h2>
        <p>{t('devices.step_addresses_body')}</p>
        <ReaderAddresses {setup} />
      </li>
    </ol>
  {/if}
</main>

<style>
  .steps {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: var(--space-5);
  }
  .step {
    display: grid;
    gap: var(--space-3);
    justify-items: start;
    min-width: 0;
  }
  .step > :global(*) {
    max-width: 100%;
  }
  .step__title {
    margin: 0;
    font-size: var(--step-2);
  }
  .step p {
    margin: 0;
    max-width: var(--measure);
  }
  .readers {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: var(--space-3);
  }
  .readers p {
    color: var(--color-muted);
    font-size: var(--step-0);
  }
</style>
