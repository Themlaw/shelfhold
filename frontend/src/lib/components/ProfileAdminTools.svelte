<script lang="ts">
  // What the administrator does with another person's profile: a new password when it was lost,
  // the copy of their data, the name of their Kavita account (a child's, only when a Kavita server
  // is linked) and the family search words. The password is typed here and goes to the server
  // once: it is never shown again, never kept, and it closes every session, passkey and key of
  // that person. The server keeps the rest: a fresh password of the administrator is asked in
  // place, and nobody resets their own password here.
  import { exportProfile, listTargets, me, setFamilySearch, setKavitaAccount } from '#lib/api/index.ts';
  import type { ProfileOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import { client } from '#lib/api/client.gen.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import Textarea from '#lib/ui/atoms/Textarea.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import SettingRow from '#lib/ui/molecules/SettingRow.svelte';

  let { profile, onchanged }: { profile: ProfileOut; onchanged?: () => void | Promise<void> } = $props();

  const action = new AdminAction();
  let selfId = $state<string | null>(null);
  let hasKavita = $state(false);
  let password = $state('');
  let passwordError = $state('');
  let confirmOpen = $state(false);
  let kavitaName = $state('');
  let hideUnrated = $state(true);
  let words = $state('');
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const mine = $derived(selfId === profile.id);
  const child = $derived(profile.role === 'child');

  $effect(() => {
    void (async () => {
      try {
        selfId = (await me({ throwOnError: true })).data.id;
        const targets = await listTargets({ throwOnError: false });
        hasKavita = (targets.data?.items ?? []).some((target) => target.kind === 'kavita');
      } catch {
        hasKavita = false; // without the list, the Kavita name is simply not offered
      }
    })();
  });

  // another profile chosen: the fields start over from what that profile holds
  $effect(() => {
    password = '';
    passwordError = '';
    kavitaName = '';
    hideUnrated = profile.hide_unrated_remote;
    words = profile.subject_filter.join(', ');
    action.clear();
  });

  function askReset(event: SubmitEvent): void {
    event.preventDefault();
    passwordError = '';
    if (!password) {
      passwordError = t('admin.accounts.password_required');
      return;
    }
    confirmOpen = true;
  }

  async function reset(): Promise<void> {
    const typed = password;
    const ok = await action.act(async () => {
      const { data } = await client.post({
        url: '/api/v1/profiles/{profile_id}/password',
        path: { profile_id: profile.id },
        headers: headers(),
        body: { password: typed },
        throwOnError: true
      });
      const closed = (data as { sessions_closed?: number }).sessions_closed ?? 0;
      action.notice = t('admin.accounts.password_done', { name: profile.username, count: closed });
    });
    if (ok) password = ''; // the secret leaves the page as soon as it was sent
  }

  async function download(): Promise<void> {
    await action.act(async () => {
      const { data } = await exportProfile({ path: { profile_id: profile.id }, throwOnError: true });
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${profile.username}.json`;
      link.click();
      URL.revokeObjectURL(url);
      action.notice = t('admin.accounts.export_done', { name: profile.username });
    });
  }

  async function saveKavita(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const name = kavitaName.trim();
    await action.act(async () => {
      await setKavitaAccount({
        headers: headers(),
        path: { profile_id: profile.id },
        body: { kavita_username: name || null },
        throwOnError: true
      });
    }, t(name ? 'admin.accounts.kavita_saved' : 'admin.accounts.kavita_cleared', { name: profile.username }));
  }

  async function saveSearch(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const list = words.split(/[,\n]/).map((w) => w.trim()).filter(Boolean);
    const ok = await action.act(async () => {
      await setFamilySearch({
        headers: headers(),
        path: { profile_id: profile.id },
        body: { hide_unrated_remote: hideUnrated, subject_filter: list },
        throwOnError: true
      });
    }, t('admin.accounts.search_saved', { name: profile.username }));
    if (ok) await onchanged?.();
  }
</script>

<section class="tools" aria-labelledby="tools-title" data-testid="profile-tools">
  <h3 id="tools-title" class="tools__title">{t('admin.accounts.title', { name: profile.username })}</h3>
  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={4} />{/if}

  <SettingRow label={t('admin.accounts.password')} help={mine ? t('admin.accounts.password_self') : t('admin.accounts.password_help')}>
    {#snippet children(control)}
      {#if mine}
        <Button href="/compte/mot-de-passe">{t('account.password_change')}</Button>
      {:else}
        <form class="inline" onsubmit={askReset} novalidate>
          <Input {...control} type="password" bind:value={password} autocomplete="new-password" invalid={!!passwordError} />
          {#if passwordError}<p class="error" role="alert">{passwordError}</p>{/if}
          <Button type="submit" variant="danger" icon="key">{t('admin.accounts.password_set')}</Button>
        </form>
      {/if}
    {/snippet}
  </SettingRow>

  <SettingRow label={t('admin.accounts.export')} help={t('admin.accounts.export_help')}>
      <Button icon="download" onclick={download}>{t('admin.accounts.export_button')}</Button>
  </SettingRow>

  {#if child && hasKavita}
    <SettingRow label={t('admin.accounts.kavita')} help={t('admin.accounts.kavita_help')}>
      {#snippet children(control)}
        <form class="inline" onsubmit={saveKavita}>
          <Input {...control} bind:value={kavitaName} autocomplete="off" maxlength={128} />
          <Button type="submit">{t('admin.save')}</Button>
        </form>
      {/snippet}
    </SettingRow>
  {/if}

  {#if child}
    <SettingRow label={t('admin.accounts.search')} help={t('admin.accounts.search_help')}>
      {#snippet children(control)}
        <form class="inline inline--column" onsubmit={saveSearch}>
          <Switch bind:checked={hideUnrated} label={t('admin.accounts.search_hide')} />
          <Textarea {...control} bind:value={words} rows={2} aria-label={t('admin.accounts.search_words')} />
          <Button type="submit">{t('admin.save')}</Button>
        </form>
      {/snippet}
    </SettingRow>
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
{/if}

<ConfirmDialog
  bind:open={confirmOpen}
  title={t('admin.accounts.password_confirm_title', { name: profile.username })}
  message={t('admin.accounts.password_confirm_message')}
  confirmLabel={t('admin.accounts.password_set')}
  onconfirm={reset}
/>

<style>
  .tools {
    display: grid;
  }
  .tools__title {
    margin: 0 0 var(--space-2);
    font-size: var(--step-1);
  }
  .inline {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: var(--space-3);
  }
  .error {
    margin: 0;
    color: var(--color-danger-text, var(--color-danger));
    font-weight: 600;
  }
  .inline--column {
    flex-direction: column;
    align-items: stretch;
  }
</style>
