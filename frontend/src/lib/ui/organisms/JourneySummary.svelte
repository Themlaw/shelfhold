<script lang="ts" module>
  /** The state of a step of the journey, as the summary tells it: a word and an icon, never a
   * colour alone. `current` is the step the person is on; `later` is one they set aside. */
  export type SummaryState = 'done' | 'chosen' | 'current' | 'todo' | 'later';

  export interface SummaryStep {
    id: string;
    title: string;
    state: SummaryState;
    /** the word said next to the state (« Fait », « En cours »…) */
    stateLabel: string;
    /** null: the step is made where the person already is (no screen to open) */
    href?: string | null;
  }
</script>

<script lang="ts">
  // The « Sommaire » of the journey: a table of contents with leading dots, the state of every
  // step at its right, and the count at its foot. On a desk it stands in the margin, sticky; on a
  // phone it folds into a banner (where the person stands, the count, a small graduated rule) that
  // opens on the same table.
  import Icon from '../atoms/Icon.svelte';

  let {
    steps,
    title,
    folio = null,
    count,
    foot = null,
    barTitle,
    barSub = null,
    navLabel
  }: {
    steps: SummaryStep[];
    title: string;
    folio?: string | null;
    count: string;
    foot?: string | null;
    barTitle: string;
    barSub?: string | null;
    navLabel: string;
  } = $props();

  const ICON: Record<SummaryState, 'check' | 'bookmark' | 'clock' | null> = {
    done: 'check',
    chosen: 'check',
    current: 'bookmark',
    todo: null,
    later: 'clock'
  };
</script>

