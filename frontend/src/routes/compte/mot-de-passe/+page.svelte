<script lang="ts">
  // Change one's own password (EF-USR-021). The server decides who may: a child has none to
  // change, an account that signs in through a provider holds none here (`can_change_password`).
  // The other password sessions are closed; this browser gets a new one from the answer.
  import { onMount } from 'svelte';
  import { changePassword, me } from '#lib/api/index.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';

  const MIN_LENGTH = 10;

  let current = $state('');
  let next = $state('');
  let confirm = $state('');
  let shown = $state(false);
  let busy = $state(false);
  let loaded = $state(false);
  let notAllowed = $state(false); // a child, or no session: the refusal used for the passkeys
  let isChild = $state(false); // the refusal of a child is told in her words
  let noLocal = $state(false); // signs in through a provider: nothing to change here
  let done = $state(false);
  let failure = $state<MessageKey | null>(null);
  let currentError = $state<MessageKey | null>(null);
  let newError = $state<MessageKey | null>(null);
  let confirmError = $state<MessageKey | null>(null);

  onMount(async () => {
    try {
      const { data: who } = await me({ throwOnError: true });
      if (who.role === 'child') notAllowed = isChild = true;
      else if (!who.can_change_password) noLocal = true;
    } catch {
      failure = 'password.error.generic';
    }
    loaded = true;
  });

  function refusal(error: unknown): void {
    const problem = problemOf(error);
    if (problem.code === 'wrong_password') currentError = 'password.error.wrong_password';
    else if (problem.code === 'password_refused') {
      newError =
        problem.reason === 'password_too_long'
          ? 'password.error.password_too_long'
          : problem.reason === 'same_password'
            ? 'password.error.same_password'
            : 'password.error.password_too_short';
    } else if (problem.code === 'too_many_attempts') failure = 'password.error.too_many_attempts';
    else if (problem.code === 'no_local_password') noLocal = true;
    else if (problem.code === 'password_change_child') notAllowed = isChild = true;
    else if (problem.code === 'password_login_suspended') failure = 'password.error.suspended';
    else if (problem.status === 401) failure = 'password.error.session';
    else failure = 'password.error.generic';
  }

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    done = false;
    failure = currentError = newError = confirmError = null;
    if (next.length < MIN_LENGTH) {
      newError = 'password.error.password_too_short';
      return;
    }
    if (next !== confirm) {
      confirmError = 'password.mismatch';
      return;
    }
    busy = true;
    try {
      await changePassword({
        headers: { 'X-CSRF-Token': csrfToken() }, // read again: the answer carries a new one
        body: { current_password: current, new_password: next },
        throwOnError: true
      });
      current = next = confirm = '';
      shown = false;
      done = true;
    } catch (error) {
      refusal(error);
    } finally {
      busy = false;
    }
  }
</script>

<svelte:head>
  <title>{t('password.title')}</title>
</svelte:head>

<main class="page page--form">
  <div class="running-head">
    <nav aria-label={t('nav.account')}>
      <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
      <a href="/compte">{t('nav.account')}</a><span class="crumb-sep" aria-hidden="true">›</span><span aria-current="page">{t('password.title')}</span>
    </nav>
  </div>
  <div class="page-head">
    <div class="page-head__text">
      <h1 class="page-title">{t('password.title')}</h1>
      {#if loaded && !notAllowed && !noLocal}<p class="lede">{t('password.lede')}</p>{/if}
    </div>
  </div>

  {#if done || failure}
    <div class="notice">
      <Alert
        tone={failure ? 'danger' : 'success'}
        title={failure ? t(failure) : t('password.done')}
        live={failure ? 'assertive' : 'polite'}
      />
    </div>
  {/if}

  {#if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('password.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else if notAllowed}
    <ErrorState
      kind="forbidden"
      title={t(isChild ? 'password.child_title' : 'error.forbidden.title')}
      headingLevel={2}
    >
      <p>{t(isChild ? 'password.child_body' : 'error.forbidden.body')}</p>
      {#snippet actions()}<Button href="/" icon="home">{t(isChild ? 'error.back_home_child' : 'error.back_home')}</Button>{/snippet}
    </ErrorState>
  {:else if noLocal}
    <Alert tone="info" title={t('password.error.no_local_password')} />
  {:else if done}
    <div class="btn-row">
      <Button href="/compte" icon="home">{t('password.back_to_account')}</Button>
    </div>
  {:else}
    <form class="form" onsubmit={submit}>
      <Field label={t('password.current')} error={currentError ? t(currentError) : null} required>
        {#snippet children(control)}
          <Input {...control} type={shown ? 'text' : 'password'} bind:value={current} autocomplete="current-password" maxlength={1024} />
        {/snippet}
      </Field>
      <Field label={t('password.new')} hint={t('password.help')} error={newError ? t(newError) : null} required>
        {#snippet children(control)}
          <Input {...control} type={shown ? 'text' : 'password'} bind:value={next} autocomplete="new-password" maxlength={1024} />
        {/snippet}
      </Field>
      <Field label={t('password.confirm')} error={confirmError ? t(confirmError) : null} required>
        {#snippet children(control)}
          <Input {...control} type={shown ? 'text' : 'password'} bind:value={confirm} autocomplete="new-password" maxlength={1024} />
        {/snippet}
      </Field>
      <Checkbox bind:checked={shown} label={t('password.show')} />
      <div class="btn-row">
        <Button type="submit" variant="primary" icon="key" loading={busy}>{t('password.submit')}</Button>
      </div>
    </form>
  {/if}
</main>

<style>
  .running-head a {
    display: inline-flex;
    align-items: center;
    min-block-size: var(--target);
  }
  .crumb-sep {
    margin-inline: var(--space-2);
  }
  .form {
    display: grid;
    gap: var(--space-4);
  }
  .notice {
    margin-top: var(--space-5);
  }
</style>
