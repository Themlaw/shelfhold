<script lang="ts">
  // The question of a guided screen: one sentence, asked in the large serif of the direction, with
  // the reason it is asked just under it. The screen focuses it when its question changes (the
  // heading is not tabbable; the control under it is).
  let {
    title,
    why = null,
    level = 1
  }: { title: string; why?: string | null; level?: 1 | 2 } = $props();
</script>

<svelte:element this={`h${level}`} class="ask" tabindex="-1">{title}</svelte:element>
{#if why}<p class="ask-why">{why}</p>{/if}

<style>
  .ask {
    margin: 0;
    font-size: clamp(1.875rem, 1.45rem + 2.1vw, 2.75rem);
    font-weight: 500;
    letter-spacing: -0.02em;
    line-height: 1.12;
    text-wrap: balance;
  }
  .ask:focus {
    outline: none;
  }
  .ask-why {
    margin: var(--space-2) 0 0;
    max-width: var(--measure);
    font: var(--step-1) / var(--leading-read) var(--font-text);
    color: var(--color-muted);
  }
</style>
