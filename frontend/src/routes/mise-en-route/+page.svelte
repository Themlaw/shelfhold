<script lang="ts">
  // "Mise en route": what a new instance still lacks, step by step, for the administrator alone.
  // The state of each step is what the server reads in the instance (a source exists, a backup
  // ran...), never something ticked here. Only the account is required: every other step has its
  // explanation, its button towards the screen that does it, and can be set aside ("Plus tard").
  // The page is a notebook: the summary ("Sommaire") says where the person stands and leads to
  // every step; the next step is asked on one card, with one main gesture; the others wait in a
  // calm list. It replaces the fixed wizard that followed the account (EF-UX-001).
  import { onMount } from 'svelte';
  import { clearStepChoice, gettingStarted, setStepChoice, toShelveList } from '#lib/api/index.ts';
  import type { GettingStartedOut } from '#lib/api/types.gen.ts';
  import QuickSetup from '#lib/components/QuickSetup.svelte';
  import { isSettled, stepViews, type StepId, type StepView } from '#lib/gettingStarted.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import JourneySummary, { type SummaryStep } from '#lib/ui/organisms/JourneySummary.svelte';

  const QUICK: readonly StepId[] = ['shelves', 'keyring', 'jurisdiction'];

  let answer = $state<GettingStartedOut | null>(null);
  let problem = $state<ProblemView | null>(null);
  let notSaved = $state(false);
  let open = $state<StepId | null>(null);
  let busy = $state<StepId | null>(null);
  /** the answer the server refused, to try it again from the alert */
  let failed = $state<{ step: StepId; choice: 'later' | 'chosen' } | null>(null);

  // the page that shelves every book is offered only when some book waits for a shelf
  let toShelve = $state(0);
  async function countToShelve(): Promise<void> {
    try {
      const { data } = await toShelveList({ throwOnError: false });
      toShelve = data?.items.length ?? 0;
    } catch {
      toShelve = 0;
    }
  }

  async function load(): Promise<void> {
    problem = null;
    void countToShelve();
    const { data, error } = await gettingStarted();
    if (error !== undefined || data === undefined) {
      problem = problemView(error);
      return;
    }
    answer = data;
  }
  onMount(load);

  const steps = $derived(answer ? stepViews(answer) : []);
  const remaining = $derived(answer?.remaining ?? 0);
  // the next step is the first one still waiting for a decision; the others follow in their order
  const next = $derived(steps.find((step) => step.state === 'todo') ?? null);
  const rest = $derived(steps.filter((step) => step !== next));

  /** The state of a step as the summary tells it: the word, and `current` for the one in hand. */
  function summaryState(step: StepView): SummaryStep['state'] {
    if (step === next) return 'current';
    return step.state;
  }
  function stateLabel(state: SummaryStep['state']): string {
    return t(
      state === 'current'
        ? 'setup.state.current'
        : state === 'chosen'
          ? 'setup.state.chosen'
          : state === 'later'
            ? 'setup.state.later'
            : state === 'done'
              ? 'setup.state.done'
              : 'setup.state.todo'
    );
  }
  const summarySteps = $derived(
    steps.map((step) => ({
      id: step.id,
      title: t(step.titleKey),
      state: summaryState(step),
      stateLabel: stateLabel(summaryState(step)),
      href: step.href
    }))
  );
  const settledCount = $derived(steps.filter((step) => isSettled(step.state)).length);
  const laterCount = $derived(steps.filter((step) => step.state === 'later').length);
  /** « 8 réglées sur 9, 1 remise à plus tard »: a step set aside is never counted as done. */
  const countLine = $derived(
    laterCount > 0
      ? `${t('setup.summary.count', { done: settledCount, total: steps.length })}, ${t('setup.summary.later', { count: laterCount })}`
      : t('setup.summary.count', { done: settledCount, total: steps.length })
  );

  /** The administrator's own answer for a step: set it aside, say that one reads in Shelfhold,
   * or bring it back. Only how the step is shown changes; the instance does nothing new. */
  async function choose(step: StepId, choice: 'later' | 'chosen' | null): Promise<void> {
    busy = step;
    notSaved = false;
    const headers = { 'X-CSRF-Token': csrfToken() };
    const { error } =
      choice === null
        ? await clearStepChoice({ path: { step }, headers })
        : await setStepChoice({ path: { step }, headers, body: { choice } });
    busy = null;
    if (error !== undefined) {
      notSaved = true;
      failed = choice === null ? null : { step, choice };
      return;
    }
    failed = null;
    await load();
  }

  /** The badge of a step in the list: only what is settled or set aside carries one, a step that
   * waits carries none (it is not an alarm). */
  function badge(step: StepView): { tone: 'success' | 'neutral'; text: string } | null {
    if (step.state === 'done') return { tone: 'success', text: t('setup.state.done') };
    if (step.state === 'chosen') return { tone: 'success', text: t('setup.state.chosen') };
    if (step.state === 'later') return { tone: 'neutral', text: t('setup.state.later') };
    return null;
  }
  /** The round state icon of a row: a check for what is settled, a clock for what waits aside. */
  function stateIcon(step: StepView): 'check' | 'clock' | null {
    if (isSettled(step.state)) return 'check';
    if (step.state === 'later') return 'clock';
    return null;
  }
