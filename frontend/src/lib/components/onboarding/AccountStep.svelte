<script lang="ts">
  // The first step of the onboarding (EF-UX-001): the administrator account is made here, with
  // the secret the installer put in the compose or, when the compose has none, the one-time code
  // the server wrote to its log at start-up (the log of the container, never the page). The
  // questions come one after the other in a single form, and the next one is asked only when the
  // person says so (« Continuer », or Enter): nothing appears because of what is typed. What was
  // answered folds above, one « Modifier » away, and the whole conversation is one submission
  // (« Créer le compte »), which signs in; the onboarding goes on from there, on the same page.
  import { invalidateAll } from '$app/navigation';
  import { makeFirstAdmin } from '#lib/api/index.ts';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Say from '#lib/ui/molecules/Say.svelte';
  import Trail, { type TrailItem } from '#lib/ui/molecules/Trail.svelte';
  import { t } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import IconButton from '#lib/ui/atoms/IconButton.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import { problemView, type ProblemView } from '#lib/problems.ts';

  // The questions of the account, in their order; the token is the secret of the compose, or the
  // code of the logs when the compose has none.
  type Question = 'token' | 'username' | 'password';
  const QUESTIONS: readonly Question[] = ['token', 'username', 'password'];
  const FIELD_ID: Record<Question, string> = {
    token: 'compte-token',
    username: 'compte-username',
    password: 'compte-password'
  };

  let {
    fresh,
    oncreated,
    oncheck
  }: {
    /** what the server says of a new instance: how the secret of the installer reaches the person */
    fresh: { tokenConfigured: boolean; codeInLogs: boolean };
    /** the account was made and signed in */
    oncreated: (name: string) => void;
    /** « Vérifier à nouveau »: the instance has no code to give yet, the host reads it again */
    oncheck: () => void;
  } = $props();

  let username = $state('');
  let password = $state('');
  let setupToken = $state('');
  let showPassword = $state(false);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  /** the question in hand: the last one the person moved to, which the others fold away from */
  let current = $state<Question>('token');
  /** the question the server's refusal is about: the error is drawn under its field */
  let problemAt = $state<Question | null>(null);
  /** the long way of the code, opened by the screen when the code is refused */
  let helpOpen = $state(false);
  /** a question asked to take the focus once its field is drawn (« Modifier » goes back) */
  let focusWanted = $state<Question | null>(null);

  const tokenConfigured = $derived(fresh.tokenConfigured);
  const tokenLabel = $derived(t(tokenConfigured ? 'admin.wizard.compte.token' : 'admin.wizard.compte.code'));
  const tokenValid = $derived(setupToken.trim().length > 0);
  const usernameValid = $derived(username.trim().length > 0);
  /** how many questions have been asked: the next one comes when the person validates the one in
   * hand (never because of what is typed in it). */
  let confirmed = $state(0);
  const revealed = $derived(1 + confirmed);
  /** the question whose answer is still empty when « Continuer » is pressed */
  let missing = $state<Question | null>(null);
  const holds = (question: Question): boolean =>
    question === 'token' ? tokenValid : question === 'username' ? usernameValid : password !== '';

  /** « Continuer »: the answer holds, the next question is asked and takes the focus. */
  function advance(question: Question): void {
    if (!holds(question)) {
      missing = question;
      return;
    }
    missing = null;
    const at = QUESTIONS.indexOf(question);
    confirmed = Math.max(confirmed, at + 1);
    const next = QUESTIONS[at + 1];
    if (next) {
      current = next;
      focusWanted = next;
    }
  }
  const currentIndex = $derived(QUESTIONS.indexOf(current));
  /** the questions drawn as fields: the one in hand, then those the answers have revealed */
  const visible = $derived(QUESTIONS.slice(currentIndex, revealed));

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

  /** The question a field is the question of: moving to it folds the one in hand into the
   * answers above (the focus says it, never the screen on its own). */
  function fieldFocused(question: Question): void {
    current = question;
  }

  /** Enter in a field never submits early (the only submission is the button at the end): it
   * validates the question, as « Continuer » does. */
  function keydown(question: Question, event: KeyboardEvent): void {
    if (event.key !== 'Enter' || question === 'password') return;
    event.preventDefault();
    advance(question);
  }

  /** « Modifier »: back to a question answered before, its field drawn again with what it holds. */
  function edit(id: string): void {
    current = id as Question;
    focusWanted = id as Question;
  }

  // The focus is given once the field is in the page: the question asked for may have been folded
  // above a moment before (« Modifier »), and the drawing follows the state, not the call.
  $effect(() => {
    if (!focusWanted) return;
    document.getElementById(FIELD_ID[focusWanted])?.focus();
    focusWanted = null;
  });

  const trail = $derived.by(() => {
    const items: TrailItem[] = [];
    if (currentIndex >= 1)
      items.push({ id: 'token', label: tokenLabel, value: t('admin.wizard.compte.trail.received'), ok: true });
    if (currentIndex >= 2) items.push({ id: 'username', label: t('admin.wizard.compte.username'), value: username });
    return items;
  });

  /** The question asked, with the reason it is asked. */
  const ask = $derived.by(() => {
    if (current === 'token' && !tokenConfigured)
      return { title: t('admin.wizard.compte.q.code.title'), why: t('admin.wizard.compte.q.code.why') };
    if (current === 'token')
      return { title: t('admin.wizard.compte.q.token.title'), why: t('admin.wizard.compte.q.token.why') };
    if (current === 'username')
      return { title: t('admin.wizard.compte.q.username.title'), why: t('admin.wizard.compte.q.username.why') };
    return { title: t('admin.wizard.compte.q.password.title'), why: t('admin.wizard.compte.password_help') };
  });

  /** The technical details of a refusal, for a report: the stable code, the status, the request. */
  const problemDetails = $derived.by(() => {
    if (!problem) return null;
    const rows: { label: string; value: string }[] = [];
    if (problem.code) rows.push({ label: t('ui.tech.code'), value: problem.code });
    if (problem.status) rows.push({ label: t('ui.tech.status'), value: String(problem.status) });
    if (problem.requestId) rows.push({ label: t('ui.tech.request'), value: problem.requestId });
    return rows.length > 0 ? rows : null;
  });
  const problemHow = $derived(
    problem ? [problem.cause, problem.action].filter(Boolean).join(' ') || null : null
  );

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    problem = null;
    try {
      await makeFirstAdmin({
        body: { username: username.trim(), password, setup_token: setupToken },
        throwOnError: true
      });
      const created = username.trim();
      password = '';
      setupToken = '';
      showPassword = false;
      await invalidateAll(); // the shell reads who is signed in: the house shows its name from here on
      oncreated(created);
    } catch (error) {
      problem = problemView(error);
      // a refused token is repaired at its own question, where the long way of the code is
      problemAt = problem.code && ['setup_token_invalid', 'setup_token_not_configured'].includes(problem.code)
        ? 'token'
        : 'password';
      if (problemAt === 'token') {
        current = 'token';
        confirmed = Math.max(confirmed, 0);
        helpOpen = true;
      }
    } finally {
      busy = false;
    }
  }
