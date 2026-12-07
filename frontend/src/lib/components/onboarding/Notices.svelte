<script lang="ts">
  // What a step of the onboarding says when its action did not go through: the password asked in
  // place, the session that ended, the refusal of the server in its own words.
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import type { Guarded } from '#lib/onboarding.svelte.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let { guard }: { guard: Guarded } = $props();
</script>

{#if guard.signedOut}
  <Alert tone="warning" title={t('setup.quick.signed_out')} live="assertive">
    {#snippet actions()}
      <Button href="/login" data-sveltekit-reload>{t('admin.wizard.login')}</Button>
    {/snippet}
  </Alert>
{:else}
  {#if guard.reauthMethods}
    <ReauthPrompt methods={guard.reauthMethods} ondone={() => guard.afterReauth()} oncancel={() => guard.cancelReauth()} />
  {/if}
  {#if guard.problem}<ProblemAlert problem={guard.problem} />{/if}
{/if}
