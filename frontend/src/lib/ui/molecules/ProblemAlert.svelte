<script lang="ts" module>
  import { isForbidden, needsSession } from '#lib/triage.ts';

  export type BlockKind = 'forbidden' | 'signed-out';

  /** The refusal of the session or of the role an error answer stands for, or null. */
  export function blockKind(error: unknown): BlockKind | null {
    if (isForbidden(error)) return 'forbidden';
    if (needsSession(error)) return 'signed-out';
    return null;
  }

  /** The refusal a problem view tells (status 403 or 401, or the code `forbidden`), or null. */
  export function refusalOf(problem: { code: string | null; status?: number | null }): BlockKind | null {
    return blockKind({ status: problem.status ?? undefined, code: problem.code ?? undefined });
  }
</script>

<script lang="ts">
  // What the server refused, told by the interface: the problem it wrote (title, cause, action and
  // the request id to report), never its raw body. A refusal of the session (401) or of the role
  // (403) is a block of its own, with its drawing, so it is not read as a fault of the screen.
  import { page } from '$app/state';
  import { t } from '#lib/i18n/index.ts';
  import { signInHref } from '#lib/session.ts';
  import type { ProblemView } from '#lib/problems.ts';
  import Button from '../atoms/Button.svelte';
  import Alert from './Alert.svelte';
  import ErrorState from './ErrorState.svelte';

  let {
    problem,
    kind = null,
    level = 2,
    note = null,
    onretry,
    child = undefined
  }: {
    problem: ProblemView;
    /** a refusal of what the screen is about, told as a block (`refusalOf(problem)`); left out, an alert */
    kind?: BlockKind | null;
    level?: 2 | 3 | 4;
    /** a sentence of the screen, before what the server said */
    note?: string | null;
    /** a way out for a read that can be tried again */
    onretry?: () => void;
    /** a child profile never sees the technical details */
    child?: boolean;
  } = $props();

  const isChild = $derived(child ?? (page?.data?.user?.role === 'child'));
</script>

{#snippet retry()}
  {#if onretry}<Button size="sm" icon="refresh" onclick={onretry}>{t('error.retry')}</Button>{/if}
{/snippet}

{#snippet way()}
  {#if kind === 'signed-out'}
    <Button href={signInHref(page.url.pathname)} variant="primary" icon="key" data-sveltekit-reload>{t('ui.account.sign_in')}</Button>
  {:else if kind === 'forbidden'}
    <Button href="/" icon="home">{t('error.back_home')}</Button>
  {/if}
  {@render retry()}
{/snippet}
{#if kind}
  <ErrorState
    kind={kind}
    headingLevel={2}
    title={kind === 'forbidden' ? t('error.forbidden.title') : t('error.signed_out.title')}
    actions={way}
  >
    <p>{kind === 'forbidden' ? t('error.forbidden.body') : t('error.signed_out.body')}</p>
    {#if !isChild && (problem.status || problem.requestId)}
      <details class="problem__details">
        <summary>{t('ui.alert.technical_details')}</summary>
        <p>{t('error.code', { status: problem.status ?? (kind === 'forbidden' ? 403 : 401) })}</p>
        {#if problem.requestId}<p>{t('ui.alert.incident')} <code>{problem.requestId}</code></p>{/if}
      </details>
    {/if}
  </ErrorState>
{:else}
  <Alert tone="danger" title={problem.title} live="assertive" headingLevel={level} actions={onretry ? retry : undefined}>
    {#if note}<p>{note}</p>{/if}
    {#if problem.cause}<p>{problem.cause}</p>{/if}
    {#if problem.action}<p>{problem.action}</p>{/if}
    {#if !isChild && (problem.code || problem.status || problem.requestId)}
      <details class="problem__details">
        <summary>{t('ui.alert.technical_details')}</summary>
        {#if problem.code}<p class="problem__code"><code>{problem.code}</code></p>{/if}
        {#if problem.status}<p>{t('error.code', { status: problem.status })}</p>{/if}
        {#if problem.requestId}<p>{t('ui.alert.incident')} <code>{problem.requestId}</code></p>{/if}
      </details>
    {/if}
  </Alert>
{/if}

<style>
  /* the stable code of the problem (EF-UX-003): to be read out in a report */
  .problem__code code {
    font-family: var(--font-mono);
    font-size: var(--step--1);
    color: var(--color-muted);
    overflow-wrap: anywhere;
  }
  .problem__details {
    margin-top: var(--space-2);
    font-size: var(--step--1);
    color: var(--color-muted);
  }
  .problem__details summary {
    cursor: pointer;
  }
</style>
