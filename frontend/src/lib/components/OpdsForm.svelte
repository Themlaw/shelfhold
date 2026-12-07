<script lang="ts">
  // The form that connects an OPDS catalogue of one's own (Calibre-web, Komga, a library's feed):
  // a name, the address, and how it lets Shelfhold in. Nothing is drawn because of what is typed:
  // the account or the key appears once a way of signing in has been chosen, and the form is sent
  // by its own button. The secret is sent once, then wiped; it is never read back. The catalogue
  // is switched on as it is saved, then asked once whether it answers.
  import { patchSettings, putSecret, searchSource, switchSource } from '#lib/admin/api.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { t } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Radio from '#lib/ui/atoms/Radio.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let {
    submitLabel = t('opds.form.save'),
    initial = null,
    oncancel,
    ondone,
    onsignedout
  }: {
    /** a catalogue already held: its name, address and way are the form's starting values */
    initial?: { label: string; address: string; way: 'none' | 'basic' | 'key' } | null;
    submitLabel?: string;
    oncancel?: () => void;
    /** the catalogue is saved and switched on; `answers` is what the first look found */
    ondone: (saved: { label: string; address: string; answers: boolean }) => void;
    onsignedout?: () => void;
  } = $props();

  type Way = 'none' | 'basic' | 'key';
  type KeyPlace = 'api_key_header' | 'api_key_query' | 'api_key_path';

  // The starting values only: the form owns what is typed from here on.
  /* svelte-ignore state_referenced_locally */
  let label = $state(initial?.label ?? '');
  /* svelte-ignore state_referenced_locally */
  let address = $state(initial?.address ?? '');
  /* svelte-ignore state_referenced_locally */
  let way = $state<Way | null>(initial?.way ?? 'none');
  let username = $state('');
  let password = $state('');
  let apiKey = $state('');
  let place = $state<KeyPlace>('api_key_header');
  let addressError = $state<string | null>(null);
  let secretError = $state<string | null>(null);
  let problem = $state<ProblemView | null>(null);
  let busy = $state(false);
  const reauth = new Reauth();

  const wipe = () => {
    password = '';
    apiKey = '';
  };

  function check(): boolean {
    addressError = null;
    secretError = null;
    let parsed: URL | null;
    try {
      parsed = new URL(address.trim());
    } catch {
      parsed = null;
    }
    if (parsed === null || (parsed.protocol !== 'http:' && parsed.protocol !== 'https:')) {
      addressError = t('opds.form.address_invalid');
      return false;
    }
    if (way === 'basic' && (username.trim() === '' || password === '')) {
      secretError = t('opds.form.account_missing');
      return false;
    }
    if (way === 'key' && apiKey.trim() === '') {
      secretError = t('opds.form.key_missing');
      return false;
    }
    return true;
  }

  async function save(): Promise<void> {
    if (!check()) return;
    busy = true;
    problem = null;
    try {
      const auth = way === 'basic' ? 'basic' : way === 'key' ? place : 'none';
      await patchSettings('opds', {
        label: label.trim() || null,
        base_url: address.trim(),
        auth,
        username: way === 'basic' ? username.trim() : null
      });
      if (way === 'basic') await putSecret('opds', 'password', password);
      if (way === 'key') await putSecret('opds', 'api_key', apiKey.trim());
      wipe();
      await switchSource('opds', true);
      let answers = true;
      try {
        await searchSource('opds', '');
      } catch {
        answers = false;
      }
      ondone({ label: label.trim(), address: address.trim(), answers });
    } catch (error) {
      if (reauth.askAgain(error, save)) return;
      wipe();
      if (needsSession(error)) onsignedout?.();
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }
</script>

{#if reauth.reauthMethods}
  <ReauthPrompt
    methods={reauth.reauthMethods}
    ondone={() => reauth.afterReauth()}
    oncancel={() => {
      reauth.cancelReauth();
      wipe();
    }}
  />
{/if}

<form
  class="form"
  autocomplete="off"
  novalidate
  onsubmit={(event) => {
    event.preventDefault();
    void save();
  }}
>
  <Field label={t('opds.form.name')} hint={t('opds.form.name_hint')} optional>
    {#snippet children(control)}
      <Input {...control} type="text" bind:value={label} maxlength={120} autocomplete="off" />
    {/snippet}
  </Field>
  <Field label={t('opds.form.address')} hint={t('opds.form.address_hint')} error={addressError} required>
    {#snippet children(control)}
      <Input
        {...control}
        type="url"
        bind:value={address}
        placeholder={t('opds.form.address_placeholder')}
        autocapitalize="none"
        spellcheck={false}
        mono
      />
    {/snippet}
  </Field>

  <fieldset class="way">
    <legend>{t('opds.form.way')}</legend>
    <Radio bind:group={way} value="none" name="opds-way" label={t('opds.form.way_none')} hint={t('opds.form.way_none_help')} />
    <Radio bind:group={way} value="basic" name="opds-way" label={t('opds.form.way_basic')} hint={t('opds.form.way_basic_help')} />
    <Radio bind:group={way} value="key" name="opds-way" label={t('opds.form.way_key')} hint={t('opds.form.way_key_help')} />
  </fieldset>

  {#if way === 'basic'}
    <div class="pair">
      <Field label={t('opds.form.username')} error={secretError} required>
        {#snippet children(control)}
          <Input {...control} type="text" bind:value={username} autocomplete="off" />
        {/snippet}
      </Field>
      <Field label={t('opds.form.password')} hint={t('opds.form.secret_hint')} required>
        {#snippet children(control)}
          <Input {...control} type="password" bind:value={password} autocomplete="new-password" />
        {/snippet}
      </Field>
    </div>
  {:else if way === 'key'}
    <div class="pair">
      <Field label={t('opds.form.key_place')}>
        {#snippet children(control)}
          <Select
            {...control}
            bind:value={place}
            options={[
              { value: 'api_key_header', label: t('opds.form.place.header') },
              { value: 'api_key_query', label: t('opds.form.place.query') },
              { value: 'api_key_path', label: t('opds.form.place.path') }
            ]}
          />
        {/snippet}
      </Field>
      <Field label={t('opds.form.key')} hint={t('opds.form.secret_hint')} error={secretError} required>
        {#snippet children(control)}
          <Input {...control} type="password" bind:value={apiKey} autocomplete="new-password" mono />
        {/snippet}
      </Field>
    </div>
  {/if}

  {#if problem}<ProblemAlert {problem} />{/if}

  <div class="btn-row">
    <Button type="submit" variant="primary" loading={busy} disabled={reauth.reauthMethods !== null}>
      {submitLabel}
    </Button>
    {#if oncancel}
      <Button type="button" variant="ghost" disabled={busy} onclick={oncancel}>{t('opds.form.cancel')}</Button>
    {/if}
  </div>
</form>

<style>
  .form {
    display: grid;
    gap: var(--space-4);
  }
  .way {
    display: grid;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    border: 0;
  }
  .way legend {
    padding: 0;
    margin-bottom: var(--space-2);
    font-weight: 600;
  }
  .pair {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: var(--space-4);
  }
</style>