<details class="summary" open>
  <summary class="summary__bar">
    <span class="summary__bar-main">
      <span class="summary__bar-line">{barTitle}</span>
      {#if barSub}<span class="summary__bar-sub">{barSub}</span>{/if}
      <span class="ticks" aria-hidden="true">
        {#each steps as step (step.id)}
          <i
            class:is-done={step.state === 'done' || step.state === 'chosen'}
            class:is-current={step.state === 'current'}
          ></i>
        {/each}
      </span>
    </span>
    <Icon name="down" size="sm" />
  </summary>
  <nav class="summary__inner" aria-label={navLabel}>
    <p class="summary__head">
      <span>{title}</span>
      {#if folio}<span class="summary__folio">{folio}</span>{/if}
    </p>
    <ol class="summary__list">
      {#each steps as step, i (step.id)}
        <li class="is-{step.state}">
          {#if step.href}
            <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
            <a class="summary__row" href={step.href} aria-current={step.state === 'current' ? 'step' : undefined}>
              <span class="summary__num">{i + 1}</span>
              <span class="summary__name">{step.title}</span>
              <span class="summary__state">
                {#if ICON[step.state]}<Icon name={ICON[step.state]!} size="sm" />{/if}
                {step.stateLabel}
              </span>
            </a>
          {:else}
            <span class="summary__row" aria-current={step.state === 'current' ? 'step' : undefined}>
              <span class="summary__num">{i + 1}</span>
              <span class="summary__name">{step.title}</span>
              <span class="summary__state">
                {#if ICON[step.state]}<Icon name={ICON[step.state]!} size="sm" />{/if}
                {step.stateLabel}
              </span>
            </span>
          {/if}
        </li>
      {/each}
    </ol>
    <div class="summary__foot">
      <p class="summary__count">{count}</p>
      {#if foot}<p>{foot}</p>{/if}
    </div>
  </nav>
</details>

<style>
  /* the banner of a phone: hidden on a desk, where the table stands open in the margin */
  .summary__bar {
    display: none;
  }
  .summary__head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-3);
    margin: 0 0 var(--space-3);
    font: 600 var(--step-1) / 1.2 var(--font-text);
  }
  .summary__folio {
    font: italic 400 var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
  .summary__list {
    margin: 0;
    padding: 0;
    list-style: none;
    border-top: var(--rule-thick) solid var(--color-ink);
  }
  .summary__list > li {
    position: relative;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .summary__row {
    display: grid;
    grid-template-columns: 1.75rem minmax(0, 1fr) auto;
    gap: var(--space-2);
    align-items: baseline;
    padding: var(--space-2) var(--space-2) var(--space-2) 0;
    color: inherit;
    text-decoration: none;
  }
  a.summary__row:hover {
    background: var(--color-surface);
    text-decoration: none;
  }
  .summary__row:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: -2px;
  }
  .summary__num {
    font: italic 600 var(--step-05) / 1 var(--font-text);
    font-variant-numeric: oldstyle-nums;
    color: var(--color-muted);
    text-align: right;
  }
  .summary__name {
    display: flex;
    align-items: baseline;
    gap: var(--space-2);
    min-width: 0;
    font: var(--step-05) / 1.25 var(--font-text);
  }
  /* the leading dots of a table of contents */
  .summary__name::after {
    content: '';
    flex: 1 1 0.75rem;
    min-width: 0.75rem;
    border-bottom: var(--rule-mid) dotted var(--color-rule-strong);
    transform: translateY(-0.25em);
  }
  .summary__state {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    font: var(--step--1) / 1.2 var(--font-ui);
    color: var(--color-muted);
    white-space: nowrap;
  }
  .summary__state :global(.icon) {
    width: 0.9rem;
    height: 0.9rem;
  }
  .is-done .summary__state,
  .is-chosen .summary__state {
    color: var(--color-ok);
  }
  .is-current .summary__state {
    color: var(--color-accent-text);
    font-weight: 700;
  }
  .is-later .summary__state {
    font-style: italic;
  }
  .is-done .summary__name,
  .is-later .summary__name {
    color: var(--color-muted);
  }
  .is-current .summary__row {
    background: var(--color-surface);
  }
  .is-current .summary__name {
    font-weight: 700;
  }
  .is-current .summary__num {
    color: var(--color-accent-text);
  }
  /* the bookmark ribbon of the step in hand, hanging in the margin */
  .is-current::before {
    content: '';
    position: absolute;
    left: var(--space-2);
    top: 0;
    width: 0.5rem;
    height: 1.9rem;
    background: var(--color-accent);
  }
  .summary__foot {
    margin-top: var(--space-4);
    display: grid;
    gap: var(--space-2);
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  .summary__foot p {
    max-width: 30ch;
    margin: 0;
  }
  .summary__count {
    font-family: var(--font-text);
    font-size: var(--step-0);
    color: var(--color-ink);
  }
  .ticks {
    display: inline-flex;
    gap: var(--space-1);
  }
  .ticks i {
    display: block;
    width: 1.1rem;
    height: var(--space-1);
    background: var(--color-rule);
    border-radius: var(--radius-xs);
  }
  .ticks i.is-done {
    background: var(--color-muted);
  }
  .ticks i.is-current {
    background: var(--color-accent);
  }

  /* the phone: the table becomes a folded banner */
  @media (max-width: 59.99rem) {
    .summary {
      background: var(--color-surface);
      border: var(--rule-hair) solid var(--color-rule-strong);
      border-top: var(--rule-thick) solid var(--color-ink);
      border-radius: var(--radius-xs);
    }
    .summary__bar {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: var(--space-1) var(--space-3);
      align-items: center;
      min-height: 3.5rem;
      padding: var(--space-3) var(--space-4);
      cursor: pointer;
      list-style: none;
    }
    .summary__bar::-webkit-details-marker {
      display: none;
    }
    .summary__bar:focus-visible {
      outline: 2px solid var(--color-focus);
      outline-offset: -2px;
    }
    .summary__bar-main {
      display: grid;
      gap: var(--space-1);
      min-width: 0;
    }
    .summary__bar-line {
      font: 700 var(--step-0) / 1.25 var(--font-ui);
    }
    .summary__bar-sub {
      font: italic var(--step--1) / 1.3 var(--font-text);
      color: var(--color-muted);
    }
    .summary__bar :global(.icon) {
      transition: transform var(--dur-2) var(--ease-out);
    }
    .summary[open] .summary__bar :global(.icon) {
      transform: rotate(180deg);
    }
    .summary[open] .summary__bar {
      border-bottom: var(--rule-hair) solid var(--color-rule);
    }
    .summary__inner {
      padding: var(--space-4);
    }
    .summary__head {
      display: none;
    }
    .summary__list {
      border-top-width: var(--rule-hair);
    }
  }

  /* the desk: the table stands in the margin, sticky; the banner is gone */
  @media (min-width: 60rem) {
    .summary {
      position: sticky;
      top: calc(var(--header-h) + var(--space-5));
      min-width: 0;
    }
  }
</style>
