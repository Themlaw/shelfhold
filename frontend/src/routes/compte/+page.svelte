<script lang="ts">
  // « Compte et sécurité »: the one door to what protects an account: the password, the passkeys,
  // the identity provider, and the devices signed in (with the way to close the others at once).
  // What is not for a role is not drawn: a child sees who changes her password and how to sign out
  // of the device in hand (she closes no session: a parent does, and the server refuses it to her),
  // an adult her password and her sessions plus the passkeys, and the administrator the sessions of
  // everyone too.
  import { onMount } from 'svelte';
  import { household, me, sessionRevoke, sessionsList, sessionsRevokeOthers } from '#lib/api/index.ts';
  import type { HouseholdOut, SessionItem } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { formatDateTime } from '#lib/i18n/format.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { signOut } from '#lib/session.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const guard = new Guard();
  const action = new AdminAction();
  let role = $state<string | null>(null);
  let sessions = $state<SessionItem[] | null>(null);
  let house = $state<HouseholdOut | null>(null); // a parent who is not the administrator: who settles what the children see
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const child = $derived(role === 'child');
  const admin = $derived(role === 'admin');
  // a username is written as a name, wherever it is read
  const named = (name: string) => name.charAt(0).toLocaleUpperCase() + name.slice(1);
  const others = $derived((sessions ?? []).filter((s) => !s.current));

  async function load(): Promise<void> {
    await guard.run(async () => {
      const who = await me({ throwOnError: true });
      role = who.data.role;
      // a child manages no session: her list is not even asked for
      sessions = role === 'child' ? [] : (await sessionsList({ throwOnError: true })).data.items;
      if (role === 'member') {
        // a help, never a gate: without it the section is simply not drawn
        house = await household({ throwOnError: true }).then((r) => r.data).catch(() => null);
      }
    });
  }
  onMount(load);

  let leaving = $state(false);
  let leaveFailed = $state(false);
  async function leave(): Promise<void> {
    leaving = true;
    leaveFailed = !(await signOut());
    leaving = false;
  }

  async function closeOthers(): Promise<void> {
    const ok = await action.act(async () => {
      await sessionsRevokeOthers({ headers: headers(), throwOnError: true });
    }, t('account.others_closed'));
    if (ok) await load();
  }

  async function closeOne(session: SessionItem): Promise<void> {
    const ok = await action.act(async () => {
      await sessionRevoke({ headers: headers(), path: { session_id: session.id }, throwOnError: true });
    }, t('account.one_closed'));
    if (ok) await load();
  }
</script>

<svelte:head><title>{t('nav.account')}</title></svelte:head>

