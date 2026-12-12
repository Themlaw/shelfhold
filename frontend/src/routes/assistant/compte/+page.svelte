<script lang="ts">
  // The onboarding of a new instance (EF-UX-001), as one continuous journey on this page: the
  // administrator account, then everything the instance needs, each in its turn and each with its
  // « Passer » — the sources, the reader (Kavita) and its shared folder, the shelves, the keyring
  // and the country. One question at a time, a button to validate it (nothing appears because of
  // what is typed), the answers kept above with « Modifier ». The count says the real number of
  // steps of this run. The getting-started list (« Mise en route ») is only for afterwards: it
  // takes a step up again here (`?step=`, « Reprendre » or « Modifier »), one step alone.
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import { firstRunStatus, gettingStarted, me, setStepChoice } from '#lib/api/index.ts';
  import AccountStep from '#lib/components/onboarding/AccountStep.svelte';
  import CountryStep from '#lib/components/onboarding/CountryStep.svelte';
  import KeyringStep from '#lib/components/onboarding/KeyringStep.svelte';
  import ReaderStep from '#lib/components/onboarding/ReaderStep.svelte';
  import ShelvesStep from '#lib/components/onboarding/ShelvesStep.svelte';
  import SourcesStep from '#lib/components/onboarding/SourcesStep.svelte';
  import AdoptionFlow from '#lib/components/AdoptionFlow.svelte';
  import type { StepId, StepState } from '#lib/gettingStarted.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { journeyOf, SERVER_STEP, stepOfQuery, type OnbStep } from '#lib/onboarding.svelte.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Say from '#lib/ui/molecules/Say.svelte';
  import StepRule from '#lib/ui/molecules/StepRule.svelte';
  import Trail, { type TrailItem } from '#lib/ui/molecules/Trail.svelte';

  let name = $state<string | null>(null);
  let isAdmin = $state(false);
  let signedOut = $state(false);
  let loaded = $state(false);
  /** a new instance: no administrator yet, and how the installer's secret reaches the person */
  let fresh = $state<{ tokenConfigured: boolean; codeInLogs: boolean } | null>(null);
  /** the account is part of this run (it was made, or is about to be) */
  let withAccount = $state(false);
  /** a Kavita was connected in this run: its shared folder is asked next */
  let withFolder = $state(false);
  let states = $state<Partial<Record<StepId, StepState>>>({});
  let remaining = $state(0);
  let answers = $state<Partial<Record<OnbStep, string>>>({});
  let current = $state<OnbStep | 'done' | null>(null);
  /** one step taken up again from the getting-started list (`?step=`) */
  let single = $state<OnbStep | null>(null);
  let saveFailed = $state(false);

  const order = $derived(journeyOf({ account: withAccount, folder: withFolder }));
  /** a new instance has everything to do: its steps count before the server can be asked */
  const stateOf = (step: OnbStep): StepState | undefined => {
    const id = SERVER_STEP[step];
    return id === undefined ? undefined : (states[id] ?? (withAccount ? 'todo' : undefined));
  };
  /** the steps of this run: the ones answered, the one in hand, and the ones still to do */
  const track = $derived(
    order.filter(
      (step) => step === current || answers[step] !== undefined || step === 'account' || step === 'folder' || stateOf(step) === 'todo'
    )
  );
  const position = $derived(current && current !== 'done' ? Math.max(track.indexOf(current), 0) : track.length);
  const stepName = (step: OnbStep): string => t(`onb.step.${step}` as MessageKey);

  async function readStates(): Promise<void> {
    const { data } = await gettingStarted();
    if (!data) return;
    remaining = data.remaining;
    states = Object.fromEntries(data.steps.map((s) => [s.id, s.state])) as Partial<Record<StepId, StepState>>;
  }

  async function read(): Promise<void> {
    loaded = false;
    try {
      const { data } = await me({ throwOnError: true });
      name = data.username;
      isAdmin = data.role === 'admin';
      signedOut = false;
      if (isAdmin) await begin();
    } catch {
      signedOut = true;
      try {
        const { data } = await firstRunStatus({ throwOnError: true });
        if (data.needs_admin) {
          fresh = { tokenConfigured: data.token_configured, codeInLogs: data.code_in_logs };
          withAccount = true;
          current = 'account';
        }
      } catch {
        // the status cannot be read: the sign-in page stays the way out
      }
    } finally {
      loaded = true;
    }
  }
  onMount(read);

  /** The step the address asks for (`?step=`), if any. */
  function asked(): string | null {
    try {
      return page.url.searchParams.get('step');
    } catch {
      return null; // no router (a unit test): no step asked
    }
  }

  /** The reader the address names (`?target=`, the one Destinations sent), if any. */
  function askedTarget(): string | null {
    try {
      return page.url.searchParams.get('target');
    } catch {
      return null; // no router (a unit test): no reader named
    }
  }

  /** Where the journey starts: the step asked for in the address, else the first one waiting. */
  async function begin(): Promise<void> {
    await readStates();
    single = stepOfQuery(asked());
    if (single) {
      current = single;
      return;
    }
    current = nextAfter(null);
  }

  /** The step that follows `after` (or the first, with null): the next one still to do. */
  function nextAfter(after: OnbStep | null): OnbStep | 'done' {
    const start = after === null ? 0 : order.indexOf(after) + 1;
    for (const step of order.slice(start)) {
      if (step === 'account') continue;
      if (step === 'folder' || stateOf(step) === 'todo') return step;
    }
    return 'done';
  }

  async function complete(step: OnbStep, summary: string): Promise<void> {
    answers[step] = summary;
    await readStates();
    if (single) {
      single = null;
      // a step taken up again is one step: the getting-started list is where it goes back to
      // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
      await goto('/mise-en-route');
      return;
    }
    current = nextAfter(step);
  }

  async function skip(step: OnbStep): Promise<void> {
    saveFailed = false;
    const id = SERVER_STEP[step];
    if (id !== undefined) {
      const { error } = await setStepChoice({
        path: { step: id },
        headers: { 'X-CSRF-Token': csrfToken() },
        body: { choice: 'later' }
      });
      if (error !== undefined) {
        saveFailed = true;
        return;
      }
    }
    await complete(step, t('onb.skipped'));
  }

  async function created(username: string): Promise<void> {
    name = username;
    isAdmin = true;
    signedOut = false;
    fresh = null;
    answers.account = username;
    await readStates();
    current = nextAfter('account');
  }

  /** « Modifier »: the step is asked again, its answer is replaced when it is validated. */
  function edit(id: string): void {
    delete answers[id as OnbStep];
    current = id as OnbStep;
  }

  const trail = $derived<TrailItem[]>(
    track
      .slice(0, current && current !== 'done' ? Math.max(position, 0) : track.length)
      .filter((step) => answers[step] !== undefined && !(step === 'account'))
      .map((step) => ({ id: step, label: stepName(step), value: answers[step] ?? '' }))
  );
  const line = $derived(t('admin.wizard.question', { n: Math.min(position + 1, track.length), total: track.length }));
  const finishedCount = $derived(Object.values(answers).length);
