<script lang="ts">
  // The door of a screen that is the admin's alone (the security and advanced settings): who is
  // asking is read once, then the screen is drawn, or a refusal in words with where to go next.
  // The server still refuses each request on its own; this only spares a member or a child a page
  // of refusals.
  import { onMount, type Snippet } from 'svelte';
  import { me } from '#lib/api/index.ts';
  import { t } from '#lib/i18n/index.ts';
  import { isForbidden, needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';

  let { children }: { children: Snippet } = $props();

  let phase = $state<'loading' | 'admin' | 'member' | 'child' | 'signed_out' | 'failed'>('loading');

  async function load(): Promise<void> {
    phase = 'loading';
    try {
      const role = (await me({ throwOnError: true })).data.role;
      phase = role === 'admin' ? 'admin' : role === 'child' ? 'child' : 'member';
    } catch (error) {
      phase = needsSession(error) ? 'signed_out' : isForbidden(error) ? 'member' : 'failed';
    }
  }
  onMount(load);
</script>

{#if phase === 'loading'}
  <div aria-busy="true">
    <p class="visually-hidden" role="status">{t('security.loading')}</p>
    <Skeleton /><Skeleton short />
  </div>
{:else if phase === 'admin'}
  {@render children()}
{:else if phase === 'child'}
  <ErrorState kind="forbidden" title={t('admin_gate.child_title')} headingLevel={2}>
    <p>{t('admin_gate.child_body')}</p>
    {#snippet actions()}<Button href="/" icon="home">{t('error.back_home')}</Button>{/snippet}
  </ErrorState>
{:else if phase === 'member'}
  <ErrorState kind="forbidden" title={t('admin_gate.title')} headingLevel={2}>
    <p>{t('admin_gate.body')}</p>
    {#snippet actions()}<Button href="/reglages" icon="gear">{t('admin_gate.back')}</Button>{/snippet}
  </ErrorState>
{:else if phase === 'signed_out'}
  <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>
    <p>{t('admin.signed_out')}</p>
  </ErrorState>
{:else}
  <ErrorState kind="server" title={t('admin_gate.failed')} headingLevel={2}>
    {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
  </ErrorState>
{/if}
