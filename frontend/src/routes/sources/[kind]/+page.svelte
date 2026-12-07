<script lang="ts">
  // The sheet of one source: its state and what it means, its settings (drawn from the fields the
  // source declares), its secrets and cookies (set or not, never shown), and, for Suwayomi, the
  // checks and the rights. A secret, a cookie or a role is a reserved action: the server asks for a
  // fresh password first and the same call is sent again. Nothing here decides for the server.
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import {
    confirmRoles,
    deleteSecret,
    listSources,
    markFamily,
    patchSettings,
    putCookies,
    putSecret,
    readSettings,
    reconnectSuwayomi,
    recheckSuwayomi,
    switchSource
  } from '#lib/admin/api.ts';
  import {
    sourceName,
    stateLabel,
    stateSentence,
    stateTone,
    type SettingField,
    type SettingsOut,
    type SourceRow
  } from '#lib/admin/sources.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import SuwayomiForm from '#lib/components/SuwayomiForm.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { needsReauth } from '#lib/triage.ts';
  import { t } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const key = $derived(page.params.kind ?? '');
  let source = $state<SourceRow | null>(null);
  let settings = $state<SettingsOut | null>(null);
  let values = $state<Record<string, unknown>>({});
  let secretInputs = $state<Record<string, string>>({});
  let cookieText = $state('');
  let loaded = $state(false);
  let problem = $state<ProblemView | null>(null);
  let notice = $state<string | null>(null);
  let busy = $state(false);
  /** raised when a switch must be drawn again from what the server holds (a refusal, a cancelled password) */
  let flip = $state(0);
  const reauth = new Reauth();

  async function load(): Promise<void> {
    problem = null;
    try {
      const list = (await listSources()).items;
      source = list.find((s) => s.key === key) ?? null;
      if (source?.has_settings) {
        settings = await readSettings(key);
        values = { ...settings.values };
      }
    } catch (error) {
      problem = problemView(error);
    } finally {
      loaded = true;
    }
  }
  onMount(load);

  /** Run an action; a stale password is asked in place and the same action is sent again. */
  async function act(action: () => Promise<void>, done: string): Promise<void> {
    busy = true;
    problem = null;
    notice = null;
    try {
      await action();
      notice = done;
      await load();
    } catch (error) {
      if (!reauth.askAgain(error, () => act(action, done))) {
        problem = problemView(error);
        flip += 1;
      }
    } finally {
      busy = false;
    }
  }

  const saveSettings = () =>
    act(async () => {
      const changed = Object.fromEntries(
        Object.entries(values).filter(([name, value]) => value !== settings?.values[name])
      );
      if (Object.keys(changed).length > 0) await patchSettings(key, changed);
    }, t('source_sheet.saved'));

  const setSecret = (name: string) =>
    act(async () => {
      const value = secretInputs[name] ?? '';
      try {
        await putSecret(key, name, value);
      } catch (error) {
        if (!needsReauth(error)) secretInputs[name] = ''; // kept while the password is asked, to send it again
        throw error;
      }
      secretInputs[name] = '';
    }, t('source_sheet.secret_saved'));

  const clearSecret = (name: string) => act(() => deleteSecret(key, name).then(() => undefined), t('source_sheet.secret_cleared'));

  /** "name=value" pairs, one per line. */
  function parseCookies(text: string): Record<string, string> {
    const out: Record<string, string> = {};
    for (const line of text.split('\n')) {
      const at = line.indexOf('=');
      if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).trim();
    }
    return out;
  }
  const saveCookies = () =>
    act(async () => {
      const cookies = parseCookies(cookieText);
      cookieText = '';
      await putCookies(key, cookies);
    }, t('source_sheet.cookies_saved'));

  const toggleFamily = (on: boolean) =>
    act(async () => {
      const others = (await listSources()).items.filter((s) => s.family && s.key !== key).map((s) => s.key);
      await markFamily(on ? [...others, key] : others);
    }, t('source_sheet.family_saved'));

  const toggleSuwayomi = (on: boolean) =>
    act(
      () => switchSource('suwayomi', on).then(() => undefined),
      t(on ? 'source_sheet.switched_on' : 'source_sheet.switched_off', { name: sourceName(key) })
    );

  const isSuwayomi = $derived(key === 'suwayomi');
  const plain = (field: SettingField) => !field.secret;
