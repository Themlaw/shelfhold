<script lang="ts">
  // The country the rights are judged in: the one Shelfhold guessed is proposed, and nothing is
  // recorded until the person confirms it.
  import { onMount } from 'svelte';
  import { patchConfig, wizardState } from '#lib/api/index.ts';
  import { countryOptions } from '#lib/adminAdvanced.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import { t, uiLanguage } from '#lib/i18n/index.ts';
  import { Guarded } from '#lib/onboarding.svelte.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';

  let { onnext, onskip }: { onnext: (summary: string) => void; onskip: () => void } = $props();

  let country = $state('');
  let loaded = $state(false);
  const guard = new Guarded();

  onMount(() =>
    guard.run(async () => {
      const { data } = await wizardState({ throwOnError: true });
      country = data.jurisdiction.country;
      loaded = true;
    })
  );

  const confirm = async (): Promise<void> => {
    const ok = await guard.run(async () => {
      await patchConfig({
        headers: { 'X-CSRF-Token': csrfToken() },
        body: { values: { 'instance.jurisdiction': country.trim().toUpperCase() } },
        throwOnError: true
      });
    });
    if (ok) onnext(country.trim().toUpperCase());
  };
</script>

<div class="step">
  <Ask level={1} title={t('onb.country.title')} why={t('onb.country.why')} />
  <Notices {guard} />
  {#if !loaded && !guard.problem}
    <div aria-busy="true"><p class="visually-hidden" role="status">{t('setup.loading')}</p><Skeleton short /></div>
  {:else if loaded}
    <Field label={t('admin.wizard.fin.country_code')} hint={t('onb.country.hint')}>
      {#snippet children(control)}
        <Select {...control} bind:value={country} options={countryOptions(uiLanguage())} />
      {/snippet}
    </Field>
  {/if}
  <div class="go">
    <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
    {#if loaded}
      <Button variant="primary" size="lg" disabled={country === ''} loading={guard.busy} onclick={confirm}>
        {t('admin.wizard.fin.confirm_jurisdiction')}
      </Button>
    {/if}
  </div>
</div>

<style>
  .step {
    display: grid;
    gap: var(--space-5);
  }
  .go {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  @media (max-width: 40rem) {
    .go {
      flex-direction: column-reverse;
      align-items: stretch;
    }
  }
</style>
