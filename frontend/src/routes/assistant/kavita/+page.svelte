<script lang="ts">
  // Wizard screen 2: the Kavita connection (EF-UX-001, D12). The form is the one of "Add a reader"
  // (`KavitaConnect`): an Auth Key made in Kavita, or the account and its password, exchanged once
  // for a named key that expires; the server keeps only that key.
  import { onDestroy } from 'svelte';
  import { wizardState } from '#lib/api/index.ts';
  import KavitaConnect from '#lib/components/KavitaConnect.svelte';
  import WizardNext from '#lib/components/WizardNext.svelte';
  import WizardPage from '#lib/components/WizardPage.svelte';
  import WizardSignedOut from '#lib/components/WizardSignedOut.svelte';
  import { formatDate, t } from '#lib/i18n/index.ts';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import { advanceFrom, nextStep } from '#lib/wizard.ts';

  let cancelAdvance = () => {};
  onDestroy(() => cancelAdvance());
  let done = $state(false);
  let expires = $state<string | null>(null);
  let signedOut = $state(false);
  const next = nextStep('kavita');

  async function connected(): Promise<void> {
    done = true;
    cancelAdvance = advanceFrom('kavita');
    const { data } = await wizardState({ throwOnError: true });
    expires = data.targets[0]?.key_expires_at ?? null;
  }
</script>

<svelte:head>
  <title>{t('admin.wizard.kavita.title')}</title>
</svelte:head>

<WizardPage current="kavita" title={t('admin.wizard.kavita.title')}>
  {#if signedOut}
    <WizardSignedOut />
  {:else if done}
    <Alert tone="success" title={t('admin.wizard.kavita.done')} live="polite">
      {#if expires}
        <p>{t('admin.wizard.kavita.expires', { date: formatDate(expires) })}</p>
      {/if}
    </Alert>
    {#if next}
      <WizardNext href={next.href} />
    {/if}
  {:else}
    <KavitaConnect onconnected={connected} onsignedout={() => (signedOut = true)} />
  {/if}
</WizardPage>
