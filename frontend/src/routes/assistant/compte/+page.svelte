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
  import Input from '#lib/ui/atoms/Input.svelte';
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
  const pageTitle = $derived.by(() => {
    void lang; // the catalogue is not reactive: the chosen language is what makes the title read again
    return t('admin.wizard.title');
  });

  let name = $state<string | null>(null);
  let isAdmin = $state(false);
  let signedOut = $state(false);
  let loaded = $state(false);
  let fresh = $state<{ tokenConfigured: boolean; codeInLogs: boolean } | null>(null); // a new instance: no admin yet
  let username = $state('');
  let password = $state('');
  let setupToken = $state('');
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  const NEXT = '/mise-en-route';
  let cancelAdvance = () => {};
  onDestroy(() => cancelAdvance());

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
<main class="page page--form wizard" lang={lang}>
  <div class="running-head"><span>{t('admin.wizard.title')}</span></div>
  <h1 class="page-title">{t('admin.wizard.title')}</h1>
  <h2 class="step">{t('admin.wizard.compte.title')}</h2>
  <div class="body">
    {#if !loaded}
      <div aria-busy="true">
        <p class="visually-hidden" role="status">{t('admin.wizard.loading')}</p>
        <Skeleton /><Skeleton /><Skeleton short />
      </div>
    {:else if signedOut && fresh}
      {#if fresh.tokenConfigured || fresh.codeInLogs}
        <form class="create" onsubmit={createAccount} aria-label={t('admin.wizard.compte.create')}>
          <p class="intro">{t('admin.wizard.compte.intro')}</p>
          <Field label={t('admin.wizard.compte.username')} required>
            {#snippet children(control)}
              <Input {...control} bind:value={username} maxlength={128} autocomplete="username" />
            {/snippet}
          </Field>
          <Field label={t('admin.wizard.compte.password')} hint={t('admin.wizard.compte.password_help')} required>
            {#snippet children(control)}
              <Input {...control} type="password" bind:value={password} minlength={10} autocomplete="new-password" />
            {/snippet}
          </Field>
          {#if fresh.tokenConfigured}
            <Field label={t('admin.wizard.compte.token')} hint={t('admin.wizard.compte.token_help')} required>
              {#snippet children(control)}
                <Input {...control} type="password" bind:value={setupToken} autocomplete="off" />
              {/snippet}
            </Field>
          {:else}
            <Field label={t('admin.wizard.compte.code')} hint={t('admin.wizard.compte.code_help')} required>
              {#snippet children(control)}
                <Input {...control} bind:value={setupToken} autocomplete="off" autocapitalize="off" spellcheck={false} mono />
              {/snippet}
            </Field>
          {/if}
          {#if problem}
            <ProblemAlert {problem} />
          {/if}
          <div class="btn-row">
            <Button type="submit" variant="primary" size="lg" loading={busy}>{t('admin.wizard.compte.submit')}</Button>
          </div>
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
  {#if signedOut && fresh}
    <p class="language" aria-label={t('admin.wizard.language')}>
      <button type="button" class="link" lang="fr" aria-pressed={lang === 'fr'} onclick={() => speak('fr')}>Français</button>
      <span aria-hidden="true">·</span>
      <button type="button" class="link" lang="en" aria-pressed={lang === 'en'} onclick={() => speak('en')}>English</button>
    </p>
  {/if}
</main>
{/key}

<style>
  .language {
    display: flex;
    gap: var(--space-2);
    margin: var(--space-5) 0 0;
    color: var(--color-muted);
  }
  .language .link {
    min-height: 2.75rem;
    padding: 0 var(--space-2);
    border: 0;
    background: none;
    font: inherit;
    color: var(--color-accent-text);
    text-decoration: underline;
    cursor: pointer;
  }
  .language .link[aria-pressed='true'] {
    color: var(--color-ink);
    text-decoration: none;
    font-weight: 600;
  }
  .page-title {
    margin-bottom: var(--space-4);
  }
  .step {
    margin: 0 0 var(--space-3);
    font-size: var(--step-2);
  }
  .body {
    display: grid;
    gap: var(--space-5);
  }
  .create {
    display: grid;
    gap: var(--space-4);
  }
  .intro {
    margin: 0;
    max-width: var(--measure);
  }
</style>
