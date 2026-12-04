<script lang="ts">
  // Where the person stands in a short run of questions: « Question 2 sur 3 · Votre compte », and
  // under it the graduated rule, one segment per question, in their order. The rule repeats what
  // the line says in words, so it is hidden from assistive technology.
  let {
    line,
    name = null,
    total,
    done = 0
  }: { line: string; name?: string | null; total: number; done?: number } = $props();
</script>

<div class="where">
  <p class="where__line">
    <span>{line}</span>
    {#if name}<span>{name}</span>{/if}
  </p>
  {#if total > 0}
    <ol class="ticks" aria-hidden="true">
      {#each Array(total).keys() as i (i)}
        <li class:is-done={i < done} aria-current={i === done ? 'step' : undefined}></li>
      {/each}
    </ol>
  {/if}
</div>

<style>
  .where {
    display: grid;
    gap: var(--space-2);
  }
  .where__line {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-3);
    margin: 0;
    font: italic var(--step-0) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
  .ticks {
    display: flex;
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .ticks li {
    flex: 1;
    height: 0.25rem;
    background: var(--color-rule-strong);
    border-radius: var(--radius-xs);
    opacity: 0.45;
  }
  .ticks li.is-done {
    background: var(--color-muted);
    opacity: 1;
  }
  .ticks li[aria-current='step'] {
    background: var(--color-accent);
    opacity: 1;
    height: 0.375rem;
    margin-top: -0.0625rem;
  }
</style>
