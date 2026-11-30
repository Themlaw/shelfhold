<script lang="ts">
  // Adding (or changing the address and account of) the Suwayomi that downloads the series. The
  // address proposed is the one of the Docker network: it avoids the proxy and the authentication
  // placed in front. « Tester la connexion » takes the look the real add takes, and adds nothing.
  // The account is a secret: it lives in memory for the time of the request, then is wiped (kept
  // only while the password is asked again, because the same request is then sent again).
  import { client } from '#lib/api/client.gen.ts';
  import { SUWAYOMI_DEFAULT_URL } from '#lib/admin/sources.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, needsSession, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';

  let {
    initialUrl = SUWAYOMI_DEFAULT_URL,
    submitLabel = t('source_add.suwayomi.add'),
    ondone,
    onsignedout
  }: {
    initialUrl?: string;
    submitLabel?: string;
    ondone: () => void;
    onsignedout?: () => void;
  } = $props();

  type Way = 'none' | 'basic' | 'ui';
  // The address is only the form's starting value.
  // svelte-ignore state_referenced_locally
  let url = $state(initialUrl);
  let way = $state<Way>('none');
  let username = $state('');
  let password = $state('');
  let fix = $state(false);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  let blocking = $state<string[]>([]);
  let tested = $state<{ mode: string; roles_unverified: boolean } | null>(null);
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;

  const needsAccount = $derived(way !== 'none');
  const secret = $derived(needsAccount ? `${username.trim()}:${password}` : undefined);
  const ready = $derived(url.trim() !== '' && (!needsAccount || (username.trim() !== '' && password !== '')));
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function call(path: string, extra: Record<string, unknown>): Promise<unknown> {
    const { data, error } = await client.post({
      url: path as '/api/v1/sources',
      headers: headers(),
      body: { kind: 'suwayomi', url: url.trim(), ...(secret ? { secret } : {}), ...extra } as never,
      throwOnError: false
    });
    if (error) throw error;
    return data;
  }

  async function run(action: () => Promise<void>): Promise<void> {
    busy = true;
    problem = null;
    try {
      await action();
    } catch (error) {
      if (needsReauth(error)) {
        retry = () => run(action);
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      } else if (needsSession(error)) {
        password = '';
        onsignedout?.();
      } else {
        password = '';
        blocking = [];
        if (problemOf(error).code === 'source.update_filters_blocking') blocking = ['filters'];
        problem = problemView(error);
      }
    } finally {
      busy = false;
    }
  }

  const test = () =>
    run(async () => {
      tested = null;
      const seen = (await call('/api/v1/sources/suwayomi/test', {})) as {
        auth_mode: string;
        roles_unverified: boolean;
        blocking_filters: string[];
      };
      blocking = seen.blocking_filters;
      tested = { mode: seen.auth_mode, roles_unverified: seen.roles_unverified };
    });

  const add = () =>
    run(async () => {
      await call('/api/v1/sources', { fix_suwayomi_settings: fix });
      password = '';
      ondone();
    });

  async function afterReauth(): Promise<void> {
    const again = retry;
    retry = null;
    reauthMethods = null;
    await again?.();
  }
</script>

{#if reauthMethods}
  <ReauthPrompt
    methods={reauthMethods}
    ondone={afterReauth}
    oncancel={() => {
      reauthMethods = null;
      retry = null;
      password = '';
    }}
  />
{/if}

<form
  class="form"
  autocomplete="off"
  onsubmit={(event) => {
    event.preventDefault();
    void add();
  }}
>
  <Field label={t('source_add.suwayomi.url')} hint={t('source_add.suwayomi.url_hint')} required>
    {#snippet children(control)}
      <Input {...control} type="url" bind:value={url} mono />
    {/snippet}
  </Field>

  <fieldset class="way">
    <legend>{t('source_add.suwayomi.way')}</legend>
    <label class="way__choice">
      <input type="radio" name="suwayomi-way" value="none" bind:group={way} />
      <span><strong>{t('source_add.suwayomi.way_none')}</strong><span class="hint">{t('source_add.suwayomi.way_none_help')}</span></span>
    </label>
    <label class="way__choice">
      <input type="radio" name="suwayomi-way" value="basic" bind:group={way} />
      <span><strong>{t('source_add.suwayomi.way_basic')}</strong><span class="hint">{t('source_add.suwayomi.way_basic_help')}</span></span>
    </label>
    <label class="way__choice">
      <input type="radio" name="suwayomi-way" value="ui" bind:group={way} />
      <span><strong>{t('source_add.suwayomi.way_ui')}</strong><span class="hint">{t('source_add.suwayomi.way_ui_help')}</span></span>
    </label>
  </fieldset>

  {#if needsAccount}
    <div class="pair">
      <Field label={t('source_add.suwayomi.username')} required>
        {#snippet children(control)}
          <Input {...control} type="text" bind:value={username} autocomplete="off" />
        {/snippet}
      </Field>
      <Field label={t('source_add.suwayomi.password')} hint={t('source_add.suwayomi.password_hint')} required>
        {#snippet children(control)}
          <Input {...control} type="password" bind:value={password} autocomplete="new-password" />
        {/snippet}
      </Field>
    </div>
  {/if}

  {#if problem}
    <ProblemAlert {problem} />
  {/if}
  {#if blocking.length > 0}
    <Alert tone="warning" title={t('source_add.suwayomi.filters_title')}>
      <p>{t('source_add.suwayomi.filters_body')}</p>
      <Checkbox bind:checked={fix} label={t('source_add.suwayomi.filters_fix')} />
    </Alert>
  {/if}
  {#if tested}
    <Alert tone="success" title={t('source_add.suwayomi.tested', { mode: t(`source_add.suwayomi.mode.${tested.mode}` as never) })} live="polite">
      {#if tested.roles_unverified}<p>{t('source_add.suwayomi.roles_unverified')}</p>{/if}
    </Alert>
  {/if}

  <div class="btn-row">
    <Button variant="secondary" icon="plug" disabled={!ready || reauthMethods !== null} loading={busy} onclick={test}>
      {t('source_add.suwayomi.test')}
    </Button>
    <Button type="submit" variant="primary" disabled={!ready || reauthMethods !== null} loading={busy}>
      {submitLabel}
    </Button>
  </div>
</form>

<style>
  .form {
    display: grid;
    gap: var(--space-4);
  }
  .pair {
    display: grid;
    gap: var(--space-4);
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
  }
  .way {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    display: grid;
    gap: var(--space-3);
  }
  .way legend {
    font-weight: 600;
  }
  .way__choice {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-3);
    align-items: start;
    min-height: var(--target);
  }
  .way__choice span span {
    display: block;
  }
</style>
