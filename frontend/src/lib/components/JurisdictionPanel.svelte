<script lang="ts">
  // The country whose copyright law drives the public-domain notices (EF-SRC-024): a field of
  // countries, by name, not a code to type. The server decides what it records and whether it is
  // confirmed; changing it is the configuration's own route.
  import { onMount } from 'svelte';
  import { gettingStarted, patchConfig, readConfig } from '#lib/api/index.ts';
  import { countryOptions } from '#lib/adminAdvanced.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t, uiLanguage } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, problemOf } from '#lib/triage.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let country = $state('');
  let confirmed = $state(false);
  let loaded = $state(false);
  let busy = $state(false);
  let saved = $state(false);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);

  const options = $derived(countryOptions(uiLanguage()));
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  // Read without a fresh session: the value is the configuration's row, the confirmation the
  // getting-started step (the setup wizard's own state is a reserved read).
  async function load(): Promise<void> {
    const { data, error } = await readConfig({ throwOnError: false });
    if (error || !data) problem = problemView(error);
    else {
      const row = data.items.find((item) => item.key === 'instance.jurisdiction');
      country = typeof row?.value === 'string' ? row.value.toUpperCase() : '';
      const steps = await gettingStarted({ throwOnError: false });
      confirmed = steps.data?.steps.some((step) => step.id === 'jurisdiction' && step.state === 'done') ?? false;
    }
    loaded = true;
  }
  onMount(load);

  async function save(): Promise<void> {
    busy = true;
    problem = null;
    saved = false;
    try {
      await patchConfig({
        headers: headers(),
        body: { values: { 'instance.jurisdiction': country } },
        throwOnError: true
      });
      saved = true;
      await load();
    } catch (error) {
      if (needsReauth(error)) reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }

  async function afterReauth(): Promise<void> {
    reauthMethods = null;
    await save();
  }
</script>

<section class="panel" aria-labelledby="jurisdiction-title" data-testid="jurisdiction-panel">
  <h2 id="jurisdiction-title">
    {t('security.jurisdiction.title')}
    {#if loaded && confirmed}<Badge tone="success">{t('security.jurisdiction.confirmed')}</Badge>{/if}
  </h2>
  <p class="lede">{t('security.jurisdiction.lede')}</p>

  {#if problem}<ProblemAlert {problem} />{/if}

  {#if !loaded}
    <div aria-busy="true"><Skeleton short /></div>
  {:else}
    {#if !confirmed}
      <Alert tone="info" title={t('security.jurisdiction.unconfirmed')}>
        <p>{t('security.jurisdiction.unconfirmed_body')}</p>
      </Alert>
    {/if}
    <form
      onsubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <Field label={t('security.jurisdiction.country')} hint={t('security.jurisdiction.country_help')}>
        {#snippet children(control)}
          <Select {...control} bind:value={country} {options} />
        {/snippet}
      </Field>
      <div>
        <Button type="submit" variant="primary" loading={busy} disabled={country === ''}>
          {confirmed ? t('security.jurisdiction.change') : t('security.jurisdiction.confirm')}
        </Button>
      </div>
    </form>
    {#if saved}<Alert tone="success" title={t('security.jurisdiction.saved')} live="polite" />{/if}
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => (reauthMethods = null)} />
  {/if}
</section>

<style>
  .panel {
    display: grid;
    gap: var(--space-4);
    margin-bottom: var(--space-6);
  }
  .panel h2 {
    margin: 0;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
  }
  .lede {
    color: var(--color-muted);
    margin: 0;
  }
  form {
    display: grid;
    gap: var(--space-3);
    max-width: var(--form-max);
  }
</style>
