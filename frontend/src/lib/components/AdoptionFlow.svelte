<script lang="ts">
  // The adoption of a library Kavita already has (EF-EXP-045, EF-EXP-060; M4 L36), asked as the
  // connection is: one question at a time where there is a choice (which Kavita, when several are
  // connected), then a calm summary of what would be adopted, and nothing written until it is
  // confirmed on exactly what was shown. The reading of the library is a task that can take
  // minutes: the screen says so and stays calm. Each archive of the library comes from outside:
  // its first page is read by the decode worker and a file whose page or archive was refused is
  // listed "to check"; it is adopted as it is and never touched. All text from the server (paths,
  // codes) is shown as text, never as markup; an admin session only.
  import { onMount } from 'svelte';
  import { wizardAdoptionConfirm, wizardState } from '#lib/api/index.ts';
  import { previewAdoption } from '#lib/adoption.ts';
  import type { WizardDestinationOut, WizardPreviewOut } from '#lib/api/types.gen.ts';
  import { listTargets } from '#lib/admin/api.ts';
  import { targetLabel, type TargetRow } from '#lib/admin/readers.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import Say from '#lib/ui/molecules/Say.svelte';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { hasMessage, t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, needsSession, problemOf } from '#lib/triage.ts';

  let {
    embedded = false,
    ondone
  }: {
    /** inside the onboarding: nothing sends the person to another page, and the end is « Continuer » */
    embedded?: boolean;
    ondone?: (summary: string) => void;
  } = $props();

  const askLevel = $derived(embedded ? 1 : 3);

  let destinations = $state<WizardDestinationOut[]>([]);
  let readers = $state<Record<string, TargetRow>>({});
  let destination = $state('');
  let loaded = $state(false);
  let preview = $state<WizardPreviewOut | null>(null);
  let adopted = $state<number | null>(null);
  let problem = $state<ProblemView | null>(null);
  let signedOut = $state(false);
  let busy = $state(false);
  let waiting = $state(false); // the preview is a task: it can take minutes
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const reason = (code: string): string => {
    const key = `adoption.reason.${code}`;
    return hasMessage(key) ? t(key) : t('adoption.reason.other');
  };
  /** The technical details of a refusal, for a report. */
  const problemDetails = (view: ProblemView): { label: string; value: string }[] | null => {
    const rows: { label: string; value: string }[] = [];
    if (view.code) rows.push({ label: t('ui.tech.code'), value: view.code });
    if (view.status) rows.push({ label: t('ui.tech.status'), value: String(view.status) });
    if (view.requestId) rows.push({ label: t('ui.tech.request'), value: view.requestId });
    return rows.length > 0 ? rows : null;
  };

  /** Run an action; a stale password is asked in place and the action runs again after. */
  async function guarded(action: () => Promise<void>): Promise<void> {
    busy = true;
    problem = null;
    try {
      await action();
    } catch (error) {
      if (needsReauth(error)) {
        retry = action;
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      } else if (needsSession(error)) {
        signedOut = true;
      } else {
        problem = problemView(error);
      }
    } finally {
      busy = false;
    }
  }

  const load = () =>
    guarded(async () => {
      const { data } = await wizardState({ throwOnError: true });
      destinations = data.destinations;
      destination = destinations[0]?.id ?? '';
      loaded = true;
      // the selector never shows a raw id: the name of the reader when the server has it (a
      // failure of this call only costs the names, the page works all the same)
      try {
        const rows = await listTargets();
        readers = Object.fromEntries(rows.items.map((row) => [row.id, row]));
      } catch {
        readers = {};
      }
    });

  /** The name a person gave their reader, or its kind, never a raw id. */
  const labelOf = (item: WizardDestinationOut): string => {
    const row = readers[item.target_id];
    return row ? targetLabel(row) : item.id;
  };

  onMount(load);

  const look = () =>
    guarded(async () => {
      adopted = null;
      waiting = true;
      try {
        preview = await previewAdoption({ destination_id: destination }, headers());
      } finally {
        waiting = false;
      }
    });

  const adopt = () =>
    guarded(async () => {
      if (!preview) return;
      const { data } = await wizardAdoptionConfirm({
        headers: headers(),
        body: {
          destination_id: destination,
          fingerprint: preview.fingerprint,
          library_ref: preview.library_ref
        },
        throwOnError: true
      });
      adopted = data.adopted_files;
      preview = null;
    });

  async function afterReauth(): Promise<void> {
    const again = retry;
    retry = null;
    reauthMethods = null;
    if (again) await guarded(again);
  }

  function cancelReauth(): void {
    retry = null;
    reauthMethods = null;
  }
