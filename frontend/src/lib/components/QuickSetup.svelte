<script lang="ts">
  // The three steps of the getting-started list that can be done on the spot, with the routes of
  // the old first-run screens: the shelves that Shelfhold proposes (and the sources a child may
  // search, D13), the country the rights are judged in, and the export of the keyring. Each one is
  // an existing write of the administrator, on a fresh session (a stale password is asked in
  // place); a secret typed here (the passphrase) is sent once, then cleared, and never shown
  // again. `ondone` tells the page to read the checklist again.
  import { onMount } from 'svelte';
  import { patchConfig, precreate, wizardKeyringExport, wizardMarkFamily, wizardState } from '#lib/api/index.ts';
  import type { WizardStateOut } from '#lib/api/types.gen.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import SentenceShelf from '#lib/components/SentenceShelf.svelte';
  import { countryOptions } from '#lib/adminAdvanced.ts';
  import { t, uiLanguage } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import type { ProblemView } from '#lib/problems.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';
  import { attempt, FAMILY_BY_DEFAULT, SOURCE_NAMES, type Outcome } from '#lib/wizard.ts';

  let { kind, ondone }: { kind: 'shelves' | 'keyring' | 'jurisdiction'; ondone: () => void } = $props();

  const MIN_PASSPHRASE = 12; // the server's rule, told early so no request leaves for nothing
  const RECOVERY_KIT = '/api/v1/admin/recovery-kit';

  let facts = $state<WizardStateOut | null>(null);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);
  let signedOut = $state(false);
  let retry: (() => Promise<boolean>) | null = null;
  let family = $state<string[]>([]);
  let country = $state('');
  let phrase = $state('');
  let message = $state<string | null>(null);

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const outcome: Outcome = {
    reauth: (methods) => (reauthMethods = methods),
    signedOut: () => (signedOut = true),
    problem: (view) => (problem = view)
  };

  async function guarded(action: () => Promise<void>): Promise<boolean> {
    busy = true;
    problem = null;
    retry = () => guarded(action);
    try {
      return await attempt(action, outcome);
    } finally {
      busy = false;
    }
  }

  async function load(): Promise<void> {
    const { data } = await wizardState({ throwOnError: true });
    facts = data;
    country = data.jurisdiction.country;
    // an instance that already marked some sources keeps its own choice; a fresh one proposes
    const marked = data.sources.filter((s) => s.family).map((s) => s.key);
    family = marked.length > 0 ? marked : data.sources.map((s) => s.key).filter((k) => FAMILY_BY_DEFAULT.includes(k));
  }
  onMount(() => guarded(load));

  const createShelves = () =>
    guarded(async () => {
      await precreate({ headers: headers(), body: { adopted: [] }, throwOnError: true });
      await wizardMarkFamily({ headers: headers(), body: { source_keys: family }, throwOnError: true });
      message = t('setup.quick.shelves_done');
      await load();
      ondone();
    });

  const confirmJurisdiction = () =>
    guarded(async () => {
      await patchConfig({
        headers: headers(),
        body: { values: { 'instance.jurisdiction': country.trim().toUpperCase() } },
        throwOnError: true
      });
      message = t('setup.quick.jurisdiction_done');
      await load();
      ondone();
    });

  /** Hand the age file to the browser, once; it is not kept on the page. */
  function offer(file: string): void {
    const url = URL.createObjectURL(new Blob([file], { type: 'text/plain' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'keyring.age';
    link.rel = 'noopener';
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  const exportKeyring = () =>
    guarded(async () => {
      const { data } = await wizardKeyringExport({
        headers: headers(),
        body: { passphrase: phrase },
        throwOnError: true
      });
      offer(String(data));
      phrase = '';
      message = t('setup.quick.keyring_done');
      await load(); // what the server recorded decides whether the step is done
      ondone();
    });

  async function afterReauth(): Promise<void> {
    const again = retry;
    reauthMethods = null;
    if (again) await again();
  }
</script>

<div class="quick">
  {#if signedOut}
    <Alert tone="warning" title={t('setup.quick.signed_out')} live="assertive" />
  {:else}
    {#if reauthMethods}
      <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => (reauthMethods = null)} />
    {/if}
    {#if problem}<ProblemAlert {problem} />{/if}
    {#if !facts && !problem}
      <div aria-busy="true">
        <p class="visually-hidden" role="status">{t('setup.loading')}</p>
        <Skeleton /><Skeleton short />
      </div>
    {/if}
    {#if facts && kind === 'shelves'}
      <p>{t('admin.wizard.etageres.explain')}</p>
      <ul class="shelves" role="list">
        {#each facts.shelves as shelf (shelf.name)}
          <li><SentenceShelf {shelf} /></li>
        {/each}
      </ul>
      <fieldset class="sources">
        <legend>{t('admin.wizard.sources.title')}</legend>
        <p class="hint">{t('admin.wizard.sources.explain')}</p>
        {#each facts.sources as source (source.key)}
          <Checkbox
            checked={family.includes(source.key)}
            value={source.key}
            label={t(SOURCE_NAMES[source.key] ?? 'admin.wizard.sources.name.other')}
            onchange={(event) => {
              const on = (event.currentTarget as HTMLInputElement).checked;
              family = on ? [...family, source.key] : family.filter((key) => key !== source.key);
            }}
          />
        {/each}
      </fieldset>
      <div class="btn-row">
        <Button variant="primary" icon="books" loading={busy} onclick={createShelves}>
          {t('admin.wizard.etageres.create')}
        </Button>
      </div>
    {:else if facts && kind === 'jurisdiction'}
      <p>{t('admin.wizard.fin.country', { country: facts.jurisdiction.country })}</p>
      <Field label={t('admin.wizard.fin.country_code')}>
        {#snippet children(control)}
          <Select {...control} bind:value={country} options={countryOptions(uiLanguage())} />
        {/snippet}
      </Field>
      <div class="btn-row">
        <Button disabled={country === ''} loading={busy} onclick={confirmJurisdiction}>
          {t('admin.wizard.fin.confirm_jurisdiction')}
        </Button>
      </div>
    {:else if facts && kind === 'keyring'}
      <p>{t('admin.wizard.fin.keyring_help')}</p>
      <Field label={t('admin.wizard.fin.keyring_phrase')}>
        {#snippet children(control)}
          <Input {...control} type="password" bind:value={phrase} autocomplete="new-password" spellcheck={false} />
        {/snippet}
      </Field>
      <div class="btn-row">
        <Button icon="download" disabled={phrase.length < MIN_PASSPHRASE} loading={busy} onclick={exportKeyring}>
          {t('admin.wizard.fin.export_keyring')}
        </Button>
      </div>
      <p class="hint">{t('admin.wizard.fin.recovery_kit_help')}</p>
      <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- a page of the server, in its own tab -->
      <a class="standalone" href={RECOVERY_KIT} target="_blank" rel="noopener">{t('admin.wizard.fin.recovery_kit')}</a>
    {/if}
    {#if message}<Alert tone="success" title={message} live="polite" />{/if}
  {/if}
</div>

<style>
  .quick {
    display: grid;
    gap: var(--space-3);
  }
  .quick p {
    margin: 0;
    max-width: var(--measure);
  }
  .shelves {
    display: grid;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .sources {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
  }
  .sources .hint {
    margin-top: 0;
  }
</style>
