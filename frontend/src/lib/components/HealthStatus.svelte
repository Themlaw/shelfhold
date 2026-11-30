<script lang="ts">
  // The instance panel of the home page: for an administrator, the same one-sentence summary as
  // the Health page (the same data, the same shared function); for a visitor, the light probe
  // /healthz only. A refusal of the health page falls back to the probe, never to an empty panel.
  import { onMount } from 'svelte';
  import { healthPage, healthz } from '#lib/api/index.ts';
  import { healthSummary, healthSummaryMessage, healthView } from '#lib/healthPage.ts';
  import { t } from '#lib/i18n/index.ts';

  let { admin = false }: { admin?: boolean } = $props();

  let message = $state(t('health.loading'));
  let failed = $state(false);
  let level = $state<'ok' | 'attention' | 'urgent'>('ok');

  onMount(async () => {
    if (admin) {
      try {
        const { data } = await healthPage({ throwOnError: true });
        const summary = healthSummary(healthView(data));
        message = healthSummaryMessage(summary);
        level = summary.level;
        return;
      } catch {
        // the health page is refused or unreadable: the light probe says what it can
      }
    }
    try {
      const { data } = await healthz({ throwOnError: true });
      if (data.state === 'migrating') {
        message = t('health.migrating', {
          done: data.progress?.done ?? 0,
          total: data.progress?.total ?? 0
        });
      } else {
        message = t('health.ok');
      }
    } catch {
      failed = true;
      message = t('health.error');
    }
  });
</script>

<section aria-labelledby="health-heading">
  <h2 id="health-heading">{t('health.heading')}</h2>
  {#if failed}
    <p role="alert" class="status err">{message}</p>
  {:else}
    <p role="status" class="status" class:attention={level === 'attention'} class:urgent={level === 'urgent'}>{message}</p>
  {/if}
</section>

<style>
  .status {
    margin: 0;
    color: var(--color-muted);
  }
  .attention {
    color: var(--color-warn);
  }
  .urgent,
  .err {
    color: var(--color-err);
  }
</style>
