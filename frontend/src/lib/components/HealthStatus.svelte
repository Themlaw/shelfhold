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
  let level = $state<'ok' | 'todo' | 'attention' | 'urgent'>('ok');
  let setupLeft = $state(0); // the getting-started steps still to do, said beside the summary

  onMount(async () => {
    if (admin) {
      try {
        const { data } = await healthPage({ throwOnError: true });
        const view = healthView(data);
        const summary = healthSummary(view);
        message = healthSummaryMessage(summary);
        level = summary.level;
        setupLeft = view.stepsRemaining ?? 0;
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
    <p role="status" class="status" class:attention={level === 'attention' || level === 'todo'} class:urgent={level === 'urgent'}>{message}</p>
    {#if setupLeft > 0}
      <p class="status">
        {t('health.setup_left', { count: setupLeft })}
        <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
        <a href="/mise-en-route">{t('health.setup_go')}</a>
      </p>
    {/if}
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
