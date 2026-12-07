<script lang="ts">
  // The keyring protects Shelfhold's secrets: without it a backup is of no use. It leaves once, as
  // an age file under a passphrase typed here, handed to the browser and never kept on the page.
  // The passphrase is sent once, then cleared, and never shown again.
  import { wizardKeyringExport } from '#lib/api/index.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { Guarded } from '#lib/onboarding.svelte.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';

  let { onnext, onskip }: { onnext: (summary: string) => void; onskip: () => void } = $props();

  const MIN_PASSPHRASE = 12; // the server's rule, told early so no request leaves for nothing
  const RECOVERY_KIT = '/api/v1/admin/recovery-kit';
  let phrase = $state('');
  let tooShort = $state(false);
  const guard = new Guarded();

  /** Hand the age file to the browser, once; it is not kept on the page. */
  function offer(file: string): void {
    const url = URL.createObjectURL(new Blob([file], { type: 'text/plain' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'keyring.age';
    link.rel = 'noopener';
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  const exportKeyring = async (): Promise<void> => {
    tooShort = phrase.length < MIN_PASSPHRASE;
    if (tooShort) return;
    const ok = await guard.run(async () => {
      const { data } = await wizardKeyringExport({
        headers: { 'X-CSRF-Token': csrfToken() },
        body: { passphrase: phrase },
        throwOnError: true
      });
      offer(String(data));
      phrase = '';
    });
    if (ok) onnext(t('onb.keyring.summary'));
  };
</script>

<div class="step">
  <Ask level={1} title={t('onb.keyring.title')} why={t('admin.wizard.fin.keyring_help')} />
  <Notices {guard} />
  <form
    class="form"
    onsubmit={(event) => {
      event.preventDefault();
      void exportKeyring();
    }}
  >
    <Field
      label={t('admin.wizard.fin.keyring_phrase')}
      hint={t('onb.keyring.hint', { count: MIN_PASSPHRASE })}
      error={tooShort ? t('onb.keyring.short', { count: MIN_PASSPHRASE }) : null}
    >
      {#snippet children(control)}
        <Input {...control} type="password" bind:value={phrase} autocomplete="new-password" spellcheck={false} />
      {/snippet}
    </Field>
    <p class="hint">{t('admin.wizard.fin.recovery_kit_help')}</p>
    <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- a page of the server, in its own tab -->
    <a class="standalone" href={RECOVERY_KIT} target="_blank" rel="noopener">{t('admin.wizard.fin.recovery_kit')}</a>
    <div class="go">
      <Button type="button" variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      <Button type="submit" variant="primary" size="lg" icon="download" loading={guard.busy}>
        {t('admin.wizard.fin.export_keyring')}
      </Button>
    </div>
  </form>
</div>

<style>
  .step {
    display: grid;
    gap: var(--space-5);
  }
  .form {
    display: grid;
    gap: var(--space-4);
  }
  .form p {
    margin: 0;
    max-width: var(--measure);
  }
  .standalone {
    justify-self: start;
  }
  .go {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  @media (max-width: 40rem) {
    .go {
      flex-direction: column-reverse;
      align-items: stretch;
    }
  }
</style>