</script>

<svelte:head>
  <title>{sourceName(key)}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={sourceName(key)}
    crumbs={[{ label: t('sources_page.title'), href: '/sources' }, { label: sourceName(key) }]}
  />
  {#if problem}
    <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
  {/if}
  {#if reauth.reauthMethods}
    <ReauthPrompt
      methods={reauth.reauthMethods}
      ondone={() => reauth.afterReauth()}
      oncancel={() => {
        reauth.cancelReauth();
        flip += 1;
      }}
    />
  {/if}
  {#if notice}<Alert tone="success" title={notice} live="polite" />{/if}

  {#if !loaded}
    <div aria-busy="true"><Skeleton /><Skeleton short /></div>
  {:else if !source && key === 'suwayomi'}
    <!-- the kind is known in advance and inactive until it is connected: its page is the form -->
    <section aria-labelledby="connect-h">
      <h2 id="connect-h">{t('source_sheet.suwayomi_inactive')}</h2>
      <p>{t('source_add.suwayomi.lede')}</p>
      <SuwayomiForm ondone={() => act(async () => undefined, t('source_sheet.suwayomi_connected'))} onsignedout={() => (problem = null)} />
    </section>
  {:else if !source}
    {#if !problem}
      <Alert tone="warning" title={t('source_sheet.unknown')}>
        <p>{t('source_sheet.unknown_help')}</p>
        <Button href="/sources" size="sm">{t('source_sheet.back')}</Button>
      </Alert>
    {/if}
  {:else}
    <section aria-labelledby="state-h">
      <h2 id="state-h">{t('source_sheet.state')}</h2>
      <p><Badge tone={stateTone(source.state)}>{stateLabel(source.state)}</Badge></p>
      <p>{stateSentence(source)}</p>
      {#if source.reason}<p class="hint">{source.reason}</p>{/if}
      {#if source.base_url}<p><code>{source.base_url}</code></p>{/if}
      {#if !source.configured}
        <p><Badge tone="warning">{t('sources_page.to_set')}</Badge> {t('source_sheet.to_set_help')}</p>
      {/if}
      {#if isSuwayomi}
        {#key flip}
          <Switch
            checked={source.active}
            label={source.active ? t('source_sheet.active_on') : t('source_sheet.active_off')}
            accessibleName={sourceName(key)}
            disabled={busy}
            onchange={(event) => toggleSuwayomi(event.currentTarget.checked)}
          />
        {/key}
        {#if !source.active}<p class="hint">{t('source_sheet.suwayomi_off_help')}</p>{/if}
      {/if}
      {#if source.kind === 'library'}
        <Switch
          checked={source.family}
          label={t('source_sheet.family', { name: sourceName(key) })}
          hint={t('source_sheet.family_help')}
          disabled={busy}
          onchange={(event) => toggleFamily(event.currentTarget.checked)}
        />
      {/if}
    </section>

    {#if isSuwayomi}
      <section aria-labelledby="checks-h">
        <h2 id="checks-h">{t('source_sheet.checks')}</h2>
        <div class="btn-row">
          <Button icon="refresh" disabled={busy} onclick={() => act(() => recheckSuwayomi().then(() => undefined), t('source_sheet.rechecked'))}>
            {t('source_sheet.recheck')}
          </Button>
          <Button icon="plug" disabled={busy} onclick={() => act(() => reconnectSuwayomi().then(() => undefined), t('source_sheet.reconnected'))}>
            {t('source_sheet.reconnect')}
          </Button>
        </div>
        <p class="hint">{t('source_sheet.checks_help')}</p>
        {#if source.roles_unverified}
          <Alert tone="warning" title={t('source_sheet.roles_title')}>
            <p>{t('source_sheet.roles_body')}</p>
            <Button
              size="sm"
              disabled={busy}
              onclick={() => act(() => confirmRoles().then(() => undefined), t('source_sheet.roles_done'))}
            >
              {t('source_sheet.roles_confirm')}
            </Button>
          </Alert>
        {/if}
      </section>
    {/if}

    {#if settings}
      <section aria-labelledby="settings-h">
        <h2 id="settings-h">{t('source_sheet.settings')}</h2>
        {#each settings.warnings as warning (warning)}
          <Alert tone="warning" title={warning} />
        {/each}
        <form
          class="fields"
          onsubmit={(event) => {
            event.preventDefault();
            void saveSettings();
          }}
        >
          {#each settings.fields.filter(plain) as field (field.name)}
            <Field label={field.title ?? field.name}>
              {#snippet children(control)}
                {#if field.type === 'boolean'}
                  <Switch {...control} checked={Boolean(values[field.name])} label={field.title ?? field.name}
                    onchange={(event) => (values[field.name] = event.currentTarget.checked)} />
                {:else if field.enum.length > 0}
                  <Select {...control} value={String(values[field.name] ?? '')}
                    onchange={(event) => (values[field.name] = event.currentTarget.value)}>
                    {#each field.enum as option (String(option))}
                      <option value={String(option)}>{String(option)}</option>
                    {/each}
                  </Select>
                {:else if field.type === 'integer' || field.type === 'number'}
                  <Input {...control} type="number" min={field.minimum ?? undefined} max={field.maximum ?? undefined}
                    value={String(values[field.name] ?? '')}
                    oninput={(event) => (values[field.name] = event.currentTarget.value === '' ? null : Number(event.currentTarget.value))} />
                {:else}
                  <Input {...control} type="text" value={String(values[field.name] ?? '')}
                    oninput={(event) => (values[field.name] = event.currentTarget.value)} />
                {/if}
              {/snippet}
            </Field>
          {/each}
          <div class="btn-row">
            <Button type="submit" variant="primary" disabled={busy}>{t('source_sheet.save')}</Button>
          </div>
        </form>
      </section>

      {#if settings.fields.some((f) => f.secret)}
        <section aria-labelledby="secrets-h">
          <h2 id="secrets-h">{t('source_sheet.secrets')}</h2>
          <p class="hint">{t('source_sheet.secrets_help')}</p>
          {#each settings.fields.filter((f) => f.secret) as field (field.name)}
            {@const state = settings.secrets[field.name]}
            <div class="secret">
              <Field label={field.title ?? field.name} hint={state?.set ? t('source_sheet.secret_is_set') : t('source_sheet.secret_not_set')}>
                {#snippet children(control)}
                  <Input {...control} type="password" autocomplete="off" bind:value={secretInputs[field.name]} />
                {/snippet}
              </Field>
              <div class="btn-row">
                <Button disabled={busy || !(secretInputs[field.name] ?? '')} onclick={() => setSecret(field.name)}>
                  {t('source_sheet.secret_set')}
                </Button>
                {#if state?.set}
                  <Button variant="secondary" disabled={busy} onclick={() => clearSecret(field.name)}>{t('source_sheet.secret_clear')}</Button>
                {/if}
              </div>
            </div>
          {/each}
        </section>
      {/if}

      <section aria-labelledby="cookies-h">
        <h2 id="cookies-h">{t('source_sheet.cookies')}</h2>
        <p class="hint">{settings.cookies.set ? t('source_sheet.cookies_set') : t('source_sheet.cookies_not_set')}</p>
        <Field label={t('source_sheet.cookies_field')} hint={t('source_sheet.cookies_hint')}>
          {#snippet children(control)}
            <textarea {...control} rows="3" autocomplete="off" bind:value={cookieText}></textarea>
          {/snippet}
        </Field>
        <div class="btn-row">
          <Button disabled={busy || cookieText.trim() === ''} onclick={saveCookies}>{t('source_sheet.cookies_save')}</Button>
        </div>
      </section>
    {/if}
  {/if}
</main>

<style>
  .page {
    display: grid;
    gap: var(--space-5);
  }
  section,
  .fields,
  .secret {
    display: grid;
    gap: var(--space-3);
  }
  textarea {
    width: 100%;
    font-family: var(--font-mono, ui-monospace, monospace);
  }
</style>
