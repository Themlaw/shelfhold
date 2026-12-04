<script lang="ts">
  // What a field or a screen has to say, glued to what it explains: what happened, how to get out,
  // the gesture that repairs, and the technical details folded at the end. Never a banner across
  // the page: an error sits under the field it is about, a warning under the sentence it follows.
  import type { Snippet } from 'svelte';
  import Icon from '../atoms/Icon.svelte';
  import TechDetails from './TechDetails.svelte';

  let {
    tone = 'danger',
    what,
    how = null,
    live = 'assertive',
    field = false,
    fix = undefined,
    details = null
  }: {
    tone?: 'danger' | 'warning' | 'success';
    what: string;
    how?: string | null;
    live?: false | 'polite' | 'assertive';
    /** sits under the field it explains, a breath away (the gap is the parent's) */
    field?: boolean;
    /** the gesture that repairs, when there is one beyond what the main button already does */
    fix?: Snippet;
    details?: { label: string; value: string }[] | null;
  } = $props();

  const ICON = { danger: 'alert', warning: 'info', success: 'check' } as const;
  const role = $derived(live === 'assertive' ? 'alert' : live === 'polite' ? 'status' : undefined);
</script>

<div class="say say--{tone}" class:say--field={field} {role}>
  <Icon name={ICON[tone]} />
  <p class="say__what">{what}</p>
  {#if how}<p class="say__how">{how}</p>{/if}
  {#if fix}<div class="say__fix">{@render fix()}</div>{/if}
  {#if details && details.length > 0}
    <TechDetails rows={details} />
  {/if}
</div>

<style>
  .say {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-1) var(--space-3);
    padding: var(--space-3) var(--space-4);
    border-left: var(--rule-thick) solid var(--color-err);
    background: var(--color-err-soft);
    border-radius: 0 var(--radius-xs) var(--radius-xs) 0;
  }
  .say > :global(.icon) {
    grid-row: 1 / span 3;
    margin-top: 0.1rem;
    color: var(--color-err);
    /* drawn thicker than the house icons: on the tinted ground of the refusal, a thin stroke
       reads as if the colour failed the contrast, even when it measures far above 3:1 */
    stroke-width: 2;
  }
  .say__what {
    grid-column: 2;
    margin: 0;
    font-weight: 700;
  }
  .say__how {
    grid-column: 2;
    margin: 0;
  }
  .say__fix {
    grid-column: 2;
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    margin-top: var(--space-2);
  }
  /* the gestures read as links: no padding in front of their text, so it starts where the text
     of the refusal starts (a short label is not centred in its 44 px target either) */
  .say__fix :global(.btn) {
    padding-inline-start: 0;
    justify-content: flex-start;
  }
  .say :global(.tech) {
    grid-column: 2;
    margin-top: var(--space-2);
    /* the folded details take the colour of the refusal: no box of another colour inside it */
    padding: var(--space-1) 0 0;
    background: transparent;
    border: 0;
    border-top: var(--rule-hair) solid var(--color-err);
    border-radius: 0;
  }
  .say--field {
    border-top: var(--rule-hair) solid var(--color-err);
  }
  .say--warning :global(.tech) {
    border-top-color: var(--color-warn);
  }
  .say--warning {
    border-left-color: var(--color-warn);
    background: var(--color-warn-soft);
  }
  .say--warning > :global(.icon) {
    color: var(--color-warn);
  }
  .say--success {
    border-left-color: var(--color-ok);
    background: var(--color-ok-soft);
  }
  .say--success > :global(.icon) {
    color: var(--color-ok);
  }
  .say--success :global(.tech) {
    border-top-color: var(--color-ok);
  }
</style>
