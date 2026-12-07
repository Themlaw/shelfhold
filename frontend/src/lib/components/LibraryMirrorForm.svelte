<script lang="ts">
  // The free library that has no default address (D6): the person picks one of the two official
  // mirrors, the catalogue file is the official one, and the library is switched on once both are
  // saved. A refusal or a cancelled password leaves it off. Nothing is asked because of what is
  // typed: the choice is two radio buttons and one button.
  import { patchSettings, switchSource } from '#lib/admin/api.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { t } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Radio from '#lib/ui/atoms/Radio.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let { ondone, onsignedout }: { ondone: () => void; onsignedout?: () => void } = $props();

  /** the official catalogue file, and the two mirrors the project lists */
  const CATALOG = 'https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv';
  const MIRRORS = ['http://aleph.gutenberg.org', 'https://gutenberg.pglaf.org'] as const;

  let mirror = $state<string | null>(MIRRORS[1]);
  let problem = $state<ProblemView | null>(null);
  let busy = $state(false);
  const reauth = new Reauth();

  async function save(): Promise<void> {
    busy = true;
    problem = null;
    try {
      await patchSettings('gutenberg', { catalog_url: CATALOG, mirror_url: mirror });
      await switchSource('gutenberg', true);
      ondone();
    } catch (error) {
      if (reauth.askAgain(error, save)) return;
      if (needsSession(error)) onsignedout?.();
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }
</script>

{#if reauth.reauthMethods}
  <ReauthPrompt methods={reauth.reauthMethods} ondone={() => reauth.afterReauth()} oncancel={() => reauth.cancelReauth()} />
{/if}
<form
  class="form"
  onsubmit={(event) => {
    event.preventDefault();
    void save();
  }}
>
  {#if problem}<ProblemAlert {problem} />{/if}
  <fieldset class="mirrors">
    <legend>{t('onb.sources.mirror')}</legend>
    {#each MIRRORS as address (address)}
      <Radio
        bind:group={mirror}
        value={address}
        name="library-mirror"
        label={t(address.includes('aleph') ? 'onb.sources.mirror_aleph' : 'onb.sources.mirror_pglaf')}
        hint={address}
      />
    {/each}
  </fieldset>
  <div><Button type="submit" variant="primary" size="lg" loading={busy}>{t('onb.sources.mirror_save')}</Button></div>
</form>

<style>
  .form,
  .mirrors {
    display: grid;
    gap: var(--space-3);
  }
  .mirrors {
    margin: 0;
    padding: 0;
    border: 0;
  }
</style>
