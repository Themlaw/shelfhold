<script lang="ts">
  // A search form (role="search"): a magnifier, a field with a hidden label, and, on a wide
  // screen, the « / » key that focuses it. Submitting calls `onsearch` with the trimmed text, or
  // follows `action` (a GET form) when there is no handler.
  import { t } from '#lib/i18n/index.ts';
  import Icon from '../atoms/Icon.svelte';
  import IconButton from '../atoms/IconButton.svelte';

  let {
    value = $bindable(''),
    label,
    placeholder,
    action,
    name = 'q',
    size = 'md',
    shortcut = false,
    showLabel = false,
    focusOnOpen = false,
    onsearch,
    class: className = ''
  }: {
    value?: string;
    label: string;
    placeholder?: string;
    action?: string;
    name?: string;
    size?: 'md' | 'lg';
    /** listen to « / » anywhere on the page to focus the field */
    shortcut?: boolean;
    /** the label is written above the field, like the other fields of a toolbar (else it is for assistive technology only) */
    showLabel?: boolean;
    /** the field has the focus when the screen opens (a screen whose one job is this search) */
    focusOnOpen?: boolean;
    onsearch?: (query: string) => void;
    class?: string;
  } = $props();

  const id = $props.id();
  let input = $state<HTMLInputElement | null>(null);

  let focused = false;
  $effect(() => {
    if (focusOnOpen && input && !focused) {
      focused = true; // once: a later render never takes the focus back
      input.focus();
    }
  });

  function submit(event: SubmitEvent): void {
    if (!onsearch) return;
    event.preventDefault();
    onsearch(value.trim());
  }

  /** The cross of the field: the one the browser draws cannot be reached with the keyboard. */
  function clear(): void {
    value = '';
    input?.focus();
  }

  function key(event: KeyboardEvent): void {
    if (!shortcut || event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target as HTMLElement | null;
    if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
    event.preventDefault();
    input?.focus();
  }
</script>

<svelte:window onkeydown={key} />

{#if showLabel}
  <div class="search-field">
    <label class="search-field__label" for="search-{id}">{label}</label>
    {@render bar()}
  </div>
{:else}
  {@render bar()}
{/if}

{#snippet bar()}
<form class="search search--{size} {className}" role="search" {action} method="get" onsubmit={submit}>
  <Icon name="search" />
  {#if !showLabel}<label class="visually-hidden" for="search-{id}">{label}</label>{/if}
  <input
    bind:this={input}
    bind:value
    id="search-{id}"
    {name}
    type="search"
    class="search__input"
    {placeholder}
    autocomplete="off"
    enterkeyhint="search"
  />
  {#if value !== ''}
    <IconButton class="search__clear" icon="x" label={t('ui.search.clear')} onclick={clear} />
  {:else if shortcut}<span class="search__key" aria-hidden="true" title={t('ui.search.shortcut')}>/</span>{/if}
</form>
{/snippet}

<style>
  .search-field {
    display: grid;
    gap: var(--space-2);
  }
  .search-field__label {
    font-weight: 700;
  }
  .search {
    position: relative;
    display: flex;
    align-items: center;
    min-width: 0;
  }
  .search > :global(.icon) {
    position: absolute;
    left: var(--space-3);
    color: var(--color-muted);
    pointer-events: none;
  }
  .search__input {
    width: 100%;
    min-height: var(--target);
    padding: var(--space-2) var(--space-7) var(--space-2) calc(var(--space-3) * 2 + 1.25rem);
    font: var(--step-0) / var(--leading-ui) var(--font-ui);
    color: var(--color-ink);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule-strong);
    border-radius: var(--radius-pill);
  }
  .search__input::placeholder {
    color: var(--color-subtle);
    font-style: italic;
    opacity: 1;
  }
  .search__input:hover {
    border-color: var(--color-ink);
  }
  .search__input:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 0;
    border-color: var(--color-focus);
  }
  .search--lg .search__input {
    min-height: 3.25rem;
    font-size: var(--step-1);
  }
  /* the browser's own cross is replaced by a button the keyboard reaches */
  .search__input::-webkit-search-cancel-button {
    appearance: none;
    display: none;
  }
  .search :global(.search__clear) {
    position: absolute;
    right: var(--space-1);
  }
  .search__key {
    position: absolute;
    right: var(--space-3);
    min-width: 1.6em;
    padding: 0 var(--space-1);
    text-align: center;
    font: var(--step--1) / 1.5 var(--font-mono);
    color: var(--color-muted);
    border: var(--rule-hair) solid var(--color-rule-strong);
    border-bottom-width: var(--rule-mid);
    border-radius: var(--radius-xs);
  }
</style>
