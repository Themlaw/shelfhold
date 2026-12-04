<script lang="ts" module>
  /** One answer already given: its label, what was answered, and whether it is only a receipt. */
  export interface TrailItem {
    id: string;
    label: string;
    value: string;
    /** the answer is not shown (a secret): a check and « Reçu » stand for it */
    ok?: boolean;
  }
</script>

<script lang="ts">
  // The margin of the conversation: the answers already given, each with « Modifier » to go back to
  // its question. Wide on a desk; on a phone it folds into « Vos réponses (2) » that opens on the
  // same list (both are drawn; the width of the screen hides one).
  import Icon from '../atoms/Icon.svelte';

  let {
    items,
    listLabel,
    foldLabel,
    editLabel,
    onedit
  }: {
    items: TrailItem[];
    listLabel: string;
    foldLabel: string;
    editLabel: string;
    onedit: (id: string) => void;
  } = $props();

  const last = $derived(items[items.length - 1] ?? null);
</script>

{#snippet rows(listClass: string)}
  <ol class="trail {listClass}" aria-label={listLabel}>
    {#each items as item (item.id)}
      <li>
        <span class="trail__q">{item.label}</span>
        <span class="trail__a">
          {#if item.ok}
            <span class="trail__ok"><Icon name="check" size="sm" />{item.value}</span>
          {:else}
            {item.value}
          {/if}
        </span>
        <button class="trail__edit" type="button" onclick={() => onedit(item.id)}>
          {editLabel}<span class="visually-hidden"> : {item.label}</span>
        </button>
      </li>
    {/each}
  </ol>
{/snippet}

{#if items.length > 0}
  {@render rows('trail--wide')}
  <details class="trail-fold">
    <summary>
      <Icon name="down" size="sm" />
      {foldLabel}
      {#if last}<span class="trail-fold__last">{last.value}</span>{/if}
    </summary>
    {@render rows('')}
  </details>
{/if}

<style>
  .trail {
    margin: 0;
    padding: 0;
    list-style: none;
    display: grid;
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .trail li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: var(--space-1) var(--space-4);
    align-items: baseline;
    padding: var(--space-2) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .trail__q {
    grid-column: 1;
    font: italic var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
  .trail__a {
    grid-column: 1;
    font-weight: 700;
    overflow-wrap: anywhere;
  }
  .trail__ok {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
  }
  .trail__ok :global(.icon) {
    color: var(--color-ok);
  }
  .trail__edit {
    grid-column: 2;
    grid-row: 1 / span 2;
    align-self: center;
    min-height: var(--target);
    padding: 0;
    border: 0;
    background: none;
    cursor: pointer;
    color: var(--color-accent-text);
    font-size: var(--step--1);
    text-decoration: underline;
    text-underline-offset: 0.18em;
  }
  .trail__edit:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  /* wide: the label and the answer sit on one line, the rule reads like a table of contents */
  .trail--wide li {
    grid-template-columns: 11rem minmax(0, 1fr) auto;
    align-items: center;
    padding: var(--space-1) 0;
  }
  .trail--wide .trail__q,
  .trail--wide .trail__a,
  .trail--wide .trail__edit {
    grid-column: auto;
    grid-row: auto;
  }
  /* the fold of a phone */
  .trail-fold {
    display: none;
    border-top: var(--rule-hair) solid var(--color-rule);
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .trail-fold summary {
    min-height: var(--target);
    display: flex;
    align-items: center;
    gap: var(--space-2);
    cursor: pointer;
    font-weight: 700;
  }
  .trail-fold summary :global(.icon) {
    color: var(--color-accent-text);
    transition: transform var(--dur-2) var(--ease-out);
  }
  .trail-fold[open] summary :global(.icon) {
    transform: rotate(180deg);
  }
  .trail-fold__last {
    margin-left: auto;
    min-width: 0;
    max-width: 55%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font: italic 400 var(--step--1) / 1 var(--font-text);
    color: var(--color-muted);
  }
  .trail-fold[open] .trail-fold__last {
    display: none;
  }
  .trail-fold .trail {
    margin-bottom: var(--space-2);
  }
  @media (max-width: 40rem) {
    .trail--wide {
      display: none;
    }
    .trail-fold {
      display: block;
    }
  }
</style>
