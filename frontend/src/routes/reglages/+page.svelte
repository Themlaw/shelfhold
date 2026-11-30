<script lang="ts">
  // Settings in three levels (EF-UX-009). The server decides what each row is: its level, whether
  // it is locked (set by the environment or fixed by this release) and whether it is secret. The
  // screen draws that and decides nothing, so a new setting needs no change here.
  import { onMount } from 'svelte';
  import { listTargets } from '#lib/admin/api.ts';
  import { client } from '#lib/api/client.gen.ts';
  import { gettingStarted, me, oidcIdentities, readConfig, patchConfig } from '#lib/api/index.ts';
  import type { ConfigRow } from '#lib/api/types.gen.ts';
  import { hasMessage, t, type MessageKey } from '#lib/i18n/index.ts';
  import { isForbidden, needsReauth, problemOf } from '#lib/triage.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import type { IconName } from '#lib/ui/atoms/icons.ts';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import SettingRow from '#lib/ui/molecules/SettingRow.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import SettingsForm from '#lib/ui/organisms/SettingsForm.svelte';

  const LEVELS = ['essential', 'advanced', 'expert'] as const;

  let items = $state<ConfigRow[]>([]);
  let adminOnly = $state(false);
  let role = $state('');
  let canChangePassword = $state(false);
  let providerConfigured = $state<boolean | null>(null);
  // Is there a Kavita to speak of? null while unknown (the links stay: the server refuses what is not
  // for this role, and the next screen says it)
  let hasKavita = $state<boolean | null>(null);
  let loaded = $state(false);
  let setupRemaining = $state(0); // the getting-started steps still to do (the admin's hub entry)
  let failed = $state(false);
  let message = $state('');
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  const originOf = (row: ConfigRow): string => row.overridden_by ?? row.source;
  const originText = (row: ConfigRow): string => {
    const key = `settings.origin.${originOf(row)}`;
    return t('settings.origin', { origin: hasMessage(key) ? t(key) : originOf(row) });
  };
  const helpOf = (row: ConfigRow): string | null => {
    const key = `settings.help.${row.key}`;
    return hasMessage(key) ? t(key) : null;
  };
  const labelOf = (row: ConfigRow): string => {
    const key = `settings.label.${row.key}`;
    if (hasMessage(key)) return t(key);
    if (row.key.startsWith('path_map.')) return `${t('settings.label.path_map')} — ${row.key.slice('path_map.'.length)}`;
    return row.key;
  };
  const shown = (value: unknown): string => {
    if (typeof value === 'string' && hasMessage(`settings.value.${value}`)) {
      return t(`settings.value.${value}` as MessageKey);
    }
    return typeof value === 'string' ? value : JSON.stringify(value ?? '');
  };

  // What the account sections need to know, asked beside the config: a failure only keeps the
  // entries the server could still open, it never blocks the page.
  async function learnWho(): Promise<void> {
    try {
      const who = (await me({ throwOnError: true })).data;
      role = who.role;
      canChangePassword = who.can_change_password;
    } catch {
      role = '';
    }
    if (role === 'child') return; // the provider link is refused to a child: nothing to ask
    try {
      const own = (await me({ throwOnError: true })).data.id;
      const { data } = await client.get({
        url: '/api/v1/profiles/{user_id}/kavita-destinations',
        path: { user_id: own },
        throwOnError: true
      });
      hasKavita = ((data as { items?: unknown[] }).items ?? []).length > 0;
    } catch {
      hasKavita = null;
    }
    if (role === 'admin') {
      try {
        hasKavita = (await listTargets()).items.some((row) => row.kind === 'kavita');
      } catch {
        /* keep what the profile's own answer said */
      }
    }
    try {
      providerConfigured = (await oidcIdentities({ throwOnError: true })).data.configured_issuer != null;
    } catch {
      providerConfigured = null;
    }
  }

  async function load(): Promise<void> {
    const who = learnWho();
    try {
      const { data } = await readConfig({ throwOnError: true });
      items = data.items;
      try {
        setupRemaining = (await gettingStarted({ throwOnError: true })).data.remaining;
      } catch {
        setupRemaining = 0; // the entry is simply not offered
      }
    } catch (error) {
      failed = true;
      if (isForbidden(error)) adminOnly = true;
      message = isForbidden(error) ? t('settings.admin_only') : t('settings.error');
    }
    await who;
    loaded = true;
  }

  onMount(load);

  async function save(key: string, value: string): Promise<void> {
    failed = false;
    message = '';
    try {
      const { data } = await patchConfig({
        headers: headers(),
        body: { values: { [key]: value } },
        throwOnError: true
      });
      items = data.items;
      message = t('settings.saved');
    } catch (error) {
      if (needsReauth(error)) {
        retry = () => save(key, value);
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
        return;
      }
      failed = true;
      message =
        problemOf(error).code === 'config.key_readonly'
          ? t('settings.locked_refused')
          : t('settings.refused');
    }
  }

  function afterReauth(): void {
    const again = retry;
    retry = null;
    reauthMethods = null;
    if (again) void again();
  }

  function cancelReauth(): void {
    retry = null;
    reauthMethods = null;
  }

  type Entry = { href: string; label: string; icon: IconName };
  // Only what the server lets this role open (it refuses nothing here that is drawn): a child
  // has no Kavita key of their own nor a provider to link, and nobody sees a provider that is
  // not configured.
  const mine = $derived.by((): Entry[] => {
    const entries: Entry[] = [
      { href: '/reglages/notifications', label: t('settings.link.notifications'), icon: 'send' },
      { href: '/reglages/apparence', label: t('settings.link.appearance'), icon: 'sun' }
    ];
    if (canChangePassword) {
      entries.push({ href: '/compte/mot-de-passe', label: t('password.title'), icon: 'lock' });
    }
    if (role !== 'child') {
      if (hasKavita !== false) {
        entries.push({ href: '/reglages/compte-kavita', label: t('kavita.title'), icon: 'plug' });
      }
      if (providerConfigured !== false) {
        entries.push({ href: '/reglages/compte/oidc', label: t('oidc.title'), icon: 'key' });
      }
    }
    return entries;
  });
  const admin = $derived.by((): { title: string; entries: Entry[] }[] => [
    {
      title: t('settings.group.library'),
      entries: [
        { href: '/reglages/profils', label: t('settings.link.profiles'), icon: 'users' },
        { href: '/reglages/etageres', label: t('shelves.title'), icon: 'books' },
        { href: '/reglages/destinations', label: t('destinations.title'), icon: 'send' },
        ...(hasKavita === false ? [] : [{ href: '/reglages/adoption', label: t('settings.link.adoption'), icon: 'inbox' as IconName }]),
        { href: '/a-classer', label: t('settings.link.to_rate'), icon: 'stamp' },
        { href: '/corbeille', label: t('settings.link.trash'), icon: 'trash' }
      ]
    },
    {
      title: t('settings.group.instance'),
      entries: [
        { href: '/sante', label: t('settings.link.health'), icon: 'pulse' },
        { href: '/sante/stockage', label: t('settings.link.storage'), icon: 'drive' },
        { href: '/activite/file', label: t('settings.link.queue'), icon: 'tasks' },
        { href: '/activite/historique', label: t('settings.link.history'), icon: 'clock' },
        { href: '/sources', label: t('settings.link.sources'), icon: 'antenna' },
        { href: '/reglages/webhooks', label: t('webhooks.title'), icon: 'plug' },
        { href: '/reglages/avance/cles-api', label: t('admin.keys.title'), icon: 'key' }
      ]
    },
    {
      title: t('settings.group.devices'),
      entries: [
        { href: '/appareils', label: t('settings.link.devices'), icon: 'device' },
        { href: '/appareils/jetons', label: t('settings.link.device_tokens'), icon: 'key' }
      ]
    }
  ]);

  const groups = $derived.by(() => {
    const grouped: Record<ConfigRow['level'], ConfigRow[]> = {
      essential: [],
      advanced: [],
      expert: []
    };
    for (const row of items) grouped[row.level].push(row);
    return grouped;
  });
