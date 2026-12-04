<script lang="ts">
  // The technical details of a failure, folded behind a real disclosure (a chevron, a label that
  // reads like a link), as the last thing to look at, never the first: what the person reports is
  // the sentence above, this is what a report asks for. The values are set by the caller; they are
  // never raw bodies, only stable codes and identifiers.
  import { t } from '#lib/i18n/index.ts';
  import Icon from '../atoms/Icon.svelte';

  let {
    rows,
    label = t('ui.alert.technical_details')
  }: { rows: { label: string; value: string }[]; label?: string } = $props();
</script>

<details class="tech">
  <summary><Icon name="down" size="sm" />{label}</summary>
  <dl class="tech__rows">
    {#each rows as row (row.label)}
      <div class="tech__row">
        <dt>{row.label}</dt>
        <dd>{row.value}</dd>
      </div>
    {/each}
  </dl>
</details>

<style>
  .tech {
    margin-top: var(--space-2);
    padding: var(--space-1) var(--space-3);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-xs);
    font-size: var(--step--1);
  }
  .tech summary {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--target);
    cursor: pointer;
    color: var(--color-accent-text);
    font-weight: 500;
  }
  .tech summary :global(.icon) {
    transition: transform var(--dur-2) var(--ease-out);
  }
  .tech[open] summary :global(.icon) {
    transform: rotate(180deg);
  }
  .tech summary:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .tech__rows {
    margin: 0 0 var(--space-2);
    display: grid;
    gap: var(--space-1);
  }
  .tech__row {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-1) var(--space-3);
  }
  .tech__row dt {
    color: var(--color-muted);
  }
  .tech__row dd {
    margin: 0;
    font-family: var(--font-mono);
    overflow-wrap: anywhere;
  }
</style>
