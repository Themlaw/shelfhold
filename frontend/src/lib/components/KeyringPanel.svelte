<script lang="ts">
  // The keyring (ENF-SEC-005): the key that seals every secret of the instance (the identifiers of
  // a source, the key of a reader). `secrets status` is read as sentences, each with what to do,
  // and the keyring leaves under a passphrase as a file the admin keeps away from this server.
  // The passphrase is typed here, sent once, cleared at once and never shown again; the file is
  // handed to the browser and kept nowhere. Rotating and importing stay on the host's command line.
  import { onMount } from 'svelte';
  import { secretsStatus, wizardKeyringExport } from '#lib/api/index.ts';
  import type { SecretWarningOut } from '#lib/api/types.gen.ts';
  import { KEYRING_WARNINGS } from '#lib/adminAdvanced.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  const MIN_PASSPHRASE = 12; // the server's rule, told early so no request leaves for nothing

  let warnings = $state<SecretWarningOut[] | null>(null);
  let loadFailed = $state(false);
  let problem = $state<ProblemView | null>(null);
  let reauthMethods = $state<string[] | null>(null);
  let busy = $state(false);
  let phrase = $state('');
  let exportedNow = $state(false);

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function load(): Promise<void> {
    const { data, error } = await secretsStatus({ throwOnError: false });
    if (error || !data) {
      loadFailed = true;
      problem = problemView(error);
      return;
    }
    loadFailed = false;
    warnings = data.warnings;
  }
  onMount(load);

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

  async function exportKeyring(): Promise<void> {
    busy = true;
    problem = null;
    try {
      const { data } = await wizardKeyringExport({
        headers: headers(),
        body: { passphrase: phrase },
        throwOnError: true
      });
      offer(String(data));
      phrase = '';
      exportedNow = true;
      await load(); // what the server recorded decides what the screen says now
    } catch (error) {
      if (needsReauth(error)) reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }

  async function afterReauth(): Promise<void> {
    reauthMethods = null;
    await exportKeyring();
  }

  const known = (code: string) => KEYRING_WARNINGS[code];
</script>

<section class="panel" aria-labelledby="keyring-title" data-testid="keyring-panel">
  <h2 id="keyring-title">{t('security.keyring.title')}</h2>
  <p class="lede">{t('security.keyring.lede')}</p>

  {#if problem}<ProblemAlert {problem} />{/if}

  {#if !warnings && !loadFailed}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('security.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else if loadFailed || !warnings}
    <Alert tone="danger" title={t('security.keyring.load_failed')}>
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('security.retry')}</Button>{/snippet}
    </Alert>
  {:else}
    {#if warnings.length === 0}
      <Alert tone="success" title={t('security.keyring.ok')}>
        <p>{t('security.keyring.ok_body')}</p>
      </Alert>
    {/if}
    {#each warnings as warning (warning.code)}
      {@const about = known(warning.code)}
      <Alert tone="warning" title={about ? t(about.say, { detail: warning.detail }) : t('security.keyring.other')}>
        {#if about}<p>{t(about.todo)}</p>{/if}
      </Alert>
    {/each}

    <div class="export">
      <h3>{t('security.keyring.export_title')}</h3>
      <p>{t('security.keyring.export_help')}</p>
      <p class="muted">{t('security.keyring.phrase_help')}</p>
      <form
        onsubmit={(event) => {
          event.preventDefault();
          void exportKeyring();
        }}
      >
        <Field label={t('security.keyring.phrase')} hint={t('security.keyring.phrase_min', { count: MIN_PASSPHRASE })}>
          {#snippet children(control)}
            <Input {...control} type="password" autocomplete="new-password" bind:value={phrase} />
          {/snippet}
        </Field>
        <Button type="submit" icon="download" disabled={phrase.length < MIN_PASSPHRASE} loading={busy}>
          {t('security.keyring.export')}
        </Button>
      </form>
      {#if exportedNow}
        <Alert tone="success" title={t('security.keyring.exported')} live="polite">
          <p>{t('security.keyring.exported_body')}</p>
        </Alert>
      {/if}
    </div>

    <div class="rotate">
      <h3>{t('security.keyring.rotate_title')}</h3>
      <p>{t('security.keyring.rotate_why')}</p>
    </div>
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => (reauthMethods = null)} />
  {/if}
</section>

<style>
  .panel {
    display: grid;
    gap: var(--space-4);
    margin-bottom: var(--space-6);
  }
  .panel h2,
  .panel h3 {
    margin: 0;
  }
  .lede,
  .muted {
    color: var(--color-muted);
    margin: 0;
  }
  .export,
  .rotate {
    display: grid;
    gap: var(--space-3);
    max-width: var(--form-max);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .export form {
    display: grid;
    gap: var(--space-3);
  }
  .export p,
  .rotate p {
    margin: 0;
  }
</style>