</script>

{#if signedOut}
  <Alert tone="warning" title={t('admin.wizard.signed_out')} live="assertive">
    {#snippet actions()}
      <Button href="/login" data-sveltekit-reload>{t('admin.wizard.login')}</Button>
    {/snippet}
  </Alert>
{:else}
  <div class="stack">
    {#if reauthMethods}
      <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={cancelReauth} />
    {/if}

    {#if !loaded}
      <div aria-busy="true">
        <p class="visually-hidden" role="status">{t('adoption.loading')}</p>
        <Skeleton shape="block" /><Skeleton short />
      </div>
    {:else if destinations.length === 0}
      <!-- no Kavita to adopt from: the way out is to connect one first -->
      <Ask level={askLevel} title={t('adoption.empty.title')} why={t('adoption.empty.why')} />
      {#if !embedded}
        <div class="go go--start">
          <div class="go__main">
            <Button href="/reglages/destinations/ajouter?kind=kavita" variant="primary" size="lg" iconEnd="right">
              {t('adoption.empty.connect')}
            </Button>
            <Button href="/reglages" variant="ghost">{t('adoption.empty.back')}</Button>
          </div>
        </div>
      {/if}
    {:else if adopted !== null}
      <!-- done: what was adopted, and that no file was touched -->
      <Ask level={askLevel} title={t('adoption.adopted', { count: adopted })} />
      <Say tone="success" what={t('adoption.done.what')} how={t('adoption.done.how')} live="polite" />
      <div class="go go--start">
        <div class="go__main">
          {#if embedded}
            <Button variant="primary" size="lg" iconEnd="right" onclick={() => ondone?.(t('adoption.adopted', { count: adopted ?? 0 }))}>
              {t('onb.continue')}
            </Button>
          {:else}
            <Button href="/mise-en-route" variant="primary" size="lg" iconEnd="right">
              {t('adoption.done.go_setup')}
            </Button>
            <Button href="/reglages" variant="ghost">{t('adoption.done.go_settings')}</Button>
          {/if}
        </div>
      </div>
    {:else if waiting}
      <!-- the reading of the library is a task: the title says what happens, one sentence
           says how long it can take, nothing is said twice -->
      <Ask level={askLevel} title={t('adoption.wait.title')} />
      <div class="wait" role="status" aria-live="polite">
        <span class="spinner" aria-hidden="true"></span>
        <p>{t('adoption.waiting')}</p>
      </div>
    {:else}
      <Ask
        level={askLevel}
        title={preview
          ? t('adoption.q.confirm')
          : destinations.length > 1
            ? t('adoption.q.multi.title')
            : t('adoption.q.one.title')}
        why={preview ? null : t('adoption.explain')}
      />
      {#if !preview}
        <!-- how each file is examined: the technical words live folded, the main text stays plain -->
        <details class="aside">
          <summary><Icon name="down" size="sm" />{t('adoption.exam_title')}</summary>
          <p class="aside__body">{t('adoption.exam_help')}</p>
        </details>
      {/if}
      {#if destinations.length > 1}
        <div class="answer">
          <Field label={t('adoption.destination')}>
            {#snippet children(control)}
              <Select
                {...control}
                bind:value={destination}
                onchange={() => (preview = null)}
                options={destinations.map((item) => ({ value: item.id, label: labelOf(item) }))}
              />
            {/snippet}
          </Field>
        </div>
      {/if}
      {#if preview}
        <!-- the calm summary of what would be adopted: the figures first, the files to check by
             their name, and the formats this release does not examine folded at the end -->
        <section class="summary" aria-label={t('adoption.preview')}>
          <div class="figures">
            <div><b>{preview.series}</b><span>{t('adoption.figures.series')}</span></div>
            <div><b>{preview.files}</b><span>{t('adoption.figures.files')}</span></div>
          </div>
          {#if preview.child_library}
            <Say tone="warning" what={t('adoption.child_library')} live="polite" />
          {/if}
          {#if preview.to_check.length > 0}
            <section aria-labelledby="to-check-title">
              <h3 id="to-check-title">{t('adoption.to_check_title', { count: preview.to_check.length })}</h3>
              <p class="muted">{t('adoption.to_check_explain')}</p>
              <ul class="entries">
                {#each preview.to_check as item (item.path)}
                  <li class="check"><code>{item.path}</code> : {reason(item.reason)}</li>
                {/each}
              </ul>
            </section>
          {/if}
          <details class="aside">
            <summary><Icon name="down" size="sm" />{t('adoption.not_probed_title')}</summary>
            <p class="aside__body">{t('adoption.not_probed')}</p>
          </details>
        </section>
      {/if}
      {#if problem}
        <Say what={problem.title} how={[problem.cause, problem.action].filter(Boolean).join(' ') || null} details={problemDetails(problem)}>
          {#snippet fix()}
            <Button size="sm" variant="ghost" icon="refresh" onclick={() => (preview ? adopt() : look())}>
              {t(preview ? 'adoption.adopt' : 'adoption.preview')}
            </Button>
          {/snippet}
        </Say>
      {/if}
      <!-- while a refusal is said, its own gesture is the only one: the button of the foot
           never repeats it, and the foot leaves with it when it has nothing left to hold -->
      {#if !problem || (preview && destinations.length > 1)}
        <div class="go">
          {#if preview && destinations.length > 1}
            <Button variant="ghost" icon="undo" onclick={() => (preview = null)}>
              {t('adoption.back')}
            </Button>
          {/if}
          {#if !problem}
            <div class="go__main">
              {#if preview}
                <Button variant="primary" size="lg" icon="inbox" loading={busy} onclick={adopt}>
                  {t('adoption.adopt')}
                </Button>
              {:else}
                <Button variant="primary" size="lg" icon="eye" loading={busy} onclick={look}>
                  {t('adoption.preview')}
                </Button>
              {/if}
            </div>
          {/if}
        </div>
      {/if}
    {/if}
  </div>
{/if}


<style>
  .stack {
    display: grid;
    gap: var(--space-5);
  }
  .answer {
    display: grid;
    gap: var(--space-4);
  }
  /* the calm summary: the figures in large numbers, the files to check by their name */
  .summary {
    display: grid;
    gap: var(--space-4);
    padding: var(--space-5);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule);
    border-top: var(--rule-thick) solid var(--color-ink);
    border-radius: 0 0 var(--radius-md) var(--radius-md);
    box-shadow: var(--shadow-2);
  }
  .figures {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-5);
  }
  .figures b {
    display: block;
    font: 500 var(--step-3) / var(--leading-tight) var(--font-text);
    font-variant-numeric: tabular-nums;
  }
  .figures span {
    color: var(--color-muted);
  }
  .summary h3 {
    margin: 0 0 var(--space-2);
    font-size: var(--step-1);
  }
  .muted {
    margin: 0 0 var(--space-3);
    color: var(--color-muted);
  }
  .check {
    padding: var(--space-2) 0;
    overflow-wrap: anywhere;
  }
  .check code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
  }
  /* the formats this release does not examine, folded: the words of the formats never sit in the
     main text; no rule of its own inside the summary, which already carries one */
  .aside {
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
    margin: 0;
    max-width: var(--measure);
    color: var(--color-muted);
  }
  /* the wait, then the foot: one gesture at a time */
  .wait {
    display: flex;
    align-items: flex-start;
    gap: var(--space-3);
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    background: var(--color-surface);
  }
  .wait p {
    margin: 0;
    color: var(--color-muted);
  }
  .spinner {
    flex: none;
    width: 1.5rem;
    height: 1.5rem;
    border: var(--rule-mid) solid var(--color-rule-strong);
    border-top-color: var(--color-accent);
    border-radius: var(--radius-pill);
    animation: turn 1s linear infinite;
  }
  @keyframes turn {
    to {
      transform: rotate(360deg);
    }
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
    margin-left: auto;
  }
  .go--start {
    justify-content: flex-start;
  }
  .go--start .go__main {
    margin-left: 0;
  }
  @media (max-width: 40rem) {
    .go,
    .go__main {
      flex-direction: column-reverse;
      align-items: stretch;
    }
    .go__main {
      margin-left: 0;
    }
  }
</style>