</script>

<svelte:head>
  <title>{t('setup.title')}</title>
</svelte:head>

<main class="page page--form setup">
  <div class="frame" class:frame--wide={answer !== null}>
    {#if answer}
      <JourneySummary
        steps={summarySteps}
        title={t('setup.summary.title')}
        folio={t('setup.summary.folio')}
        count={countLine}
        foot={t('setup.summary.foot')}
        barTitle={t('setup.title')}
        barSub={countLine}
        navLabel={t('setup.summary.nav')}
      />
    {/if}
    <div class="content">
      <h1 class="page-title">{t('setup.title')}</h1>
      <p class="lede">
        {answer ? (remaining === 0 ? t('setup.lede_done') : t('setup.lede', { count: remaining })) : t('setup.lede_intro')}
      </p>

      {#if problem}
        <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
      {:else if !answer}
        <div aria-busy="true">
          <p class="visually-hidden" role="status">{t('setup.loading')}</p>
          <Skeleton shape="block" /><Skeleton /><Skeleton short />
        </div>
      {:else}
        {#if notSaved}
          {@const retry = failed}
          <Alert tone="danger" title={t('setup.not_saved')} live="assertive">
            {#snippet actions()}
              {#if retry}
                <Button size="sm" icon="refresh" onclick={() => choose(retry.step, retry.choice)}>
                  {t('error.retry')}
                </Button>
              {/if}
            {/snippet}
          </Alert>
        {/if}
        {#if remaining === 0}
          <Alert tone="success" title={t('setup.all_done')}>
            <p>{t('setup.all_done_body')}</p>
            {#snippet actions()}
              <Button href="/" icon="home" size="sm">{t('setup.go_home')}</Button>
            {/snippet}
          </Alert>
        {/if}

        {#if next}
          {@const step = next}
          <section class="next" aria-labelledby="next-title" data-step={step.id} data-state={step.state}>
            <p class="next__kicker">{t('setup.next.title')}</p>
            <h2 class="next__title" id="next-title">{t(step.askKey ?? step.titleKey)}</h2>
            <p class="next__why">{t(step.whyKey)}</p>
            <div class="go">
              <div class="go__main">
                {#if step.href && step.buttonKey}
                  <Button href={step.href} variant="primary" size="lg" iconEnd="right">
                    {t(step.buttonKey)}
                  </Button>
                {/if}
                {#if (step.id === 'shelves' || step.id === 'profiles') && toShelve > 0}
                  <Button href="/a-ranger" variant="ghost">{t('setup.shelve_all')}</Button>
                {/if}
                {#if QUICK.includes(step.id) && step.state !== 'done'}
                  <Button
                    variant="ghost"
                    aria-expanded={open === step.id}
                    onclick={() => (open = open === step.id ? null : step.id)}
                  >
                    {t(open === step.id ? 'setup.quick.close' : 'setup.quick.open')}
                  </Button>
                {/if}
                {#if step.chooseKey}
                  <Button variant="ghost" loading={busy === step.id} onclick={() => choose(step.id, 'chosen')}>
                    {t(step.chooseKey)}
                  </Button>
                {/if}
                <Button variant="ghost" loading={busy === step.id} onclick={() => choose(step.id, 'later')}>
                  {t('setup.later')}
                </Button>
              </div>
            </div>
            {#if open === step.id && (step.id === 'shelves' || step.id === 'keyring' || step.id === 'jurisdiction')}
              <div class="step__quick">
                <QuickSetup kind={step.id} ondone={load} />
              </div>
            {/if}
          </section>
        {/if}

        {#if rest.length > 0}
          <section aria-labelledby="rest-title">
            <h2 class="rest-title" id="rest-title">{t('setup.rest.title')}</h2>
            <ul class="rest">
              {#each rest as step (step.id)}
                {@const state = badge(step)}
                {@const icon = stateIcon(step)}
                <li
                  class="rest__item"
                  class:is-settled={isSettled(step.state)}
                  data-step={step.id}
                  data-state={step.state}
                >
                  <span class="rest__state" class:has-icon={icon !== null}>
                    {#if icon}<Icon name={icon} size="sm" />{/if}
                  </span>
                  <span class="rest__name">
                    {#if step.href}
                      <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
                      <a class="rest__link" href={step.href}>{t(step.titleKey)}<Icon name="right" size="sm" /></a>
                    {:else}
                      {t(step.titleKey)}
                    {/if}
                    {#if state}<Badge tone={state.tone}>{state.text}</Badge>{/if}
                  </span>
                  <p class="rest__why">
                    {t(step.id === 'readers' && step.state === 'chosen' ? 'setup.step.readers.why_chosen' : step.whyKey)}
                  </p>
                  {#if step.id !== 'account'}
                    <div class="rest__act">
                      {#if (step.id === 'shelves' || step.id === 'profiles') && toShelve > 0}
                        <Button href="/a-ranger" variant="ghost" size="sm">{t('setup.shelve_all')}</Button>
                      {/if}
                      {#if QUICK.includes(step.id) && step.state !== 'done'}
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-expanded={open === step.id}
                          onclick={() => (open = open === step.id ? null : step.id)}
                        >
                          {t(open === step.id ? 'setup.quick.close' : 'setup.quick.open')}
                        </Button>
                      {/if}
                      {#if step.chooseKey && step.state !== 'chosen' && step.state !== 'done'}
                        <Button variant="ghost" size="sm" loading={busy === step.id} onclick={() => choose(step.id, 'chosen')}>
                          {t(step.chooseKey)}
                        </Button>
                      {/if}
                      {#if step.state === 'todo'}
                        <Button variant="ghost" size="sm" loading={busy === step.id} onclick={() => choose(step.id, 'later')}>
                          {t('setup.later')}
                        </Button>
                      {:else if step.state === 'later' || step.state === 'chosen'}
                        <Button variant="ghost" size="sm" loading={busy === step.id} onclick={() => choose(step.id, null)}>
                          {t(step.state === 'chosen' ? 'setup.change' : 'setup.undo')}
                        </Button>
                      {/if}
                    </div>
                    {#if open === step.id && (step.id === 'shelves' || step.id === 'keyring' || step.id === 'jurisdiction')}
                      <div class="step__quick">
                        <QuickSetup kind={step.id} ondone={load} />
                      </div>
                    {/if}
                  {/if}
                </li>
              {/each}
            </ul>
          </section>
        {/if}
      {/if}
    </div>
  </div>
</main>

<style>
  /* the notebook: the summary in the margin, the steps on the sheet */
  .frame {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-5);
  }
  @media (min-width: 60rem) {
    .frame--wide {
      grid-template-columns: 21.5rem minmax(0, 1fr);
      gap: var(--space-7);
      align-items: start;
    }
  }
  .content {
    min-width: 0;
    display: grid;
    gap: var(--space-5);
  }
  .content :global(h1) {
    margin: 0;
  }
  .content :global(.lede) {
    margin: var(--space-2) 0 0;
  }

  /* the next step: one question on a sheet, one main gesture */
  .next {
    display: grid;
    gap: var(--space-3);
    padding: calc(var(--space-5) + var(--rule-thick) + var(--space-1)) var(--space-5) var(--space-5);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule);
    border-top: var(--rule-thick) solid var(--color-ink);
    border-radius: 0 0 var(--radius-md) var(--radius-md);
    box-shadow: var(--shadow-2);
  }
  .next__kicker {
    margin: 0;
    font: italic var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
  .next__title {
    margin: 0;
    font-size: var(--step-3);
    font-weight: 500;
    letter-spacing: -0.015em;
    text-wrap: balance;
  }
  .next__why {
    margin: 0;
    max-width: var(--measure);
    font: var(--step-1) / var(--leading-read) var(--font-text);
    color: var(--color-muted);
  }
  .go {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .go__main {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
    align-items: center;
  }
  @media (max-width: 40rem) {
    .next {
      padding-inline: var(--space-4);
    }
    .go,
    .go__main {
      flex-direction: column-reverse;
      align-items: stretch;
    }
    .go__main :global(.btn) {
      width: 100%;
    }
  }

  /* the other steps: a calm list, one row each, no alarm on what only waits */
  .rest-title {
    margin: 0 0 var(--space-2);
    padding-bottom: var(--space-2);
    border-bottom: var(--rule-hair) solid var(--color-ink);
    font: italic 600 var(--step-1) / 1.2 var(--font-text);
  }
  .rest {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .rest__item {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: var(--space-1) var(--space-3);
    align-items: center;
    padding: var(--space-3) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .rest__state {
    display: grid;
    place-items: center;
    width: 1.75rem;
    height: 1.75rem;
    border-radius: var(--radius-pill);
    grid-row: 1 / span 2;
  }
  .rest__state.has-icon {
    background: var(--color-ok-soft);
    color: var(--color-ok);
  }
  .rest__state:not(.has-icon)::before {
    content: '';
    width: 0.5rem;
    height: 0.5rem;
    border: var(--rule-hair) solid var(--color-rule-strong);
    border-radius: var(--radius-pill);
  }
  .rest__name {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-2);
    font-weight: 700;
  }
  .rest__link {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    min-height: var(--target);
    padding-inline: var(--space-1);
    margin-inline: calc(-1 * var(--space-1));
    color: var(--color-accent-text);
    text-decoration: none;
    border-radius: var(--radius-xs);
  }
  .rest__link :global(.icon) {
    color: var(--color-muted);
  }
  .rest__link:hover {
    text-decoration: underline;
    text-underline-offset: 0.18em;
  }
  .rest__link:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .rest__why {
    grid-column: 2;
    margin: 0;
    max-width: var(--measure);
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  .rest__act {
    grid-column: 2;
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    margin-top: var(--space-1);
  }
  .is-settled .rest__name {
    font-weight: 500;
    color: var(--color-muted);
  }
  .step__quick {
    grid-column: 1 / -1;
    margin-top: var(--space-2);
    padding-top: var(--space-3);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
</style>
