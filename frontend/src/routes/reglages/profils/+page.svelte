<script lang="ts">
  // Profile screens (EF-USR-001, EF-USR-016): the administrator's, nobody else's. The server is the
  // gate (a member, a child and a key are refused, a stale session is asked to prove again); this
  // screen only shows what it was given and asks for the password in place when told to.
  import { onMount, tick } from 'svelte';
  import {
    createProfile,
    listProfiles,
    profilesOverview,
    removeProfile,
    setSourcePolicy,
    setLanguage,
    setVisibility,
    sourcePolicies,
    updateProfile
  } from '#lib/api/index.ts';
  import type { PolicyOut, ProfileOut, ProfileOverviewOut, ProfilesOverviewOut } from '#lib/api/types.gen.ts';
  import ProfileAdminTools from '#lib/components/ProfileAdminTools.svelte';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t, formatDate, formatNumber, type MessageKey } from '#lib/i18n/index.ts';
  import Avatar from '#lib/ui/atoms/Avatar.svelte';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Segmented from '#lib/ui/atoms/Segmented.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import AgeScale, { type AgeStep } from '#lib/ui/molecules/AgeScale.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import SettingRow from '#lib/ui/molecules/SettingRow.svelte';
  import type { Column } from '#lib/ui/molecules/TableRow.svelte';
  import DataTable from '#lib/ui/organisms/DataTable.svelte';
  import { csrfToken } from '#lib/passkeys.ts';
  import { isForbidden, needsReauth, problemOf } from '#lib/triage.ts';

  const MARKS = [0, 10, 12, 13, 16, 18]; // the marks of the age rule, below
  const ROLES = ['admin', 'member', 'child'] as const;
  const VISIBILITIES = ['private', 'household'] as const;

  let profiles = $state<ProfileOut[]>([]);
  let policies = $state<Record<string, PolicyOut[]>>({});
  let overview = $state<ProfilesOverviewOut | null>(null);
  let adminOnly = $state(false);
  let failed = $state(false);
  let loaded = $state(false);
  let removing = $state<ProfileOut | null>(null);
  let removeOpen = $state(false);
  let message = $state('');
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;

  // One editor at a time: the chosen profile, or the creation form (`creating`).
  let selectedId = $state<string | null>(null);
  let creating = $state(false);
  const selected = $derived(profiles.find((profile) => profile.id === selectedId) ?? null);
  const COLUMNS: readonly Column[] = [
    { key: 'username', label: t('profiles.name'), primary: true },
    { key: 'role', label: t('profiles.role') },
    { key: 'age', label: t('profiles.age') },
    { key: 'visibility', label: t('profiles.visibility') },
    { key: 'last_read', label: t('profiles.last_read') },
    { key: 'devices', label: t('profiles.devices') }
  ];

  let newName = $state('');
  let newPassword = $state('');
  let newPasswordError = $state<string | null>(null);
  let newFormError = $state<string | null>(null);
  let newForm = $state<HTMLFormElement | null>(null);
  let newRole = $state<(typeof ROLES)[number]>('member');
  let newAge = $state<string>(''); // a mark of the age rule (a list, never a free number), '' while unchosen
  let newNameError = $state<string | null>(null);
  let newAgeError = $state<string | null>(null);
  let newCanRate = $state(false);
  let creatingNow = $state(false);
  // told under the table, next to the row it is about
  let createdNotice = $state('');
  const MIN_PASSWORD = 10; // the rule of the server (credentials.py), told before it is asked

  // A name that differs from a profile of the house only by case or accents reads the same on the
  // sign-in screen: warned about in the form, never refused here (the server decides).
  const plain = (text: string): string =>
    text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLocaleLowerCase();
  const lookalike = $derived(
    newName.trim() === '' ? undefined : profiles.find((profile) => plain(profile.username) === plain(newName))
  );
  // the ceiling follows the role: the text and the field are about the chosen one
  const newChild = $derived(newRole === 'child');

  // a correction clears the complaint about it
  $effect(() => {
    void newName;
    newNameError = null;
    newFormError = null;
  });
  $effect(() => {
    void newPassword;
    newPasswordError = null;
    newFormError = null;
  });
  $effect(() => {
    void newAge;
    void newRole;
    newAgeError = null;
    newFormError = null;
  });

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  async function load(): Promise<void> {
    try {
      const { data } = await listProfiles({ throwOnError: true });
      profiles = data.items;
      if (!creating && !profiles.some((profile) => profile.id === selectedId)) selectedId = profiles[0]?.id ?? null;
    } catch (error) {
      failed = true;
      adminOnly = isForbidden(error);
      message = adminOnly ? t('profiles.admin_only') : t('profiles.error');
      return;
    }
    const read: Record<string, PolicyOut[]> = {};
    for (const profile of profiles) {
      try {
        const { data } = await sourcePolicies({
          path: { profile_id: profile.id },
          throwOnError: true
        });
        read[profile.id] = data.items;
      } catch {
        read[profile.id] = [];
      }
    }
    policies = read;
    await loadOverview();
  }

  // What the library shows at each mark of the age rule, and per profile the last reading and the
  // e-readers. A failure is not an error of the screen: the figures are simply not printed.
  async function loadOverview(): Promise<void> {
    const own = profiles.flatMap((profile) =>
      profile.max_age_rating !== null && !MARKS.includes(profile.max_age_rating) ? [profile.max_age_rating] : []
    );
    try {
      const { data } = await profilesOverview({
        query: { ceiling: [...new Set([...MARKS, ...own])] },
        throwOnError: true
      });
      overview = data;
    } catch {
      overview = null;
    }
  }

  async function first(): Promise<void> {
    await load();
    loaded = true;
  }

  // The marks of the age rule: the ceilings the library knows, plus the child's own when it is
  // none of them (a ceiling of 7 must not be shown as another one).
  function steps(current: number | null): AgeStep[] {
    const values = current !== null && !MARKS.includes(current) ? [...MARKS, current].sort((a, b) => a - b) : MARKS;
    return [
      ...values.map((value) => ({ value, label: value === 0 ? t('age.0') : `${formatNumber(value)}+` })),
      { value: null, label: t('profiles.age_none') }
    ];
  }
  // works per mark (the key of an AgeScale step), when the server gave them
  const counts = $derived<Record<string, number> | undefined>(
    overview
      ? {
          ...Object.fromEntries(overview.steps.map((step) => [String(step.ceiling), step.works])),
          none: overview.total_works
        }
      : undefined
  );
  const overviewOf = (id: string): ProfileOverviewOut | undefined => overview?.profiles.find((p) => p.profile_id === id);
  const ageText = (age: number | null) => (age === null ? t('profiles.age_none') : age === 0 ? t('age.0') : `${formatNumber(age)}+`);
  // Which ceiling fits which age of child: the highest mark that is not above the child's age
  // (0 = « Tous publics » up to 9 years; 10+ from 10 to 11; 12+ at 12; 13+ from 13 to 15; 16+ at 16
  // and 17; 18+ from 18).
  const ageRange = (mark: number): string => t(`profiles.age_range.${mark}` as MessageKey);
  const roleName = (role: string) => t(`profiles.role.${role}` as MessageKey);
  const kindOf = (role: string): 'admin' | 'child' | 'adult' => (role === 'admin' ? 'admin' : role === 'child' ? 'child' : 'adult');

  const askRemove = (profile: ProfileOut) => {
    removing = profile;
    removeOpen = true;
  };

  onMount(first);

  async function run(action: () => Promise<void>, done: string): Promise<void> {
    failed = false;
    message = '';
    try {
      await action();
      await load();
      if (!failed) message = done; // a failed reload says so instead
    } catch (error) {
      if (needsReauth(error)) {
        retry = () => run(action, done);
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
      } else {
        failed = true;
        message = t('profiles.refused');
      }
    }
  }

  /** Every complaint at once, on the first submit: nothing waits for the server to be told. */
  function validate(): boolean {
    newNameError = newName.trim() === '' ? t('profiles.name_required') : null;
    newPasswordError =
      newPassword.length === 0
        ? t('profiles.password_required')
        : newPassword.length < MIN_PASSWORD
          ? t('profiles.password_too_short')
          : null;
    newAgeError = newChild && newAge === '' ? t('profiles.age_required') : null;
    newFormError = newNameError || newPasswordError || newAgeError ? t('profiles.form_invalid') : null;
    return newFormError === null;
  }

  function resetForm(): void {
    newName = '';
    newPassword = ''; // a secret never stays in the field once it is sent
    newRole = 'member';
    newAge = '';
    newCanRate = false;
  }

  async function doCreate(): Promise<void> {
    failed = false;
    message = '';
    createdNotice = '';
    if (!validate()) return;
    creatingNow = true;
    try {
      const { data: made } = await createProfile({
        headers: headers(),
        body: {
          username: newName.trim(),
          password: newPassword,
          role: newRole,
          max_age_rating: newChild ? Number(newAge) : null,
          can_rate: newChild ? false : newCanRate
        },
        throwOnError: true
      });
      resetForm();
      selectedId = made.id;
      creating = false;
      await load();
      createdNotice = t('profiles.created', { name: made.username });
      void tick().then(() =>
        document
          .querySelector<HTMLElement>(`[data-profile="${made.id}"]`)
          ?.scrollIntoView?.({ block: 'center', behavior: 'instant' })
      );
    } catch (error) {
      if (needsReauth(error)) {
        retry = () => doCreate();
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
        return;
      }
      // the field tells its own refusal; a short sentence near the button tells that it failed
      const reason = problemOf(error).reason;
      if (reason === 'password_too_short') newPasswordError = t('profiles.password_too_short');
      else if (reason === 'password_too_long') newPasswordError = t('profiles.password_too_long');
      newFormError = newPasswordError ? t('profiles.form_invalid') : t('profiles.refused');
    } finally {
      creatingNow = false;
    }
  }

  // The form opens under the list, often out of sight: bring it in view and put the focus on its first field.
  function openForm(): void {
    creating = true;
    newPasswordError = null;
    newFormError = null;
    createdNotice = '';
    message = '';
    void tick().then(() => {
      newForm?.scrollIntoView?.({ block: 'start' });
      newForm?.querySelector<HTMLInputElement>('input')?.focus({ preventScroll: true });
    });
  }

  function create(event: SubmitEvent): void {
    event.preventDefault();
    void doCreate();
  }

  function update(profile: ProfileOut, patch: { max_age_rating?: number | null; can_rate?: boolean }): void {
    void run(async () => {
      await updateProfile({
        headers: headers(),
        path: { profile_id: profile.id },
        body: patch,
        throwOnError: true
      });
    }, t('profiles.saved'));
  }

  function chooseVisibility(profile: ProfileOut, visibility: 'private' | 'household'): void {
    void run(async () => {
      await setVisibility({
        headers: headers(),
        path: { profile_id: profile.id },
        body: { visibility },
        throwOnError: true
      });
    }, t('profiles.saved'));
  }

  function chooseLanguage(profile: ProfileOut, language: 'fr' | 'en'): void {
    void run(async () => {
      await setLanguage({
        headers: headers(),
        path: { profile_id: profile.id },
        body: { language },
        throwOnError: true
      });
    }, t('profiles.saved'));
  }

  function choosePolicy(profile: ProfileOut, source: string, policy: string): void {
    void run(async () => {
      await setSourcePolicy({
        headers: headers(),
        path: { profile_id: profile.id, source_key: source },
        body: { policy },
        throwOnError: true
      });
    }, t('profiles.saved'));
  }

  function remove(profile: ProfileOut): void {
    void run(async () => {
      await removeProfile({
        headers: headers(),
        path: { profile_id: profile.id },
        throwOnError: true
      });
    }, t('profiles.removed'));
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
</script>

<svelte:head>
  <title>{t('profiles.title')}</title>
</svelte:head>

<main class="page">
  <div class="running-head">
    <span>{t('nav.group.family')}</span>
    {#if loaded && !adminOnly && !failed}<span class="running-head__folio">{t('profiles.count', { count: profiles.length })}</span>{/if}
  </div>
  <div class="page-head">
    <div class="page-head__text">
      <h1 class="page-title">{t('profiles.title')}</h1>
      <p class="lede">{t('profiles.lede')}</p>
    </div>
    {#if loaded && !adminOnly && !(failed && profiles.length === 0)}
      <div class="page-head__actions">
        <Button variant="primary" icon="plus" onclick={openForm}>{t('profiles.new')}</Button>
      </div>
    {/if}
  </div>


  {#if message && loaded && !adminOnly && !(failed && profiles.length === 0)}
    <div class="notice">
      <Alert tone={failed ? 'danger' : 'success'} title={message} live={failed ? 'assertive' : 'polite'} />
    </div>
  {/if}

  {#if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('profiles.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else if adminOnly}
    <ErrorState kind="forbidden" title={t('profiles.admin_only_title')} headingLevel={2}>
      {t('profiles.admin_only')}
    </ErrorState>
  {:else if failed && profiles.length === 0}
    <ErrorState kind="server" title={t('profiles.error_title')} headingLevel={2}>
      {message}
      {#snippet actions()}<Button icon="refresh" onclick={() => void first()}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else}
    <section class="section" aria-labelledby="profiles-existing">
      <div class="section-head">
        <h2 id="profiles-existing">{t('profiles.existing')}</h2>
      </div>
      <DataTable
        caption={t('profiles.existing')}
        captionHidden
        columns={COLUMNS}
        rows={profiles.map((profile) => ({ ...profile }))}
        key={(row) => String(row.id)}
        selected={(row) => !creating && row.id === selectedId}
      >
        {#snippet empty()}
          <EmptyState title={t('profiles.empty')} headingLevel={3} art={false} />
        {/snippet}
        {#snippet cell(column, row)}
          {@const profile = row as unknown as ProfileOut}
          {#if column.key === 'username'}
            <button
              type="button"
              class="pick"
              data-testid="profile-row"
              data-profile={profile.id}
              aria-pressed={!creating && profile.id === selectedId}
              onclick={() => {
                creating = false;
                selectedId = profile.id;
              }}
            >
              <Avatar name={profile.username} kind={kindOf(profile.role)} size="sm" />
              <span>{profile.username}</span>
            </button>
          {:else if column.key === 'role'}
            {roleName(profile.role)}
          {:else if column.key === 'age'}
            {#if profile.role === 'child'}
              <Badge tone="age" label={t('profiles.age_current', { age: ageText(profile.max_age_rating) })}>{ageText(profile.max_age_rating)}</Badge>
            {:else}
              <span class="muted" aria-hidden="true">—</span>
            {/if}
          {:else if column.key === 'visibility'}
            {t(`profiles.visibility.${profile.visibility}` as MessageKey)}
          {:else if column.key === 'last_read'}
            {@const last = overviewOf(profile.id)?.last_read}
            {#if last}
              <span class="last-read"><span class="last-read__title">{last.title}</span> <span class="muted">{formatDate(last.at)}</span></span>
            {/if}
          {:else}
            {@const devices = overviewOf(profile.id)?.devices ?? []}
            {#if devices.length > 0}
              <ul class="devices" role="list">
                {#each devices as device (device.id)}<li>{device.label ?? t(`profiles.device.${device.kind}` as MessageKey)}</li>{/each}
              </ul>
            {/if}
          {/if}
        {/snippet}
      </DataTable>
    </section>

    {#if createdNotice}
      <div class="notice"><Alert tone="success" title={createdNotice} live="polite" /></div>
    {/if}

    {#if creating}
      <section class="section editor" aria-labelledby="profiles-new">
        <div class="section-head">
          <h2 id="profiles-new">{t('profiles.new')}</h2>
        </div>
        <p class="hint">{t('profiles.new_help')}</p>
        <form class="new" bind:this={newForm} onsubmit={create} aria-labelledby="profiles-new" novalidate>
          <Field
            label={t('profiles.name')}
            required
            error={newNameError}
            hint={lookalike ? t('profiles.lookalike', { name: lookalike.username }) : undefined}
          >
            {#snippet children(control)}<Input {...control} bind:value={newName} autocomplete="off" />{/snippet}
          </Field>
          <Field label={t('profiles.password')} required hint={t('profiles.password_help')} error={newPasswordError}>
            {#snippet children(control)}
              <Input {...control} type="password" bind:value={newPassword} autocomplete="new-password" />
            {/snippet}
          </Field>
          <Field label={t('profiles.role')}>
            {#snippet children(control)}
              <Select {...control} bind:value={newRole} options={ROLES.map((value) => ({ value, label: roleName(value) }))} />
            {/snippet}
          </Field>
          {#if newChild}
            <Field label={t('profiles.age')} hint={t('profiles.age_field_help_child')} error={newAgeError} required>
              {#snippet children(control)}
                <Select
                  {...control}
                  bind:value={newAge}
                  options={[
                    { value: '', label: t('profiles.age_choose'), disabled: true },
                    ...MARKS.map((mark) => ({ value: String(mark), label: `${ageText(mark)} (${ageRange(mark)})` }))
                  ]}
                />
              {/snippet}
            </Field>
          {:else}
            <p class="hint">{t('profiles.age_field_help_adult')}</p>
            <Checkbox bind:checked={newCanRate} label={t('profiles.can_rate')} />
          {/if}
          {#if newFormError}<p class="new__summary" role="alert">{newFormError}</p>{/if}
          <!-- direct children of the form: on a phone the main action of a long form stays in reach -->
          <Button type="submit" variant="primary" icon="plus" class="main-action new__submit" loading={creatingNow}>{t('profiles.create')}</Button>
          <Button variant="ghost" class="new__cancel" onclick={() => (creating = false)}>{t('profiles.cancel')}</Button>
        </form>
      </section>
    {:else if selected}
      {@const profile = selected}
      <section class="section editor" aria-labelledby="profile-editor-title" data-testid="profile-editor">
        <header class="profile__head">
          <Avatar name={profile.username} kind={kindOf(profile.role)} size="lg" />
          <div class="profile__who">
            <h2 id="profile-editor-title" class="profile__name">{profile.username}</h2>
            <p class="profile__role">{roleName(profile.role)}</p>
          </div>
        </header>

        {#if profile.role === 'child' && (overview?.unrated_works ?? 0) > 0}
          <Alert tone="warning" title={t('profiles.hidden_unrated', { count: overview?.unrated_works ?? 0, name: profile.username })}>
            <p>{t('profiles.hidden_unrated_help')}</p>
            {#snippet actions()}<Button href="/a-classer" variant="primary">{t('profiles.hidden_unrated_action')}</Button>{/snippet}
          </Alert>
        {/if}
        {#if profile.role === 'child' && (overview?.unshelved_works ?? 0) > 0}
          <Alert tone="warning" title={t('profiles.hidden_unshelved', { count: overview?.unshelved_works ?? 0, name: profile.username })}>
            <p>{t('profiles.hidden_unshelved_help')}</p>
            {#snippet actions()}<Button href="/a-ranger" variant="primary">{t('profiles.hidden_unshelved_action')}</Button>{/snippet}
          </Alert>
        {/if}

        <div class="settings">
          {#if profile.role === 'child'}
            <SettingRow label={t('profiles.age')} help={`${t('profiles.age_help')} ${t('profiles.age_table')}`}>
              <AgeScale
                name={`age-${profile.id}`}
                legend={t('profiles.age')}
                hideLegend
                steps={steps(profile.max_age_rating)}
                {counts}
                value={profile.max_age_rating}
                onchange={(age) => update(profile, { max_age_rating: age })}
              />
              {#if counts}<p class="hint">{t('profiles.age_counts_help')}</p>{/if}
            </SettingRow>
          {:else}
            <div class="settings__row">
              <Switch
                label={t('profiles.can_rate')}
                checked={profile.can_rate}
                onchange={(e) => update(profile, { can_rate: (e.target as HTMLInputElement).checked })}
              />
            </div>
          {/if}

          <SettingRow label={t('profiles.visibility')} help={t('profiles.visibility_help')}>
            {#snippet children(control)}
              <Select
                {...control}
                value={profile.visibility}
                options={VISIBILITIES.map((value) => ({ value, label: t(`profiles.visibility.${value}`) }))}
                onchange={(e) =>
                  chooseVisibility(profile, (e.target as HTMLSelectElement).value as 'private' | 'household')}
              />
            {/snippet}
          </SettingRow>

          {#if profile.role === 'child'}
            <SettingRow label={t('profiles.language')} help={t('profiles.language_help')}>
              {#snippet children(control)}
                <Select
                  {...control}
                  value={profile.language ?? 'fr'}
                  options={[
                    { value: 'fr', label: 'Français' },
                    { value: 'en', label: 'English' }
                  ]}
                  onchange={(e) => chooseLanguage(profile, (e.target as HTMLSelectElement).value as 'fr' | 'en')}
                />
              {/snippet}
            </SettingRow>
          {/if}

          <SettingRow label={t('profiles.policy_title', { name: profile.username })} help={t('profiles.policy_help')}>
            {#if (policies[profile.id] ?? []).length === 0}
              <p class="hint">{t('profiles.policy_none')}</p>
            {:else}
              <ul class="policies" role="list">
                {#each policies[profile.id] ?? [] as policy (policy.source_key)}
                  <li class="policy">
                    <span class="policy__source" aria-hidden="true">{policy.source_key}</span>
                    <Segmented
                      name={`policy-${profile.id}-${policy.source_key}`}
                      legend={t('profiles.policy', { source: policy.source_key })}
                      hideLegend
                      value={policy.policy}
                      options={[
                        { value: 'add_directly', label: t('profiles.policy.add_directly'), icon: 'plus' },
                        { value: 'request', label: t('profiles.policy.request'), icon: 'inbox' },
                        { value: 'forbidden', label: t('profiles.policy.forbidden'), icon: 'x' }
                      ]}
                      onchange={(value) => choosePolicy(profile, policy.source_key, value)}
                    />
                  </li>
                {/each}
              </ul>
            {/if}
          </SettingRow>
        </div>

        <ProfileAdminTools {profile} onchanged={first} />

        <div class="danger">
          <div>
            <p class="danger__title">{t('profiles.danger')}</p>
            <p class="hint">{t('profiles.remove_help')}</p>
          </div>
          <Button variant="danger-ghost" icon="trash" onclick={() => askRemove(profile)}>{t('profiles.remove')}</Button>
        </div>
      </section>
    {/if}
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={cancelReauth} />
  {/if}

</main>

{#if removing}
  <ConfirmDialog
    bind:open={removeOpen}
    title={t('profiles.remove_title', { name: removing.username })}
    message={t('profiles.remove_help')}
    confirmLabel={t('profiles.remove_confirm')}
    onconfirm={() => {
      const target = removing;
      if (target) remove(target);
    }}
  />
{/if}

<style>
  .editor {
    display: grid;
    gap: var(--space-4);
  }
  .pick {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    min-block-size: 44px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--color-link, var(--color-accent-text));
    font: 600 var(--step-0) / 1.2 var(--font-text);
    text-decoration: underline;
    text-underline-offset: 0.2em;
    cursor: pointer;
  }
  .pick[aria-pressed='true'] {
    color: var(--color-ink);
    text-decoration-thickness: var(--rule-thick);
  }
  .pick:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .last-read {
    display: inline-flex;
    flex-direction: column;
    min-width: 0;
  }
  .last-read__title {
    overflow-wrap: anywhere;
  }
  .devices {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .muted {
    color: var(--color-muted);
  }
  .new__summary {
    margin: 0;
    color: var(--color-danger-text, var(--color-danger));
    font-weight: 600;
  }
  .new :global(.new__submit),
  .new :global(.new__cancel) {
    align-self: flex-start;
  }
  .profile__head {
    display: flex;
    align-items: center;
    gap: var(--space-4);
  }
  .profile__name {
    margin: 0;
    font-size: var(--step-2);
  }
  .profile__role {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
    margin: 0;
    color: var(--color-muted);
    font-style: italic;
  }
  .settings {
    display: grid;
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .settings > :global(.setting),
  .settings__row {
    padding-block: var(--space-4);
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .policies {
    display: grid;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .policy {
    display: grid;
    grid-template-columns: minmax(6rem, 1fr) minmax(0, 2fr);
    align-items: center;
    gap: var(--space-3);
  }
  .policy__source {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .danger {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-4);
    border: var(--rule-hair) solid var(--color-err);
    border-radius: var(--radius-sm);
  }
  .danger__title {
    margin: 0;
    font-weight: 700;
    color: var(--color-err);
  }
  .danger .hint {
    margin: 0;
    max-width: var(--measure);
  }
  .new {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
    max-inline-size: var(--form-max);
  }
  .notice {
    position: sticky;
    bottom: calc(var(--tabbar-h, 0px) + var(--space-3));
    margin-top: var(--space-5);
  }
  @media (max-width: 40rem) {
    .policy {
      grid-template-columns: minmax(0, 1fr);
      gap: var(--space-1);
    }
  }
</style>
