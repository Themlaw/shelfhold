<script lang="ts">
  // « N livres ne sont pas classés » (EF-USR-015, EF-BIB-055): a book nobody gave an age to is
  // hidden from every child profile, so the admin who looks at the library or at what was just
  // imported is told, with the way to « À classer » (the list, the preview, the batch). Drawn for
  // the administrator only and only when a child profile makes the count mean something: the
  // list answers nothing otherwise. A failure draws nothing: the notice is a help, not a gate.
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import { toRateList } from '#lib/api/index.ts';
  import { t } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';

  let count = $state(0);
  const admin = $derived((page.data as { user?: { role?: unknown } } | undefined)?.user?.role === 'admin');

  onMount(async () => {
    if (!admin) return;
    try {
      const { data } = await toRateList({ throwOnError: true });
      count = data.items.filter((item) => item.state !== 'suggestion_above' && !item.rated).length;
    } catch {
      count = 0;
    }
  });
</script>

{#if admin && count > 0}
  <Alert tone="warning" title={t('unrated.title', { count })}>
    <p>{t('unrated.help')}</p>
    {#snippet actions()}<Button href="/a-classer" variant="primary">{t('unrated.action', { count })}</Button>{/snippet}
  </Alert>
{/if}
