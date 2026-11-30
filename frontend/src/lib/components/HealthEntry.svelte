<script lang="ts">
  // One entry of the Health page: what it is about, in a sentence, first; the stable code and the
  // command that leaves it stay folded under « Détails techniques » (the page applies nothing).
  import type { HealthAction } from '#lib/healthPage.ts';
  import { hasMessage, t, tOr } from '#lib/i18n/index.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';

  let {
    label,
    code,
    action
  }: { label: string; code: string | null; action: HealthAction | null } = $props();

  const codeLabel = $derived(code && hasMessage(`health_page.code.${code}`) ? tOr(`health_page.code.${code}`, code) : null);
</script>

<li class="entry">
  <div class="entry__head">
    {#if label}<span class="entry__label">{label}</span>{/if}
    {#if codeLabel}<span class="entry__code-label">{codeLabel}</span>{/if}
  </div>
  {#if code || action}
    <details class="entry__tech">
      <summary>{t('health_page.technical')}</summary>
      <div class="entry__tech-body">
        {#if code}<code class="entry__code">{code}</code>{/if}
        {#if action}
          <p class="entry__action">
            {#if action.text}{action.text}{/if}
            <span class="entry__command">{t('health_page.run')} <code>{action.command}</code></span>
            {#if action.reserved}<Badge tone="warning" icon="lock">{t('health_page.reserved')}</Badge>{/if}
          </p>
        {/if}
      </div>
    </details>
  {/if}
</li>

<style>
  .entry {
    padding: var(--space-3) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .entry__head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: var(--space-1) var(--space-3);
  }
  .entry__label {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .entry__code-label {
    color: var(--color-ink);
    font-size: var(--step-0);
  }
  .entry__tech summary {
    min-height: 2.75rem;
    display: flex;
    align-items: center;
    cursor: pointer;
    font-size: var(--step--1);
    font-weight: 600;
    color: var(--color-muted);
  }
  .entry__tech-body {
    display: grid;
    gap: var(--space-1);
    justify-items: start;
    padding-bottom: var(--space-2);
  }
  .entry__code,
  .entry__command code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
    overflow-wrap: anywhere;
  }
  .entry__code {
    color: var(--color-muted);
  }
  .entry__action {
    margin: 0;
    color: var(--color-muted);
  }
  .entry__command {
    display: block;
  }
  /* the reserved-action badge is a whole sentence: it wraps instead of pushing the page wider */
  .entry__action :global(.badge) {
    max-width: 100%;
    white-space: normal;
  }
  .entry__command code {
    padding: var(--space-1) var(--space-2);
    background: var(--color-surface-2);
    border-radius: var(--radius-sm);
    color: var(--color-ink);
  }
</style>