<main class="page">
  <PageHead title={t('nav.account')} lede={child ? t('account.lede_child') : admin ? t('account.lede') : t('account.lede_adult')} />

  {#if guard.state === 'signed_out'}
    <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>{t('admin.signed_out')}</ErrorState>
  {:else if guard.state === 'forbidden' || guard.state === 'failed'}
    <ErrorState kind="server" title={t('account.failed_title')} headingLevel={2}>
      {t('account.failed')}
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else if sessions === null}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('account.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else}
    <section class="section" aria-labelledby="acc-secure">
      <div class="section-head"><h2 id="acc-secure">{t('account.access')}</h2></div>
      <ul class="doors" role="list">
        <li>
          <div>
            <strong>{t('account.password')}</strong>
            <p class="hint">{child ? t('account.password_help_child') : t('account.password_help')}</p>
          </div>
          {#if !child}<Button href="/compte/mot-de-passe" icon="key">{t('account.password_change')}</Button>{/if}
        </li>
        {#if admin}
          <li>
            <div>
              <strong>{t('nav.passkeys')}</strong>
              <p class="hint">{t('account.passkeys_help')}</p>
            </div>
            <Button href="/compte/passkeys">{t('account.manage')}</Button>
          </li>
          <li>
            <div>
              <strong>{t('account.oidc')}</strong>
              <p class="hint">{t('account.oidc_help')}</p>
            </div>
            <Button href="/reglages/compte/oidc">{t('account.manage')}</Button>
          </li>
        {/if}
      </ul>
    </section>

    {#if house}
      <section class="section" aria-labelledby="acc-house">
        <div class="section-head"><h2 id="acc-house">{t('account.house')}</h2></div>
        {#if house.admins.length > 0}
          <p>{t('account.house_admins', { names: house.admins.map(named).join(', '), count: house.admins.length })}</p>
        {/if}
        {#if house.children.length === 0}
          <p class="hint">{t('account.house_no_child')}</p>
        {:else}
          <ul class="doors" role="list" data-testid="house-children">
            {#each house.children as kid (kid.username)}
              <li>
                <div>
                  <p class="hint">
                    {t('account.house_child', {
                      name: kid.username,
                      works: kid.works,
                      limit:
                        kid.max_age_rating === null
                          ? ''
                          : kid.max_age_rating === 0
                            ? t('account.house_limit_all')
                            : t('account.house_limit', { age: t(kid.max_age_rating >= 99 ? 'age.x' : (`age.${kid.max_age_rating}` as MessageKey)) })
                    })}
                  </p>
                </div>
              </li>
            {/each}
          </ul>
        {/if}
        <p class="hint">
          {house.admins.length > 0
            ? t('account.house_help_named', { names: house.admins.map(named).join(', '), count: house.admins.length })
            : t('account.house_help')}
        </p>
      </section>
    {/if}

    {#if child}
      <section class="section" aria-labelledby="acc-device">
        <div class="section-head"><h2 id="acc-device">{t('account.device_child')}</h2></div>
        <p class="hint">{t('account.device_child_help')}</p>
        {#if leaveFailed}<Alert tone="danger" title={t('account.sign_out_failed_child')} live="assertive" />{/if}
        <div class="btn-row">
          <Button icon="logout" onclick={leave} loading={leaving}>{t('account.sign_out_child')}</Button>
        </div>
      </section>
    {:else}
    <section class="section" aria-labelledby="acc-sessions">
      <div class="section-head">
        <h2 id="acc-sessions">{t('account.sessions')}</h2>
        {#if admin}<Button href="/compte/sessions" variant="ghost">{t('account.all_sessions')}</Button>{/if}
      </div>
      <p class="hint">{t('account.sessions_help')}</p>
      {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
      {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}
      {#if sessions.length === 0}
        <EmptyState title={t('account.sessions_none')} headingLevel={3} art={false} />
      {:else}
        <ul class="sessions" role="list" data-testid="sessions">
          {#each sessions as session (session.id)}
            <li>
              <div>
                <strong>{session.device ?? t('account.device_unknown')}</strong>
                {#if session.current}<Badge tone="accent">{t('account.this_one')}</Badge>{/if}
                <p class="hint">
                  {t('account.seen', { when: formatDateTime(session.last_seen_at) })}
                  · {t('account.opened', { when: formatDateTime(session.created_at) })}
                  {#if session.ip}· {session.ip}{/if}
                </p>
              </div>
              {#if !session.current}
                <Button
                  size="sm"
                  variant="danger-ghost"
                  aria-label={t('account.close_named', { device: session.device ?? t('account.device_unknown') })}
                  onclick={() => closeOne(session)}>{t('account.close')}</Button
                >
              {/if}
            </li>
          {/each}
        </ul>
        {#if others.length > 0}
          <div class="btn-row">
            <Button variant="danger-ghost" icon="logout" onclick={closeOthers} loading={action.busy}>
              {t('account.close_others', { count: others.length })}
            </Button>
          </div>
        {:else}
          <p class="hint">{t('account.only_this')}</p>
        {/if}
      {/if}
    </section>
    {/if}
  {/if}

  {#if guard.reauthMethods}
    <ReauthPrompt methods={guard.reauthMethods} ondone={() => guard.afterReauth()} oncancel={() => guard.cancelReauth()} />
  {/if}
  {#if action.reauthMethods}
    <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
  {/if}
</main>

<style>
  .doors,
  .sessions {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .doors > li,
  .sessions > li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-4);
    padding-block: var(--space-3);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  p {
    margin: 0;
  }
</style>
