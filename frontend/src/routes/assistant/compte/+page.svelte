<script lang="ts">
  // The first account of a new instance (EF-UX-001): the administrator account is made here, with
  // the secret the installer put in the compose or, when the compose has none, the one-time code
  // the server wrote to its log at start-up (the log of the container, never the page). One
  // submission, and it signs in; the getting-started list follows. Otherwise the screen says who
  // is signed in and sends whoever is not to the sign-in page.
  import { invalidateAll } from '$app/navigation';
  import { onDestroy, onMount } from 'svelte';
  import { firstRunStatus, makeFirstAdmin, me } from '#lib/api/index.ts';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';
  import WizardSignedOut from '#lib/components/WizardSignedOut.svelte';
  import { setUiLanguage, t, uiLanguage, type Language } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import IconButton from '#lib/ui/atoms/IconButton.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Segmented, { type SegmentOption } from '#lib/ui/atoms/Segmented.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { advanceTo } from '#lib/wizard.ts';

  // The language of this screen follows the browser (French when it says nothing else). Nobody has a
  // profile yet to keep a choice in, so a visitor whose browser guesses wrong can switch here.
  let lang = $state<Language>(uiLanguage());
  function speak(next: Language): void {
    setUiLanguage(next);
    lang = next;
  }
  const LANGUAGES: readonly SegmentOption[] = [
    { value: 'fr', label: 'Français' },
    { value: 'en', label: 'English' }
  ];
  const pageTitle = $derived.by(() => {
    void lang; // the catalogue is not reactive: the chosen language is what makes the title read again
    return t('admin.wizard.title');
  });

  // The place of this screen in the first-run journey: the account, then the getting-started list.
  const STEP = { n: 1, total: 2 };

  let name = $state<string | null>(null);
  let isAdmin = $state(false);
  let signedOut = $state(false);
  let loaded = $state(false);
  let fresh = $state<{ tokenConfigured: boolean; codeInLogs: boolean } | null>(null); // a new instance: no admin yet
  let username = $state('');
  let password = $state('');
  let setupToken = $state('');
  let showPassword = $state(false);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  const NEXT = '/mise-en-route';
  let cancelAdvance = () => {};
  onDestroy(() => cancelAdvance());

  // The clipboard is not there everywhere (an old browser, a page not on HTTPS): the button that
  // reads it is drawn only where it can work.
  const canPaste = typeof navigator !== 'undefined' && navigator.clipboard !== undefined;
  async function pasteSetupCode(): Promise<void> {
    try {
      const text = await navigator.clipboard.readText();
      if (text.trim()) setupToken = text.trim();
    } catch {
      // the browser refused (no permission, no gesture): the field keeps what it holds
    }
  }

  onMount(async () => {
    try {
      const { data } = await me({ throwOnError: true });
      name = data.username;
      isAdmin = data.role === 'admin';
      // nothing to ask here: the admin goes on by itself (only an admin: the others stay and read why)
      if (isAdmin) cancelAdvance = advanceTo(NEXT);
    } catch {
      signedOut = true;
      try {
        const { data } = await firstRunStatus({ throwOnError: true });
        if (data.needs_admin) fresh = { tokenConfigured: data.token_configured, codeInLogs: data.code_in_logs };
      } catch {
        // the status cannot be read: the sign-in page stays the way out
      }
    } finally {
      loaded = true;
    }
  });

  async function createAccount(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    problem = null;
    try {
      await makeFirstAdmin({
        body: { username: username.trim(), password, setup_token: setupToken },
        throwOnError: true
      });
      name = username.trim();
      isAdmin = true;
      signedOut = false;
      fresh = null;
      password = '';
      setupToken = '';
      showPassword = false;
      await invalidateAll(); // the shell reads who is signed in: the house shows its name from here on
      cancelAdvance = advanceTo(NEXT);
    } catch (error) {
      problem = problemView(error);
    } finally {
      busy = false;
    }
  }
</script>

<svelte:head>
  <title>{pageTitle}</title>
</svelte:head>

