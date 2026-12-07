<script lang="ts">
  // The adoption of a library Kavita already has (EF-EXP-045, EF-EXP-060; M4 L36): the page of the
  // settings around the same conversation the onboarding carries (`AdoptionFlow`).
  import AdoptionFlow from '#lib/components/AdoptionFlow.svelte';
  import { t } from '#lib/i18n/index.ts';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
</script>

<svelte:head>
  <title>{t('adoption.title')}</title>
</svelte:head>

<main class="page page--form">
  <PageHead
    title={t('adoption.title')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('adoption.title') }]}
  />
  <AdoptionFlow />
</main>
