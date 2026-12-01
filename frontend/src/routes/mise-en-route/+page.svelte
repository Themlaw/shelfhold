<script lang="ts">
  // "Mise en route": what a new instance still lacks, step by step, for the administrator alone.
  // The state of each step is what the server reads in the instance (a source exists, a backup
  // ran...), never something ticked here. Only the account is required: every other step has its
  // explanation, its button towards the screen that does it, and can be set aside ("Plus tard").
  // It replaces the fixed wizard that followed the account (EF-UX-001).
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
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const QUICK: readonly StepId[] = ['shelves', 'keyring', 'jurisdiction'];

  let answer = $state<GettingStartedOut | null>(null);
  let problem = $state<ProblemView | null>(null);
  let notSaved = $state(false);
  let open = $state<StepId | null>(null);
  let busy = $state<StepId | null>(null);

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
      return;
    }
    await load();
  }

  function badge(step: StepView): { tone: 'success' | 'neutral' | 'warning'; text: string } {
    if (step.state === 'done') return { tone: 'success', text: t('setup.state.done') };
    if (step.state === 'chosen') return { tone: 'success', text: t('setup.state.chosen') };
    if (step.state === 'later') return { tone: 'neutral', text: t('setup.state.later') };
    return { tone: 'warning', text: t('setup.state.todo') };
  }
</script>

<svelte:head>
  <title>{t('setup.title')}</title>
</svelte:head>

<main class="page page--form setup">
  <PageHead
    title={t('setup.title')}
    crumbs={[{ label: t('setup.crumb'), href: '/reglages' }, { label: t('setup.title') }]}
    lede={answer ? (remaining === 0 ? t('setup.lede_done') : t('setup.lede', { count: remaining })) : t('setup.lede_intro')}
  />

  {#if problem}
    <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
  {:else if !answer}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('setup.loading')}</p>
      <Skeleton shape="block" /><Skeleton /><Skeleton short />
    </div>
  {:else}
    {#if notSaved}
      <Alert tone="danger" title={t('setup.not_saved')} live="assertive" />
    {/if}
    {#if remaining === 0}
      <Alert tone="success" title={t('setup.all_done')}>
        <p>{t('setup.all_done_body')}</p>
        {#snippet actions()}
          <Button href="/" icon="home" size="sm">{t('setup.go_home')}</Button>
        {/snippet}
      </Alert>
    {/if}

    <ol class="steps">
      {#each steps as step (step.id)}
        {@const state = badge(step)}
        <li class="step" class:step--settled={isSettled(step.state)} data-step={step.id} data-state={step.state}>
          <div class="step__head">
            <Icon name={step.icon} />
            <h2 class="step__title">{t(step.titleKey)}</h2>
            <Badge tone={state.tone}>{state.text}</Badge>
          </div>
          <p class="step__why">{t(step.id === 'readers' && step.state === 'chosen' ? 'setup.step.readers.why_chosen' : step.whyKey)}</p>
          {#if step.id !== 'account'}
            <div class="btn-row">
              {#if step.href && step.buttonKey}
                <Button
                  href={step.href}
                  variant={step.state === 'todo' ? 'primary' : 'secondary'}
                  size="sm"
                  iconEnd="right"
                >
                  {t(step.buttonKey)}
                </Button>
              {/if}
              {#if (step.id === 'shelves' || step.id === 'profiles') && toShelve > 0}
                <Button href="/a-ranger" variant="secondary" size="sm">{t('setup.shelve_all')}</Button>
              {/if}
              {#if QUICK.includes(step.id) && step.state !== 'done'}
                <Button
                  variant="secondary"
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
    </ol>
  {/if}
</main>

<style>
  .steps {
    display: grid;
    gap: var(--space-4);
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .step {
    display: grid;
    gap: var(--space-2);
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-left: var(--rule-thick) solid var(--color-accent);
    border-radius: var(--radius-sm);
    background: var(--color-surface);
  }
  .step--settled {
    border-left-color: var(--color-rule-strong);
    background: transparent;
  }
  .step__head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }
  .step__title {
    margin: 0;
    font-size: var(--step-1);
  }
  .step__why {
    margin: 0;
    max-width: var(--measure);
  }
  .step__quick {
    margin-top: var(--space-2);
    padding-top: var(--space-3);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
</style>
