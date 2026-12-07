<script lang="ts">
  // The choice of the sources, drawn as the index of a catalogue: one entry per line, its name in
  // the serif, a line of what it is under it, a ruled box at the head that is inked when the entry
  // is chosen. Several can be chosen at once; nothing happens until the person validates. The boxes
  // are real checkboxes (focus, space bar, labels), grouped under a legend.
  export interface Pick {
    id: string;
    title: string;
    note: string;
    /** « à régler », « sans réglage »: what choosing it leads to */
    tag?: string;
  }

  let {
    legend,
    items,
    selected = $bindable([]),
    count
  }: { legend: string; items: readonly Pick[]; selected?: string[]; count: string } = $props();

  function toggle(id: string, on: boolean): void {
    selected = on ? [...selected.filter((s) => s !== id), id] : selected.filter((s) => s !== id);
  }
</script>

<fieldset class="index">
  <legend>{legend}</legend>
  <ul role="list">
    {#each items as item (item.id)}
      <li class:is-picked={selected.includes(item.id)}>
        <label>
          <input
            type="checkbox"
            value={item.id}
            checked={selected.includes(item.id)}
            onchange={(event) => toggle(item.id, event.currentTarget.checked)}
          />
          <span class="entry">
            <span class="entry__title">{item.title}</span>
            <span class="entry__note">{item.note}</span>
          </span>
          {#if item.tag}<span class="entry__tag">{item.tag}</span>{/if}
        </label>
      </li>
    {/each}
  </ul>
  <p class="count" role="status" aria-live="polite">{count}</p>
</fieldset>

<style>
  .index {
    margin: 0;
    padding: 0;
    border: 0;
    display: grid;
    gap: var(--space-2);
  }
  legend {
    padding: 0;
    margin-bottom: var(--space-2);
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    border-top: var(--rule-thick) solid var(--color-ink);
  }
  li {
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  label {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    align-items: start;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-2);
    min-height: var(--target);
    cursor: pointer;
  }
  li:hover {
    background: var(--color-surface-2);
  }
  li.is-picked {
    background: var(--color-accent-soft);
  }
  input {
    appearance: none;
    width: 1.375rem;
    height: 1.375rem;
    margin: 0.125rem 0 0;
    border: 1.5px solid var(--color-ink);
    border-radius: var(--radius-xs);
    background: var(--color-bg);
    display: grid;
    place-content: center;
  }
  input::after {
    content: '';
    width: 0.75rem;
    height: 0.4rem;
    border-left: 2.5px solid var(--color-on-accent);
    border-bottom: 2.5px solid var(--color-on-accent);
    transform: translateY(-1px) rotate(-45deg) scale(0);
    transition: transform var(--dur-1) var(--ease-out);
  }
  input:checked {
    background: var(--color-accent);
    border-color: var(--color-accent);
  }
  input:checked::after {
    transform: translateY(-1px) rotate(-45deg) scale(1);
  }
  input:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .entry {
    display: grid;
    gap: var(--space-1);
    min-width: 0;
  }
  .entry__title {
    font: 600 var(--step-1) / var(--leading-ui) var(--font-text);
    overflow-wrap: anywhere;
  }
  .entry__note {
    color: var(--color-muted);
    max-width: var(--measure);
  }
  .entry__tag {
    font: italic var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
    white-space: nowrap;
    padding-top: var(--space-1);
  }
  .count {
    margin: 0;
    color: var(--color-muted);
    font-style: italic;
  }
  @media (max-width: 40rem) {
    label {
      grid-template-columns: auto minmax(0, 1fr);
    }
    .entry__tag {
      grid-column: 2;
      padding-top: 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    input::after {
      transition: none;
    }
  }
</style>