</script>

<svelte:head>
  <title>{t('admin.wizard.title')}</title>
</svelte:head>

<main class="setup">
  <div class="conv">
    {#if !loaded}
      <h1 class="visually-hidden">{t('admin.wizard.compte.title')}</h1>
      <div aria-busy="true">
        <p class="visually-hidden" role="status">{t('admin.wizard.loading')}</p>
        <Skeleton shape="block" /><Skeleton /><Skeleton short />
      </div>
    {:else if signedOut && !fresh}
      <Ask title={t('admin.wizard.compte.signed_out_title')} why={t('admin.wizard.signed_out')} />
      <div class="go go--start">
        <div class="go__main">
          <Button href="/login" variant="primary" size="lg" icon="key" data-sveltekit-reload>
            {t('admin.wizard.login')}
          </Button>
        </div>
      </div>
    {:else if name !== null && !isAdmin}
      <Ask title={t('admin.wizard.compte.welcome_title', { name })} />
      <Say tone="warning" what={t('admin.wizard.compte.not_admin')} live="assertive" />
      <div class="go go--start">
        <div class="go__main">
          <Button href="/" variant="primary" size="lg" iconEnd="right">
            {t('admin.wizard.compte.go_library')}
          </Button>
          <Button href="/login" variant="ghost" data-sveltekit-reload>
            {t('admin.wizard.compte.change_account')}
          </Button>
        </div>
      </div>
    {:else}
      {#if single}
        <p class="journey">
          <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
          <a href="/mise-en-route">{t('onb.back_to_list')}</a>
        </p>
      {:else if current !== 'done' && current !== null}
        <StepRule {line} name={stepName(current)} total={track.length} done={position} />
      {/if}
      {#if !single}
        <Trail
          items={trail}
          listLabel={t('onb.trail.label')}
          foldLabel={t('onb.trail.fold', { count: trail.length })}
          editLabel={t('admin.wizard.compte.edit')}
          onedit={edit}
        />
      {/if}
      {#if saveFailed}<Say tone="warning" what={t('setup.not_saved')} live="assertive" />{/if}

      {#if current === 'account' && fresh}
        <AccountStep {fresh} oncreated={created} oncheck={read} />
      {:else if current === 'sources'}
        <SourcesStep onnext={(summary) => complete('sources', summary)} onskip={() => skip('sources')} />
      {:else if current === 'reader'}
        <ReaderStep
          onnext={(summary) => complete('reader', summary)}
          onskip={() => skip('reader')}
          onconnected={() => (withFolder = true)}
        />
      {:else if current === 'folder'}
        <AdoptionFlow embedded ondone={(summary) => complete('folder', summary)} />
        <div class="go go--start"><Button variant="ghost" onclick={() => complete('folder', t('onb.skipped'))}>{t('onb.skip')}</Button></div>
      {:else if current === 'shelves'}
        <ShelvesStep
          onnext={(summary) => complete('shelves', summary)}
          onskip={() => skip('shelves')}
          target={askedTarget()}
        />
      {:else if current === 'keyring'}
        <KeyringStep onnext={(summary) => complete('keyring', summary)} onskip={() => skip('keyring')} />
      {:else if current === 'country'}
        <CountryStep onnext={(summary) => complete('country', summary)} onskip={() => skip('country')} />
      {:else if current === 'done'}
        <Ask title={t('onb.done.title', { name: name ?? '' })} why={t('onb.done.why', { count: remaining })} />
        <Say
          tone="success"
          what={t('onb.done.what', { count: finishedCount })}
          how={t('onb.done.how')}
          live="polite"
        />
        <div class="go go--start">
          <div class="go__main">
            <Button href="/" variant="primary" size="lg" iconEnd="right">
              {t('onb.done.library')}
            </Button>
            <Button href="/mise-en-route" variant="ghost">{t('onb.done.list')}</Button>
          </div>
        </div>
      {/if}
    {/if}
  </div>
</main>

<style>
  /* A lone column on the paper: the question in large serif, the answer just under it. */
  .setup {
    display: grid;
    justify-items: center;
  }
  .conv {
    width: min(100%, 40rem);
    display: grid;
    gap: var(--space-5);
  }
  .journey {
    margin: 0;
    font: italic var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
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
  }
  .go--start {
    justify-content: flex-start;
  }
  @media (max-width: 40rem) {
    .go,
    .go__main {
      flex-direction: column-reverse;
      align-items: stretch;
    }
  }
</style>
