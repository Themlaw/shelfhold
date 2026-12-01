<script lang="ts">
  // The shelf: volumes (SeriesCard) standing side by side on one continuous shelf rule. A grid
  // that fills the width (6 to 8 volumes at 1440, two on a phone); `row` keeps one row that
  // scrolls sideways with a snap (« Also reading »), `child` gives larger covers. An optional
  // heading and a « see all » link make it a section of a screen.
  import { onMount, type Snippet } from 'svelte';

  let {
    label,
    row = false,
    child = false,
    busy = false,
    children
  }: {
    /** the accessible name of the list (the heading of the section when there is one) */
    label: string;
    row?: boolean;
    child?: boolean;
    /** the volumes are loading: said to assistive technology */
    busy?: boolean;
    children: Snippet;
  } = $props();

  // A shelf is one stop of the Tab key, not one per cover: the covers are crossed with the arrow
  // keys (a roving tabindex). Up and down go to the cover of the row above or below.
  let shelf: HTMLElement;
  let active: HTMLElement | null = null;
  const covers = () => [...shelf.querySelectorAll<HTMLElement>('a.volume__link')];

  function settle(): void {
    const all = covers();
    if (!active || !all.includes(active)) active = all[0] ?? null;
    for (const link of all) link.tabIndex = link === active ? 0 : -1;
  }

  onMount(() => {
    settle();
    const watch = new MutationObserver(settle);
    watch.observe(shelf, { childList: true, subtree: true });
    return () => watch.disconnect();
  });

  /** The cover above or below `from`: the nearest row in that direction, then the nearest column. */
  function across(all: HTMLElement[], from: HTMLElement, step: 1 | -1): HTMLElement | null {
    const here = from.getBoundingClientRect();
    const rows = all
      .map((link) => ({ link, box: link.getBoundingClientRect() }))
      .filter(({ box }) => (step === 1 ? box.top > here.top + 1 : box.top < here.top - 1));
    if (rows.length === 0) return null;
    const nearest = rows.reduce((best, row) => (Math.abs(row.box.top - here.top) < Math.abs(best - here.top) ? row.box.top : best), rows[0]!.box.top);
    const line = rows.filter(({ box }) => Math.abs(box.top - nearest) <= 1);
    return line.reduce((best, row) => (Math.abs(row.box.left - here.left) < Math.abs(best.box.left - here.left) ? row : best)).link;
  }

  function keys(event: KeyboardEvent): void {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const from = event.target instanceof Element ? event.target.closest<HTMLElement>('a.volume__link') : null;
    if (!from) return;
    const all = covers();
    const at = all.indexOf(from);
    let to: HTMLElement | null | undefined;
    if (event.key === 'ArrowRight') to = all[at + 1];
    else if (event.key === 'ArrowLeft') to = all[at - 1];
    else if (event.key === 'ArrowDown') to = across(all, from, 1);
    else if (event.key === 'ArrowUp') to = across(all, from, -1);
    else if (event.key === 'Home') to = all[0];
    else if (event.key === 'End') to = all[all.length - 1];
    else return;
    if (!to) return; // nothing further that way: the key keeps its own use (scrolling)
    event.preventDefault();
    active = to;
    settle();
    to.focus();
  }

  function focused(event: FocusEvent): void {
    const link = event.target instanceof Element ? event.target.closest<HTMLElement>('a.volume__link') : null;
    if (!link || link === active) return;
    active = link;
    settle();
  }
</script>

<!-- a list of volumes: role="list" because Safari drops the role of a styled list -->
<!-- the arrow keys of the covers it holds -->
<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div bind:this={shelf} onkeydown={keys} onfocusin={focused} data-roving class="shelf" class:shelf--row={row} class:shelf--child={child} role="list" aria-label={label} aria-busy={busy || undefined}>
  {@render children()}
</div>

<style>
  .shelf {
    --min: var(--cover-min);
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(var(--min), 1fr));
    column-gap: 0;
    row-gap: var(--space-6);
    margin: 0;
    padding: 0;
  }
  .shelf--child {
    --min: var(--cover-min-kid);
  }
  .shelf--row {
    grid-template-columns: none;
    grid-auto-flow: column;
    grid-auto-columns: minmax(var(--min), 11rem);
    overflow-x: auto;
    overscroll-behavior-x: contain;
    scroll-snap-type: x mandatory;
    padding-bottom: var(--space-3);
  }
  .shelf > :global(*) {
    min-width: 0;
  }
  .shelf--row > :global(*) {
    scroll-snap-align: start;
  }
</style>