</script>

<svelte:head>
  <title>{t('settings.title')}</title>
</svelte:head>

<main class="page">
  <!-- nothing of the settings is drawn before the server answered: a role it refuses never sees the headings -->
  {#if loaded}
    <PageHead title={t('settings.title')} lede={adminOnly ? undefined : t('settings.lede')} />
  {/if}

  {#if loaded}
  <nav aria-label={t('settings.mine')} class="hub">
    <h2 class="visually-hidden">{t('settings.mine')}</h2>
    {#if !adminOnly}
      {#if setupRemaining > 0}
        <section class="hub__group hub__setup">
          <h3>{t('settings.link.setup')}</h3>
          <ul>
            <li>
              <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
              <a href="/mise-en-route"><Icon name="toc" />{t('health.setup_left', { count: setupRemaining })}</a>
            </li>
          </ul>
        </section>
      {/if}
      {#each admin as group (group.title)}
        <section class="hub__group">
          <h3>{group.title}</h3>
          <ul>
            {#each group.entries as entry (entry.href)}
              <li>
                <!-- eslint-disable svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
                {#if entry.href === '/a-classer'}
                  <a href="/a-classer"><Icon name={entry.icon} />{entry.label}</a>
                {:else if entry.href === '/corbeille'}
                  <a href="/corbeille"><Icon name={entry.icon} />{entry.label}</a>
                {:else if entry.href === '/appareils'}
                  <a href="/appareils"><Icon name={entry.icon} />{entry.label}</a>
                {:else}
                  <a href={entry.href}><Icon name={entry.icon} />{entry.label}</a>
                {/if}
                <!-- eslint-enable svelte/no-navigation-without-resolve -->
              </li>
            {/each}
          </ul>
        </section>
      {/each}
    {/if}
    <section class="hub__group">
      <h3>{t('settings.group.mine')}</h3>
      <ul>
        {#each mine as entry (entry.href)}
          <li>
            <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
            <a href={entry.href}><Icon name={entry.icon} />{entry.label}</a>
          </li>
        {/each}
      </ul>
    </section>
  </nav>
  {/if}

  {#if message && !adminOnly}
    <Alert tone={failed ? 'danger' : 'success'} title={message} live={failed ? 'assertive' : 'polite'} />
  {/if}

  {#if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('settings.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else if adminOnly}
    <!-- the refusal only when nothing of the page is open to this role: no entry above, no contradiction -->
    {#if mine.length === 0}
      <ErrorState kind="forbidden" title={t('error.forbidden.title')} headingLevel={2}>
        <p>{t('error.forbidden.body')}</p>
        {#snippet actions()}<Button href="/" icon="home">{t('error.back_home')}</Button>{/snippet}
      </ErrorState>
    {/if}
  {:else}
    {#each LEVELS as level (level)}
      <section class="section" data-level={level} aria-labelledby={`level-${level}`}>
        <div class="section-head"><h2 id={`level-${level}`}>{t(`settings.level.${level}`)}</h2></div>
        <SettingsForm label={t(`settings.level.${level}`)}>
          {#each groups[level] as row (row.key)}
            <div data-testid="setting-field" data-key={row.key}>
              <SettingRow label={labelOf(row)} meta={row.key} help={helpOf(row) ?? undefined}>
                {#snippet children(control)}
                  {#if row.secret}
                    <p class="origin"><Icon name="lock" size="sm" />{t('settings.secret')}</p>
                  {:else}
                    <Input
                      {...control}
                      mono
                      type="text"
                      value={shown(row.value)}
                      disabled={row.locked}
                      onchange={(e: Event) => save(row.key, (e.target as HTMLInputElement).value)}
                    />
                    {#if row.locked}
                      <p class="origin"><Icon name="lock" size="sm" />{originText(row)}</p>
                    {/if}
                  {/if}
                  {#if row.warning}
                    <p class="warn"><Icon name="alert" size="sm" />{row.warning}</p>
                  {/if}
                {/snippet}
              </SettingRow>
            </div>
          {/each}
        </SettingsForm>
      </section>
    {/each}
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={cancelReauth} />
  {/if}
</main>

<style>
  .hub {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
    gap: var(--space-5) var(--space-6);
    margin-bottom: var(--space-6);
  }
  .hub__group h3 {
    margin: 0 0 var(--space-2);
    padding-bottom: var(--space-1);
    border-bottom: var(--rule-hair) solid var(--color-ink);
    font-size: var(--step-1);
  }
  .hub ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .hub a {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: 2.75rem;
    color: var(--color-ink);
    text-decoration: none;
    overflow-wrap: anywhere;
  }
  .hub a:hover {
    color: var(--color-accent-text);
    text-decoration: underline;
  }
  .origin {
    display: flex;
    gap: var(--space-1);
    align-items: flex-start;
    margin: var(--space-1) 0 0;
    font-size: var(--step--1);
    color: var(--color-muted);
    overflow-wrap: anywhere;
  }
  .warn {
    display: flex;
    gap: var(--space-1);
    margin: var(--space-1) 0 0;
    color: var(--color-warn);
    font-size: var(--step--1);
  }
</style>
