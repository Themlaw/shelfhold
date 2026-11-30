<script lang="ts">
  // Connecting a Kavita (EF-UX-001, D12), the one form for the first-run wizard and for "Add a
  // reader". Two ways in. The recommended one: the admin pastes an Auth Key they made in Kavita
  // (it works where Kavita takes no password at all, behind an OIDC provider); Shelfhold signs in
  // with it once, creates a key of its own that expires, and forgets the pasted one. The other:
  // the account and its password, exchanged the same way. Either way the server keeps only its own
  // key, and what was typed lives in memory for the time of the request, then is wiped (kept only
  // while the password is asked again, because the same request is then sent again).
  import { addTarget } from '#lib/api/index.ts';
  import { openLink } from '#lib/admin/readers.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, needsSession, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';
  import { parsePathMap } from '#lib/wizard.ts';

  let {
    name = 'kavita',
    onconnected,
    onsignedout
  }: {
    /** the name of the destination server (one word; the wizard keeps "kavita") */
    name?: string;
    /** the server accepted: the id of the new destination server */
    onconnected: (id: string) => void;
    onsignedout?: () => void;
  } = $props();

  let mode = $state<'key' | 'password'>('key');
  let url = $state('');
  let apiKey = $state('');
  let username = $state('');
  let password = $state('');
  let accepted = $state(false);
  let pathMap = $state('');
  let mapInvalid = $state(false);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);

  const kavitaLink = $derived(openLink(url, 'kavita'));
  const ready = $derived(
    accepted && url.trim() !== '' && (mode === 'key' ? apiKey.trim() !== '' : username.trim() !== '' && password !== '')
  );

  const wipe = () => {
    apiKey = '';
    password = '';
    username = '';
  };

  async function connect(): Promise<void> {
    // the map is read first: a wrong one is refused before the secret leaves this page
    const map = parsePathMap(pathMap);
    mapInvalid = map === null;
    if (map === null) return;
    busy = true;
    problem = null;
    try {
      const { data } = await addTarget({
        headers: { 'X-CSRF-Token': csrfToken() },
        body: {
          kind: 'kavita',
          name,
          url: url.trim(),
          ...(mode === 'key' ? { api_key: apiKey.trim() } : { username: username.trim(), password }),
          accept_admin_risk: accepted,
          ...(map ? { path_map: map } : {})
        },
        throwOnError: true
      });
      wipe();
      onconnected(data.id);
    } catch (error) {
      if (needsReauth(error)) {
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      } else if (needsSession(error)) {
        wipe();
        onsignedout?.();
      } else {
        // a refusal is not a reason to retype: what was typed stays, except the password (a key the
        // person pasted is theirs to correct; the server never keeps it either way)
        password = '';
        problem = problemView(error);
      }
    } finally {
      busy = false;
    }
  }

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    return connect();
  };

  async function afterReauth(): Promise<void> {
    reauthMethods = null;
    await connect();
  }

  function cancelReauth(): void {
    reauthMethods = null;
    wipe();
  }
</script>

<div role="note">
  <Alert tone="warning" title={t('admin.wizard.kavita.warning_title')}>
    <p>{t('admin.wizard.kavita.admin_warning')}</p>
  </Alert>
</div>

{#if reauthMethods}
  <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={cancelReauth} />
{/if}
{#if problem}
  <ProblemAlert {problem} />
{/if}

<form class="connect" onsubmit={submit} autocomplete="off">
  <Field label={t('admin.wizard.kavita.url')} hint={t('readers.kavita.url_hint')} required>
    {#snippet children(control)}
      <Input {...control} type="url" bind:value={url} placeholder={t('admin.wizard.kavita.url_placeholder')} mono />
    {/snippet}
  </Field>

  <fieldset class="way">
    <legend>{t('readers.kavita.way')}</legend>
    <label class="way__choice">
      <input type="radio" name="kavita-way" value="key" bind:group={mode} />
      <span>
        <strong>{t('readers.kavita.way_key')}</strong>
        <span class="hint">{t('readers.kavita.way_key_help')}</span>
      </span>
    </label>
    <label class="way__choice">
      <input type="radio" name="kavita-way" value="password" bind:group={mode} />
      <span>
        <strong>{t('readers.kavita.way_password')}</strong>
        <span class="hint">{t('readers.kavita.way_password_help')}</span>
      </span>
    </label>
  </fieldset>

  {#if mode === 'key'}
    <ol class="steps">
      <li>
        {t('readers.kavita.key_step_open')}
        {#if kavitaLink}
          <Button href={kavitaLink} target="_blank" rel="noopener noreferrer" size="sm" icon="send">
            {t('readers.kavita.open')}
          </Button>
        {:else}
          <span class="hint">{t('readers.kavita.open_needs_url')}</span>
        {/if}
      </li>
      <li>{t('readers.kavita.key_step_create')}</li>
      <li>{t('readers.kavita.key_step_paste')}</li>
    </ol>
    <Field label={t('readers.kavita.key')} hint={t('readers.kavita.key_hint')} required>
      {#snippet children(control)}
        <Input {...control} type="password" bind:value={apiKey} autocomplete="off" mono />
      {/snippet}
    </Field>
  {:else}
    <div class="pair">
      <Field label={t('admin.wizard.kavita.username')} required>
        {#snippet children(control)}
          <Input {...control} type="text" bind:value={username} autocomplete="off" />
        {/snippet}
      </Field>
      <Field label={t('admin.wizard.kavita.password')} required>
        {#snippet children(control)}
          <Input {...control} type="password" bind:value={password} autocomplete="new-password" />
        {/snippet}
      </Field>
    </div>
  {/if}

  <Checkbox bind:checked={accepted} label={t('admin.wizard.kavita.accept')} />
  <fieldset class="map">
    <legend>{t('admin.wizard.kavita.map_title')}</legend>
    <p class="hint">{t('admin.wizard.kavita.map_help')}</p>
    <Field label={t('admin.wizard.kavita.map')}>
      {#snippet children(control)}
        <Input
          {...control}
          type="text"
          bind:value={pathMap}
          autocomplete="off"
          placeholder={t('admin.wizard.kavita.map_placeholder')}
          mono
        />
      {/snippet}
    </Field>
    {#if mapInvalid}
      <Alert tone="danger" title={t('admin.wizard.kavita.map_invalid')} live="assertive" />
    {/if}
  </fieldset>
  <div class="btn-row">
    <Button type="submit" variant="primary" size="lg" icon="plug" disabled={!ready || reauthMethods !== null} loading={busy}>
      {t('admin.wizard.kavita.connect')}
    </Button>
  </div>
</form>

<style>
  .connect {
    display: grid;
    gap: var(--space-4);
  }
  .pair {
    display: grid;
    gap: var(--space-4);
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
  }
  .way {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    display: grid;
    gap: var(--space-3);
  }
  .way legend {
    font-weight: 600;
  }
  .way__choice {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-3);
    align-items: start;
    min-height: var(--target);
  }
  .way__choice span span {
    display: block;
  }
  .steps {
    margin: 0;
    padding-inline-start: var(--space-5);
    display: grid;
    gap: var(--space-2);
  }
  .map {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
  }
  .map legend {
    font-weight: 600;
  }
  .map .hint {
    margin: 0 0 var(--space-3);
  }
</style>