{#key lang}
<main class="setup" lang={lang}>
  <div class="sheet">
    <div class="sheet__head">
      <p class="sheet__step">{t('admin.wizard.step', { ...STEP, name: t('admin.wizard.step.compte') })}</p>
      {#if signedOut && fresh}
        <Segmented
          name="language"
          legend={t('admin.wizard.language')}
          hideLegend
          options={LANGUAGES}
          value={lang}
          onchange={(value) => speak(value as Language)}
        />
      {/if}
    </div>
    <h1 class="page-title">{t('admin.wizard.compte.title')}</h1>
    {#if signedOut && fresh}
      <p class="lede">{t('admin.wizard.compte.intro')}</p>
    {/if}
    <div class="body">
      {#if !loaded}
        <div aria-busy="true">
          <p class="visually-hidden" role="status">{t('admin.wizard.loading')}</p>
          <Skeleton /><Skeleton /><Skeleton short />
        </div>
      {:else if signedOut && fresh}
        {#if fresh.tokenConfigured || fresh.codeInLogs}
          <form class="create" onsubmit={createAccount} aria-label={t('admin.wizard.compte.create')}>
            {#if fresh.tokenConfigured}
              <Field label={t('admin.wizard.compte.token')} required>
                {#snippet children(control)}
                  <div class="secret">
                    <Input {...control} type="password" bind:value={setupToken} autocomplete="off" />
                    {#if canPaste}
                      <Button type="button" variant="secondary" size="sm" onclick={pasteSetupCode}>
                        {t('admin.wizard.compte.paste')}
                      </Button>
                    {/if}
                  </div>
                {/snippet}
              </Field>
              <details class="disclosure">
                <summary>{t('admin.wizard.compte.token_where')}</summary>
                <p class="disclosure__body">{t('admin.wizard.compte.token_help')}</p>
              </details>
            {:else}
              <Field label={t('admin.wizard.compte.code')} required>
                {#snippet children(control)}
                  <div class="secret">
                    <Input
                      {...control}
                      bind:value={setupToken}
                      autocomplete="off"
                      autocapitalize="off"
                      spellcheck={false}
                      mono
                    />
                    {#if canPaste}
                      <Button type="button" variant="secondary" size="sm" onclick={pasteSetupCode}>
                        {t('admin.wizard.compte.paste')}
                      </Button>
                    {/if}
                  </div>
                {/snippet}
              </Field>
              <details class="disclosure">
                <summary>{t('admin.wizard.compte.code_where')}</summary>
                <p class="disclosure__body">{t('admin.wizard.compte.code_help')}</p>
              </details>
            {/if}
            <Field label={t('admin.wizard.compte.username')} required>
              {#snippet children(control)}
                <Input {...control} bind:value={username} maxlength={128} autocomplete="username" />
              {/snippet}
            </Field>
            <Field label={t('admin.wizard.compte.password')} hint={t('admin.wizard.compte.password_help')} required>
              {#snippet children(control)}
                <div class="secret">
                  <Input
                    {...control}
                    type={showPassword ? 'text' : 'password'}
                    bind:value={password}
                    minlength={10}
                    autocomplete="new-password"
                  />
                  <IconButton
                    icon="eye"
                    label={showPassword ? t('admin.wizard.compte.hide_password') : t('admin.wizard.compte.show_password')}
                    pressed={showPassword}
                    onclick={() => (showPassword = !showPassword)}
                  />
                </div>
              {/snippet}
            </Field>
            {#if problem}
              <ProblemAlert {problem} />
            {/if}
            <Button type="submit" variant="primary" size="lg" block loading={busy}>{t('admin.wizard.compte.submit')}</Button>
          </form>
        {:else}
          <div role="alert">
            <Alert tone="warning" title={t('admin.wizard.compte.no_code_title')}>
              <p>{t('admin.wizard.compte.no_code')}</p>
            </Alert>
          </div>
        {/if}
      {:else if signedOut}
        <WizardSignedOut />
      {:else if name !== null}
        <Alert tone="success" title={t('admin.wizard.compte.signed_in', { name })} live="polite" />
        {#if isAdmin}
          <div class="btn-row">
            <Button href={NEXT} variant="primary" iconEnd="right">{t('admin.wizard.compte.continue')}</Button>
          </div>
        {:else}
          <div role="alert">
            <Alert tone="warning" title={t('admin.wizard.compte.not_admin_title')}>
              <p>{t('admin.wizard.compte.not_admin')}</p>
            </Alert>
          </div>
        {/if}
      {/if}
    </div>
  </div>
</main>
{/key}

<style>
  /* A lone sheet laid on the paper: narrow, centred, the step of the journey at its head. */
  .setup {
    display: grid;
    justify-items: center;
  }
  .sheet {
    width: min(100%, 27rem);
    padding: var(--space-5) var(--space-5) var(--space-7);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-md);
    box-shadow: var(--shadow-2);
  }
  .sheet__head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    margin-bottom: var(--space-5);
  }
  .sheet__step {
    margin: 0;
    font: italic var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
  .body {
    display: grid;
    gap: var(--space-5);
    margin-top: var(--space-5);
  }
  .create {
    display: grid;
    gap: var(--space-4);
  }
  /* the control and the small button that acts on it sit on one line */
  .secret {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  .secret :global(.input) {
    flex: 1;
    min-width: 0;
  }
  /* the long way of the code, folded until asked for */
  .disclosure {
    padding: var(--space-1) var(--space-3);
    background: var(--color-surface-2);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    font-size: var(--step--1);
  }
  .disclosure summary {
    font-weight: 500;
    color: var(--color-accent-text);
  }
  .disclosure__body {
    margin: 0 0 var(--space-2);
    color: var(--color-muted);
  }
</style>