</script>

<div class="step">
  {#if fresh.tokenConfigured || fresh.codeInLogs}
    <Trail
      items={trail}
      listLabel={t('admin.wizard.compte.trail.label')}
      foldLabel={t('admin.wizard.compte.trail.fold', { count: trail.length })}
      editLabel={t('admin.wizard.compte.edit')}
      onedit={edit}
    />
    <form class="answer" onsubmit={submit} aria-label={t('admin.wizard.compte.create')}>
      {#if visible.includes('token')}
        <Ask title={ask.title} why={ask.why} level={current === 'token' ? 1 : 2} />
        <Field id={FIELD_ID.token} label={tokenLabel} required>
          {#snippet children(control)}
            <div class="secret-row">
              <div class="secret">
                {#if tokenConfigured}
                  <Input
                    {...control}
                    type="password"
                    bind:value={setupToken}
                    autocomplete="off"
                    onfocus={() => fieldFocused('token')}
                    onkeydown={(event) => keydown('token', event)}
                  />
                {:else}
                  <Input
                    {...control}
                    bind:value={setupToken}
                    autocomplete="off"
                    autocapitalize="off"
                    spellcheck={false}
                    mono
                    onfocus={() => fieldFocused('token')}
                    onkeydown={(event) => keydown('token', event)}
                  />
                {/if}
                {#if canPaste}
                  <Button type="button" variant="secondary" size="sm" onclick={pasteSetupCode}>
                    {t('admin.wizard.compte.paste')}
                  </Button>
                {/if}
              </div>
              {#if problem && problemAt === 'token'}
                <Say what={problem.title} how={problemHow} details={problemDetails} field />
              {/if}
            </div>
          {/snippet}
        </Field>
        <details class="aside" open={helpOpen}>
          <summary><Icon name="down" size="sm" />{t(tokenConfigured ? 'admin.wizard.compte.token_where' : 'admin.wizard.compte.code_where')}</summary>
          <p class="aside__body">{t(tokenConfigured ? 'admin.wizard.compte.token_help' : 'admin.wizard.compte.code_help')}</p>
        </details>
        <div class="next">
          <Button type="button" variant="primary" onclick={() => advance('token')}>{t('onb.continue')}</Button>
          {#if missing === 'token'}<p class="missing" role="alert">{t('onb.missing')}</p>{/if}
        </div>
      {/if}
      {#if visible.includes('username')}
        <Ask
          title={t('admin.wizard.compte.q.username.title')}
          why={t('admin.wizard.compte.q.username.why')}
          level={current === 'username' ? 1 : 2}
        />
        <Field id={FIELD_ID.username} label={t('admin.wizard.compte.username')} hint={t('admin.wizard.compte.q.username.hint')} required>
          {#snippet children(control)}
            <Input
              {...control}
              bind:value={username}
              maxlength={128}
              autocomplete="username"
              onfocus={() => fieldFocused('username')}
              onkeydown={(event) => keydown('username', event)}
            />
          {/snippet}
        </Field>
        <div class="next">
          <Button type="button" variant="primary" onclick={() => advance('username')}>{t('onb.continue')}</Button>
          {#if missing === 'username'}<p class="missing" role="alert">{t('onb.missing')}</p>{/if}
        </div>
      {/if}
      {#if visible.includes('password')}
        <Ask
          title={t('admin.wizard.compte.q.password.title')}
          why={t('admin.wizard.compte.password_help')}
          level={current === 'password' ? 1 : 2}
        />
        <Field id={FIELD_ID.password} label={t('admin.wizard.compte.password')} required>
          {#snippet children(control)}
            <div class="secret-row">
              <div class="secret">
                <Input
                  {...control}
                  type={showPassword ? 'text' : 'password'}
                  bind:value={password}
                  minlength={10}
                  autocomplete="new-password"
                  onfocus={() => fieldFocused('password')}
                />
                <IconButton
                  icon="eye"
                  label={showPassword ? t('admin.wizard.compte.hide_password') : t('admin.wizard.compte.show_password')}
                  pressed={showPassword}
                  onclick={() => (showPassword = !showPassword)}
                />
              </div>
              {#if problem && problemAt === 'password'}
                <Say what={problem.title} how={problemHow} details={problemDetails} field />
              {/if}
            </div>
          {/snippet}
        </Field>
      {/if}
      {#if revealed === QUESTIONS.length}
        <div class="go">
          <div class="go__main">
            <Button type="submit" variant="primary" size="lg" loading={busy}>
              {t('admin.wizard.compte.submit')}
            </Button>
          </div>
        </div>
      {/if}
    </form>
  {:else}
    <Ask title={t('admin.wizard.compte.no_code_title')} why={t('admin.wizard.compte.no_code_why')} />
    <Say
      tone="warning"
      what={t('admin.wizard.compte.no_code_what')}
      how={t('admin.wizard.compte.no_code_how')}
      live="polite"
    />
    <div class="answer">
      <details class="aside">
        <summary><Icon name="down" size="sm" />{t('admin.wizard.compte.no_code_ways')}</summary>
        <p class="aside__body">{t('admin.wizard.compte.no_code')}</p>
      </details>
      <div class="go go--start">
        <div class="go__main">
          <Button variant="primary" size="lg" icon="refresh" onclick={oncheck}>
            {t('admin.wizard.compte.check_again')}
          </Button>
        </div>
      </div>
    </div>
  {/if}
</div>

<style>
  .step {
    display: grid;
    gap: var(--space-5);
  }
  .next {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
  }
  .missing {
    margin: 0;
    color: var(--color-err);
  }
  .answer {
    display: grid;
    gap: var(--space-5);
  }
  /* the control and the small button that acts on it sit on one line; what the field has to say
     (a refusal) sits under the control alone, never under the button */
  .secret-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    column-gap: var(--space-2);
    row-gap: var(--space-2);
  }
  /* the control takes the first column, its button the second; the refusal under them keeps to
     the first column, so it is exactly as wide as the field */
  .secret {
    display: contents;
  }
  .secret :global(.input) {
    grid-column: 1;
    min-width: 0;
  }
  .secret-row > :global(:not(.secret)) {
    grid-column: 1;
  }
  /* the long way of the code, folded until asked for (and opened by the screen when it is refused) */
  .aside {
    border-top: var(--rule-hair) solid var(--color-rule);
    padding-top: var(--space-2);
  }
  .aside summary {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--target);
    cursor: pointer;
    color: var(--color-accent-text);
    font-weight: 500;
  }
  .aside summary :global(.icon) {
    transition: transform var(--dur-2) var(--ease-out);
  }
  .aside[open] summary :global(.icon) {
    transform: rotate(180deg);
  }
  .aside summary:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .aside__body {
    margin: 0 0 var(--space-3);
    max-width: var(--measure);
    color: var(--color-muted);
  }
  .aside__body :global(code) {
    font-family: var(--font-mono);
    font-size: var(--step--1);
    background: var(--color-surface-2);
    padding: 0 var(--space-1);
    border-radius: var(--radius-xs);
  }
  /* the foot of the conversation: the one gesture that creates the account */
  .go {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .go__main {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
    align-items: center;
    margin-left: auto;
  }
  .go--start {
    justify-content: flex-start;
  }
  .go--start .go__main {
    margin-left: 0;
  }
  @media (max-width: 40rem) {
    .go {
      flex-direction: column-reverse;
      align-items: stretch;
    }
    .go__main {
      margin-left: 0;
      flex-direction: column-reverse;
      align-items: stretch;
    }
  }
</style>
