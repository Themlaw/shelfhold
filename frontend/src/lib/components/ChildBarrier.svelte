<script lang="ts">
  // A screen of the grown-ups opened by a child (she typed its address): told in her words, with no
  // word of the administration and the way back to her books. The screen itself is not drawn, so it
  // asks the server nothing; the server refuses each of its routes to a child in any case.
  import { t } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
</script>

<svelte:head><title>{t('child.barrier_title')}</title></svelte:head>

<main class="page" data-testid="child-barrier">
  <ErrorState kind="forbidden" title={t('child.barrier_title')}>
    <p>{t('child.barrier_body')}</p>
    {#snippet actions()}
      <div class="btn-row">
        <Button href="/" variant="primary" icon="home">{t('error.back_home_child')}</Button>
      </div>
    {/snippet}
  </ErrorState>
</main>
