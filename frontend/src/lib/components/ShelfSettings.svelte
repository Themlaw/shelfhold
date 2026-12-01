<script lang="ts">
  import { SvelteSet } from 'svelte/reactivity';
  // The settings of each shelf, and the creation of a new one, without the command line
  // (EF-EXP-002, EF-EXP-016, EF-SRC-009, EF-EXP-015, EF-EXP-050): the age ceiling, who may see it,
  // the read volumes left alone, the erasure upstream after a verified copy and how a kept copy is
  // made. The ones that end in a deletion or move what children see ask for a fresh password in
  // place; the server says no to anyone but an administrator, and so does this screen.
  import { createShelf, listProfiles, precreate, setLinkMode, setMaxAge, setProfiles, setPurgeUpstream, setSkipReadUpgrades } from '#lib/api/index.ts';
  import type { ProfileOut, ShelfItemOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import ConfirmDialog from '#lib/ui/molecules/ConfirmDialog.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import SettingRow from '#lib/ui/molecules/SettingRow.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';

  let { shelves, onchanged }: { shelves: ShelfItemOut[]; onchanged: () => void | Promise<void> } = $props();

  // the marks of the age rule: none is a shelf for adults, and below 18+ children may see it
  const CEILINGS: Array<[string, MessageKey | null]> = [
    ['', 'admin.shelves.ceiling_none'],
    ['0', 'age.0'],
    ['10', 'age.10'],
    ['12', 'age.12'],
    ['13', 'age.13'],
    ['16', 'age.16'],
    ['18', 'age.18'],
    ['99', 'age.x']
  ];

  const action = new AdminAction();
  let profiles = $state<ProfileOut[]>([]);
  let creating = $state(false);
  let name = $state('');
  let ceiling = $state('');
  let nameError = $state('');
  let pendingPurge = $state<{ shelf: ShelfItemOut; enabled: boolean } | null>(null);
  let purgeOpen = $state(false);
  let picked = $state<Record<string, string[]>>({});
  let moved = $state<Record<string, number>>({}); // withdrawals a new ceiling leaves to confirm

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const readable = $derived(profiles.filter((p) => p.role !== 'admin'));
  const ceilingValue = (shelf: ShelfItemOut) => (shelf.max_age_rating === null ? '' : String(shelf.max_age_rating));
  const options = CEILINGS.map(([value, label]) => ({ value, label: label ? t(label) : value }));

  $effect(() => {
    void listProfiles({ throwOnError: false }).then(({ data }) => {
      profiles = data?.items ?? [];
    });
  });

  async function done(message: string): Promise<void> {
    await onchanged();
    action.notice = message;
  }

  /** The shelves a new instance starts with, made now (the same call as the setup list's). */
  async function makeProposed(): Promise<void> {
    await action.act(async () => {
      await precreate({ headers: headers(), body: { adopted: [] }, throwOnError: true });
    }, undefined, async () => {
      await done(t('admin.shelves.proposed_done'));
    });
  }

  async function create(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    nameError = '';
    const clean = name.trim();
    if (!clean) {
      nameError = t('admin.shelves.name_required');
      return;
    }
    await action.act(async () => {
      await createShelf({
        headers: headers(),
        body: { name: clean, phrase: clean, max_age_rating: ceiling === '' ? null : Number(ceiling) },
        throwOnError: true
      });
    }, undefined, async () => {
      name = '';
      ceiling = '';
      creating = false;
      await done(t('admin.shelves.created', { name: clean }));
    });
  }

  async function changeCeiling(shelf: ShelfItemOut, value: string): Promise<void> {
    const ok = await action.act(async () => {
      const { data } = await setMaxAge({
        headers: headers(),
        path: { shelf_id: shelf.id },
        body: { max_age_rating: value === '' ? null : Number(value) },
        throwOnError: true
      });
      const left = (data as { withdrawals?: unknown[] }).withdrawals?.length ?? 0;
      moved[shelf.id] = left;
    }, undefined, () => done(t('admin.shelves.ceiling_saved', { name: shelf.name })));
    if (!ok) await onchanged(); // the select goes back to what the server holds
  }

  async function saveProfiles(shelf: ShelfItemOut): Promise<void> {
    await action.act(async () => {
      await setProfiles({
        headers: headers(),
        path: { shelf_id: shelf.id },
        body: { profiles: picked[shelf.id] ?? shelf.allowed_profiles },
        throwOnError: true
      });
    }, undefined, () => done(t('admin.shelves.profiles_saved', { name: shelf.name })));
  }

  function toggleProfile(shelf: ShelfItemOut, id: string, on: boolean): void {
    const current = new SvelteSet(picked[shelf.id] ?? shelf.allowed_profiles);
    if (on) current.add(id);
    else current.delete(id);
    picked[shelf.id] = [...current];
  }

  async function skipRead(shelf: ShelfItemOut, on: boolean): Promise<void> {
    const ok = await action.act(async () => {
      await setSkipReadUpgrades({
        headers: headers(),
        path: { shelf_id: shelf.id },
        body: { skip_read_upgrades: on },
        throwOnError: true
      });
    }, undefined, () => done(t('admin.shelves.skip_saved', { name: shelf.name })));
    if (!ok) await onchanged();
  }

  async function purgeUpstream(shelf: ShelfItemOut, enabled: boolean): Promise<void> {
    const ok = await action.act(async () => {
      await setPurgeUpstream({
        headers: headers(),
        path: { shelf_id: shelf.id },
        body: { enabled },
        throwOnError: true
      });
    }, undefined, () =>
      done(t(enabled ? 'admin.shelves.purge_on_saved' : 'admin.shelves.purge_off_saved', { name: shelf.name }))
    );
    if (!ok) await onchanged();
  }

  async function linkMode(shelf: ShelfItemOut, mode: 'copy' | 'hardlink'): Promise<void> {
    const ok = await action.act(async () => {
      await setLinkMode({
        headers: headers(),
        path: { shelf_id: shelf.id },
        body: { link_mode: mode },
        throwOnError: true
      });
    }, undefined, () => done(t('admin.shelves.link_saved', { name: shelf.name })));
    if (!ok) await onchanged();
  }

  function askPurge(shelf: ShelfItemOut, enabled: boolean): void {
    if (!enabled) {
      void purgeUpstream(shelf, false); // turning it off asks nothing: nothing is lost
      return;
    }
    pendingPurge = { shelf, enabled };
    purgeOpen = true;
  }
</script>

<section class="section" aria-labelledby="shelf-settings">
  <div class="section-head">
    <h2 id="shelf-settings">{t('admin.shelves.title')}</h2>
    <Button variant="secondary" icon="plus" onclick={() => (creating = !creating)} aria-expanded={creating}>
      {t('admin.shelves.new')}
    </Button>
  </div>
  <p class="hint">{t('admin.shelves.lede')}</p>

  {#if creating}
    <form class="new" onsubmit={create} novalidate aria-label={t('admin.shelves.new')}>
      <Field label={t('admin.shelves.name')} required error={nameError} hint={t('admin.shelves.name_help')}>
        {#snippet children(control)}<Input {...control} bind:value={name} autocomplete="off" maxlength={80} />{/snippet}
      </Field>
      <Field label={t('admin.shelves.ceiling')} hint={t('admin.shelves.ceiling_help')}>
        {#snippet children(control)}<Select {...control} bind:value={ceiling} {options} />{/snippet}
      </Field>
      <div class="btn-row">
        <Button type="submit" variant="primary" loading={action.busy}>{t('admin.shelves.create')}</Button>
        <Button variant="ghost" onclick={() => (creating = false)}>{t('admin.cancel')}</Button>
      </div>
      <p class="hint">{t('admin.shelves.no_destination_yet')}</p>
    </form>
  {/if}

  {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
  {#if action.problem}
    <ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />
  {/if}

  {#if shelves.length === 0}
    <EmptyState title={t('admin.shelves.empty')} headingLevel={3} art={false}>
      {t('admin.shelves.empty_next')}
      {#snippet actions()}
        <Button variant="primary" icon="books" onclick={makeProposed}>{t('admin.shelves.make_proposed')}</Button>
        <Button icon="plus" onclick={() => (creating = true)}>{t('admin.shelves.new')}</Button>
      {/snippet}
    </EmptyState>
  {:else}
    <ul class="shelves" role="list">
      {#each shelves as shelf (shelf.id)}
        <li class="shelf" data-testid="shelf-settings" data-shelf={shelf.id}>
          <h3 class="shelf__name">{shelf.name}</h3>
          <SettingRow label={t('admin.shelves.ceiling')} help={t('admin.shelves.ceiling_help')}>
            {#snippet children(control)}
              <Select
                {...control}
                value={ceilingValue(shelf)}
                {options}
                onchange={(e) => changeCeiling(shelf, (e.target as HTMLSelectElement).value)}
              />
            {/snippet}
          </SettingRow>
          {#if moved[shelf.id]}
            <Alert tone="warning" title={t('admin.shelves.withdrawals_after', { count: moved[shelf.id] ?? 0 })} />
          {/if}
          <SettingRow label={t('admin.shelves.profiles')} help={t('admin.shelves.profiles_help')}>
              {#if readable.length === 0}
                <p class="hint">{t('admin.shelves.profiles_none')}</p>
              {:else}
                <fieldset class="profiles">
                  <legend class="visually-hidden">{t('admin.shelves.profiles')}</legend>
                  {#each readable as profile (profile.id)}
                    <Checkbox
                      label={profile.username}
                      checked={(picked[shelf.id] ?? shelf.allowed_profiles).includes(profile.id)}
                      onchange={(e) => toggleProfile(shelf, profile.id, (e.target as HTMLInputElement).checked)}
                    />
                  {/each}
                </fieldset>
                <Button size="sm" onclick={() => saveProfiles(shelf)}>{t('admin.save')}</Button>
              {/if}
          </SettingRow>
          <div class="switches">
            <Switch
              label={t('admin.shelves.skip_read')}
              hint={t('admin.shelves.skip_read_help')}
              checked={shelf.skip_read_upgrades}
              onchange={(e) => skipRead(shelf, (e.target as HTMLInputElement).checked)}
            />
            <Switch
              label={t('admin.shelves.purge')}
              hint={t('admin.shelves.purge_help')}
              checked={shelf.purge_upstream}
              onchange={(e) => askPurge(shelf, (e.target as HTMLInputElement).checked)}
            />
          </div>
          <SettingRow label={t('admin.shelves.link')} help={t('admin.shelves.link_help')}>
            {#snippet children(control)}
              <Select
                {...control}
                value={shelf.link_mode}
                options={[
                  { value: 'copy', label: t('admin.shelves.link_copy') },
                  { value: 'hardlink', label: t('admin.shelves.link_hardlink') }
                ]}
                onchange={(e) => linkMode(shelf, (e.target as HTMLSelectElement).value as 'copy' | 'hardlink')}
              />
            {/snippet}
          </SettingRow>
        </li>
      {/each}
    </ul>
  {/if}
</section>

{#if action.reauthMethods}
  <ReauthPrompt
    methods={action.reauthMethods}
    ondone={() => action.afterReauth()}
    oncancel={() => {
      action.cancelReauth();
      void onchanged();
    }}
  />
{/if}

{#if pendingPurge}
  <ConfirmDialog
    bind:open={purgeOpen}
    title={t('admin.shelves.purge_title', { name: pendingPurge.shelf.name })}
    message={t('admin.shelves.purge_message')}
    confirmLabel={t('admin.shelves.purge_confirm')}
    oncancel={() => void onchanged()}
    onconfirm={async () => {
      const current = pendingPurge;
      if (current) await purgeUpstream(current.shelf, true);
    }}
  />
{/if}

<style>
  .new {
    display: grid;
    gap: var(--space-4);
    max-inline-size: var(--form-max);
    padding-block: var(--space-4);
  }
  .shelves {
    margin: 0;
    padding: 0;
    list-style: none;
    display: grid;
    gap: var(--space-6);
  }
  .shelf {
    display: grid;
    gap: var(--space-2);
    border-top: var(--rule-thick, 2px) solid var(--color-ink);
    padding-top: var(--space-3);
  }
  .shelf__name {
    margin: 0;
    font-size: var(--step-1);
  }
  .profiles {
    display: grid;
    gap: var(--space-2);
    border: 0;
    margin: 0;
    padding: 0;
  }
  .switches {
    display: grid;
    gap: var(--space-2);
    padding-block: var(--space-3);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
</style>
