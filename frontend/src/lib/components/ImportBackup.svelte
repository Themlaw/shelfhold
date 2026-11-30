<script lang="ts">
  // The import of a Mihon backup (.tachibk): the file is read and summed up first, then applied to
  // the profile on a second gesture. The answer says what the file proves read and what it left
  // aside; nothing is written before the second step.
  import { applyImport, listProfiles, previewBackup } from '#lib/api/index.ts';
  import type { ProfileOut, ShelfholdInterfacesHttpApiTachibkImportImportOut as ImportOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  const action = new AdminAction();
  let profiles = $state<ProfileOut[]>([]);
  let profileId = $state('');
  let file = $state<File | null>(null);
  let fileError = $state('');
  let summary = $state<ImportOut | null>(null);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  $effect(() => {
    void listProfiles({ throwOnError: false }).then(({ data }) => {
      profiles = data?.items ?? [];
      if (!profileId && profiles[0]) profileId = profiles[0].id;
    });
  });

  async function check(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    fileError = '';
    summary = null;
    if (!file) {
      fileError = t('admin.import.backup_file_error');
      return;
    }
    const chosen = file;
    await action.act(async () => {
      const { data } = await previewBackup({
        headers: headers(),
        body: chosen,
        query: { profile_id: profileId || null },
        throwOnError: true
      });
      summary = data;
    });
  }

  async function apply(): Promise<void> {
    const current = summary;
    if (!current) return;
    const ok = await action.act(async () => {
      const { data } = await applyImport({ headers: headers(), path: { import_id: current.id }, throwOnError: true });
      action.notice = t('admin.import.backup_done', { markers: data.markers });
    });
    if (ok) summary = null;
  }
</script>

<section class="section" aria-labelledby="import-backup">
  <div class="section-head"><h2 id="import-backup">{t('admin.import.backup_title')}</h2></div>
  <p class="hint">{t('admin.import.backup_lede')}</p>
  <form class="form" onsubmit={check} novalidate>
    <Field label={t('admin.import.backup_profile')}>
      {#snippet children(control)}
        <Select {...control} bind:value={profileId} options={profiles.map((p) => ({ value: p.id, label: p.username }))} />
      {/snippet}
    </Field>
    <div class="field">
      <label for="backup-file">{t('admin.import.backup_file')}</label>
      <input
        id="backup-file"
        type="file"
        accept=".tachibk,.proto.gz,application/octet-stream"
        aria-describedby={fileError ? 'backup-file-error' : undefined}
        onchange={(event) => (file = (event.currentTarget as HTMLInputElement).files?.[0] ?? null)}
      />
      {#if fileError}<p id="backup-file-error" class="error" role="alert">{fileError}</p>{/if}
    </div>
    <div class="btn-row">
      <Button type="submit" icon="search" loading={action.busy && summary === null}>{t('admin.import.backup_check')}</Button>
    </div>
  </form>

  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}
    <ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />
  {/if}

  {#if summary}
    <div class="report" data-testid="backup-summary">
      <p role="status">
        {t('admin.import.backup_summary', {
          series: summary.series,
          chapters: summary.chapters,
          read: summary.read
        })}
      </p>
      <div class="btn-row">
        <Button variant="primary" icon="download" onclick={apply} loading={action.busy}>{t('admin.import.backup_apply')}</Button>
      </div>
    </div>
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}

<style>
  .form {
    display: grid;
    gap: var(--space-3);
    max-inline-size: var(--form-max);
  }
  .field {
    display: grid;
    gap: var(--space-1);
  }
  .error {
    margin: 0;
    color: var(--color-danger-text, var(--color-danger));
    font-weight: 600;
  }
</style>
