<script lang="ts">
  // « Clés d'API » (EF-USR-003, EF-USR-024): the administrator makes, renews and revokes the keys
  // of scripts and tools without the command line. The whole key comes back once, in the answer of
  // the creation or of the renewal, and lives in this component's memory only: never in the
  // address or the browser's storage, and it is dropped when it is noted or the screen is left.
  import { onDestroy, onMount, tick } from 'svelte';
  import { apiKeysCreate, apiKeysList, apiKeysRevoke, apiKeysRotate } from '#lib/api/index.ts';
  import type { ApiKeyIn, ApiKeyOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { formatDateTime } from '#lib/i18n/format.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import SecretOnce from '#lib/ui/molecules/SecretOnce.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  type Scope = NonNullable<ApiKeyIn['scope']>;
  const SCOPES: Array<[Scope, MessageKey]> = [
    ['read', 'admin.keys.scope_read'],
    ['request', 'admin.keys.scope_request'],
    ['metrics', 'admin.keys.scope_metrics'],
    ['admin', 'admin.keys.scope_admin']
  ];

  const guard = new Guard();
  const action = new AdminAction();
  let keys = $state<ApiKeyOut[] | null>(null);
  let name = $state('');
  let scope = $state<Scope>('read');
  let subject = $state('');
  let days = $state('');
  let shown = $state<{ prefix: string; value: string } | null>(null);
  let secretBox = $state<HTMLElement | null>(null);
  let asking = $state<{ key: ApiKeyOut; what: 'revoke' | 'rotate' } | null>(null);
  let askOpen = $state(false);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const labelOf = (key: ApiKeyOut): string => key.name ?? key.prefix;
  const scopeLabel = (value: string): string => {
    const found = SCOPES.find(([id]) => id === value);
    return found ? t(found[1]) : value;
  };
  const active = $derived((keys ?? []).filter((k) => !k.revoked_at));
  const revoked = $derived((keys ?? []).filter((k) => k.revoked_at));

  async function load(): Promise<void> {
    await guard.run(async () => {
      const { data } = await apiKeysList({ throwOnError: true });
      keys = data.items;
    });
  }
  onMount(load);
  // leaving the screen takes the key out of the page, by every way out
  onDestroy(forget);

  function forget(): void {
    shown = null;
  }

  async function reveal(prefix: string, value: string): Promise<void> {
    shown = { prefix, value };
    await tick();
    secretBox?.scrollIntoView?.({ block: 'start', behavior: 'instant' });
    secretBox?.focus({ preventScroll: true });
  }

  function lifetime(): number | null {
    const n = Number.parseInt(days, 10);
    return Number.isFinite(n) && n > 0 ? n : null;
  }

  /** How a script uses the key: it is sent in the `Authorization` header, never in the address. */
  const curlExample = (value: string): string =>
    `curl -H "Authorization: Bearer ${value}" ${typeof window === 'undefined' ? '' : window.location.origin}/api/v1/works`;

  async function create(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const body: ApiKeyIn = {
      name: name.trim() || null,
      scope,
      subject: scope === 'request' ? subject.trim() || null : null,
      expires_days: lifetime()
    };
    const ok = await action.act(async () => {
      const { data } = await apiKeysCreate({ headers: headers(), body, throwOnError: true });
      await reveal(data.prefix, data.value);
    });
    if (ok) {
      name = '';
      days = '';
      await load();
    }
  }

  async function rotate(key: ApiKeyOut): Promise<void> {
    const ok = await action.act(async () => {
      const { data } = await apiKeysRotate({
        headers: headers(),
        path: { prefix: key.prefix },
        body: { expires_days: lifetime() },
        throwOnError: true
      });
      await reveal(data.prefix, data.value);
    });
    if (ok) await load();
  }

  async function revoke(key: ApiKeyOut): Promise<void> {
    const ok = await action.act(async () => {
      await apiKeysRevoke({ headers: headers(), path: { prefix: key.prefix }, throwOnError: true });
      if (shown?.prefix === key.prefix) forget();
    }, t('admin.keys.revoked', { name: labelOf(key) }));
    if (ok) await load();
  }

  function ask(key: ApiKeyOut, what: 'revoke' | 'rotate'): void {
    asking = { key, what };
    askOpen = true;
  }
</script>

<svelte:head><title>{t('admin.keys.title')}</title></svelte:head>

<main class="page">
  <PageHead
    title={t('admin.keys.title')}
    lede={t('admin.keys.lede')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('admin.keys.title') }]}
  />

  {#if guard.state === 'forbidden'}
    <ErrorState kind="forbidden" title={t('admin.keys.forbidden_title')} headingLevel={2}>
      {t('admin.keys.forbidden')}
    </ErrorState>
  {:else if guard.state === 'signed_out'}
    <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>{t('admin.signed_out')}</ErrorState>
  {:else if guard.state === 'failed'}
    <ErrorState kind="server" title={t('admin.keys.failed_title')} headingLevel={2}>
      {t('admin.keys.failed')}
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else}
    {#if shown}
      <div class="secret" bind:this={secretBox} tabindex="-1">
        <SecretOnce
          title={t('admin.keys.once_title')}
          note={t('admin.keys.once_note')}
          fields={[
            { label: t('admin.keys.prefix'), value: shown.prefix, testid: 'key-prefix' },
            { label: t('admin.keys.value'), value: shown.value, secret: true, testid: 'key-value' },
            { label: t('admin.keys.example'), value: curlExample(shown.value), testid: 'key-example' }
          ]}
          footnote={t('admin.keys.example_note')}
          ackLabel={t('admin.keys.noted')}
          onack={forget}
        />
      </div>
    {/if}
    {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
    {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}

    <section class="section" aria-labelledby="new-key">
      <div class="section-head"><h2 id="new-key">{t('admin.keys.new')}</h2></div>
      <form class="new" onsubmit={create} aria-labelledby="new-key">
        <Field label={t('admin.keys.name')} hint={t('admin.keys.name_help')}>
          {#snippet children(control)}<Input {...control} bind:value={name} maxlength={80} autocomplete="off" />{/snippet}
        </Field>
        <Field label={t('admin.keys.scope')} hint={t(scope === 'admin' ? 'admin.keys.scope_admin_help' : 'admin.keys.scope_help')}>
          {#snippet children(control)}
            <Select {...control} bind:value={scope} options={SCOPES.map(([id, label]) => ({ value: id, label: t(label) }))} />
          {/snippet}
        </Field>
        {#if scope === 'request'}
          <Field label={t('admin.keys.subject')} hint={t('admin.keys.subject_help')} required>
            {#snippet children(control)}<Input {...control} bind:value={subject} autocomplete="off" />{/snippet}
          </Field>
        {/if}
        <Field label={t('admin.keys.days')} hint={t('admin.keys.days_help')}>
          {#snippet children(control)}<Input {...control} type="number" min="1" max="3650" bind:value={days} />{/snippet}
        </Field>
        <div class="btn-row">
          <Button type="submit" variant="primary" icon="plus" loading={action.busy} disabled={action.busy || (scope === 'request' && !subject.trim())}>
            {t('admin.keys.create')}
          </Button>
        </div>
      </form>
    </section>

    <section class="section" aria-labelledby="key-list">
      <div class="section-head"><h2 id="key-list">{t('admin.keys.list')}</h2></div>
      {#if keys === null}
        <div aria-busy="true">
          <p class="visually-hidden" role="status">{t('admin.keys.loading')}</p>
          <Skeleton /><Skeleton short />
        </div>
      {:else if active.length === 0}
        <EmptyState title={t('admin.keys.none')} headingLevel={3} art={false}>{t('admin.keys.none_help')}</EmptyState>
      {:else}
        <ul class="entries" role="list">
          {#each active as key (key.prefix)}
            <li class="key">
              <div class="key__text">
                <p class="key__name">{labelOf(key)} <code>{key.prefix}</code></p>
                <p class="key__meta">
                  {#each key.scopes as s (s)}<Badge tone={s === 'admin' ? 'warning' : 'neutral'}>{scopeLabel(s)}</Badge>{/each}
                  {#if key.subject}<span>{t('admin.keys.acts_as', { name: key.subject })}</span>{/if}
                  <span class="hint">
                    {key.last_used_at ? t('admin.keys.last_used', { date: formatDateTime(key.last_used_at) }) : t('admin.keys.never_used')}
                    · {key.expires_at ? t('admin.keys.expires', { date: formatDateTime(key.expires_at) }) : t('admin.keys.no_expiry')}
                  </span>
                </p>
              </div>
              <div class="btn-row">
                <Button size="sm" icon="refresh" onclick={() => ask(key, 'rotate')}>{t('admin.keys.rotate')}</Button>
                <Button size="sm" variant="danger-ghost" icon="trash" onclick={() => ask(key, 'revoke')}>{t('admin.keys.revoke')}</Button>
              </div>
            </li>
          {/each}
        </ul>
      {/if}
      {#if revoked.length > 0}
        <p class="hint">{t('admin.keys.revoked_count', { count: revoked.length })}</p>
      {/if}
    </section>
  {/if}

  {#if guard.reauthMethods}
    <ReauthPrompt methods={guard.reauthMethods} ondone={() => guard.afterReauth()} oncancel={() => guard.cancelReauth()} />
  {/if}
  {#if action.reauthMethods}
    <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
  {/if}
</main>

{#if asking}
  <ConfirmDialog
    bind:open={askOpen}
    title={asking.what === 'revoke'
      ? t('admin.keys.revoke_title', { name: labelOf(asking.key) })
      : t('admin.keys.rotate_title', { name: labelOf(asking.key) })}
    message={asking.what === 'revoke' ? t('admin.keys.revoke_message') : t('admin.keys.rotate_message')}
    confirmLabel={asking.what === 'revoke' ? t('admin.keys.revoke') : t('admin.keys.rotate_confirm')}
    tone={asking.what === 'revoke' ? 'danger' : 'primary'}
    onconfirm={async () => {
      const current = asking;
      if (!current) return;
      if (current.what === 'revoke') await revoke(current.key);
      else await rotate(current.key);
    }}
  />
{/if}

<style>
  .secret {
    margin-bottom: var(--space-5);
  }
  .new {
    display: grid;
    gap: var(--space-4);
    max-inline-size: var(--form-max);
  }
  .key {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding-block: var(--space-3);
  }
  .key p {
    margin: 0;
  }
  .key__name {
    font: 600 var(--step-1) / var(--leading-tight) var(--font-text);
    overflow-wrap: anywhere;
  }
  .key__meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-3);
    color: var(--color-muted);
  }
</style>
