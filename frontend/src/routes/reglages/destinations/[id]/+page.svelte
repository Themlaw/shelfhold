<script lang="ts">
  // The sheet of one reader: where it is, which shelves go to it, and what an administrator can do
  // about it: look again, reconnect, change the key (a new one made from a pasted key or from the
  // account's password; the old one is revoked), choose whether reading progress is kept in step.
  // Removing and detaching stay on the list, behind their previews and typed phrase. A key and a
  // password live in memory for the time of the request. The server is the gate.
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import { client } from '#lib/api/client.gen.ts';
  import { wizardShelf } from '#lib/api/index.ts';
  import { listTargets, reconnectTarget, recheckTarget, rotateKey, setSyncProgress } from '#lib/admin/api.ts';
  import DestinationDelivery from '#lib/components/DestinationDelivery.svelte';
  import { openLink, readerName, targetLabel, waitingLabel, type TargetRow } from '#lib/admin/readers.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { formatDate } from '#lib/i18n/index.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import { SHELF_FOLDER } from '#lib/wizard.ts';

  type ShelfRow = { id: string; name: string };
  type Binding = { id: string; shelf_name: string; target_id: string; sync_progress?: boolean; can_sync_progress?: boolean };
  const id = $derived(page.params.id ?? '');
  let target = $state<TargetRow | null>(null);
  let bindings = $state<Binding[]>([]);
  let loaded = $state(false);
  let problem = $state<ProblemView | null>(null);
  let notice = $state<string | null>(null);
  let busy = $state(false);
  let way = $state<'key' | 'password'>('key');
  let apiKey = $state('');
  let password = $state('');
  const reauth = new Reauth();
  // a shelf linked to this Kavita: `shelf create --target --subpath`, the same route and guards as
  // the first run had (a fresh admin session, the age ceiling, the audit of the Kavita accounts)
  let shelfName = $state('Livres');
  let shelfFolder = $state('livres');
  let shelfAge = $state('18+');
  // the shelves Shelfhold already has: one of them is linked before another is made
  let shelves = $state<ShelfRow[]>([]);
  let existing = $state('');
  let existingFolder = $state('');
  const linkable = $derived(shelves.filter((shelf) => !(target?.shelves ?? []).includes(shelf.name)));
  const existingReady = $derived(existing !== '' && SHELF_FOLDER.test(existingFolder.trim()));
  // « Mangas » next to « Manga »: the same word, a letter apart, is the same shelf in a person's mind
  const plain = (name: string): string =>
    name.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^a-z0-9]/g, '').replace(/s$/, '');
  const alike = $derived(shelves.find((shelf) => plain(shelf.name) !== '' && plain(shelf.name) === plain(shelfName)));
  const shelfReady = $derived(shelfName.trim() !== '' && SHELF_FOLDER.test(shelfFolder.trim()));

  const kavitaLink = $derived(target?.url ? openLink(target.url, 'kavita') : null);

  /** The shelves Shelfhold has, to link one of them: a failure only means none is offered. */
  async function readShelves(): Promise<ShelfRow[]> {
    try {
      const listed = await client.get({ url: '/api/v1/shelves', throwOnError: false });
      return listed.error ? [] : (listed.data as { items: ShelfRow[] }).items;
    } catch {
      return [];
    }
  }

  async function load(): Promise<void> {
    problem = null;
    try {
      target = (await listTargets()).items.find((row) => row.id === id) ?? null;
      const { data, error } = await client.get({ url: '/api/v1/destinations', throwOnError: false });
      if (error) throw error;
      bindings = (data as { items: Binding[] }).items.filter((b) => b.target_id === id);
      shelves = await readShelves();
    } catch (error) {
      problem = problemView(error);
    } finally {
      loaded = true;
    }
  }
  onMount(load);

  async function act(action: () => Promise<void>, done: string): Promise<void> {
    busy = true;
    problem = null;
    notice = null;
    try {
      await action();
      notice = done;
      await load();
    } catch (error) {
      if (!reauth.askAgain(error, () => act(action, done))) problem = problemView(error);
    } finally {
      busy = false;
    }
  }

  const recheck = () =>
    act(async () => {
      await recheckTarget(id);
    }, t('readers.sheet.rechecked'));
  const reconnect = () =>
    act(async () => {
      await reconnectTarget(id);
    }, t('readers.sheet.reconnected'));
  function rotate(): Promise<void> {
    // The secret leaves the fields at once; the call keeps its own copy, to send it again if the
    // session has to be confirmed first.
    const body = way === 'key' ? { api_key: apiKey.trim() } : { password };
    apiKey = '';
    password = '';
    return act(async () => {
      await rotateKey(id, body);
    }, t('readers.sheet.rotated'));
  }
  function pickExisting(name: string): void {
    existing = name;
    existingFolder = name.replace(/[^A-Za-z0-9 _-]/g, '').trim();
  }
  // a new instance already holds its proposed shelves: the one the form would create under the same
  // name is offered as the shelf to link, ready to be confirmed in one click
  let preselected = false;
  $effect(() => {
    if (preselected || existing !== '') return;
    const same = linkable.find((shelf) => plain(shelf.name) === plain(shelfName));
    if (same) {
      preselected = true;
      pickExisting(same.name);
    }
  });
  const linkShelf = () =>
    act(async () => {
      if (!target) return;
      await wizardShelf({
        headers: { 'X-CSRF-Token': csrfToken() },
        body: { name: existing, target: target.name, max_age: 'keep', subpath: existingFolder.trim() },
        throwOnError: true
      });
      existing = '';
      existingFolder = '';
    }, t('admin.wizard.dossier.link_done'));
  const makeShelf = () =>
    act(async () => {
      if (!target) return;
      await wizardShelf({
        headers: { 'X-CSRF-Token': csrfToken() },
        body: { name: shelfName.trim(), target: target.name, max_age: shelfAge, subpath: shelfFolder.trim() },
        throwOnError: true
      });
    }, t('admin.wizard.dossier.shelf_created'));
  const setSync = (binding: Binding, enabled: boolean) =>
    act(async () => {
      await setSyncProgress(binding.id, enabled);
    }, t('readers.sheet.sync_saved'));
</script>

<svelte:head>
  <title>{target ? targetLabel(target) : t('readers.sheet.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={target ? targetLabel(target) : t('readers.sheet.title')}
    crumbs={[
      { label: t('settings.title'), href: '/reglages' },
      { label: t('destinations.title'), href: '/reglages/destinations' },
      { label: target ? targetLabel(target) : t('readers.sheet.title') }
    ]}
  />
  {#if problem}<ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />{/if}
  {#if reauth.reauthMethods}
    <ReauthPrompt methods={reauth.reauthMethods} ondone={() => reauth.afterReauth()} oncancel={() => reauth.cancelReauth()} />
  {/if}
  {#if notice}<Alert tone="success" title={notice} live="polite" />{/if}

  {#if !loaded}
    <div aria-busy="true"><Skeleton /><Skeleton short /></div>
  {:else if !target}
    {#if !problem}
      <Alert tone="warning" title={t('readers.sheet.unknown')}>
        <p>{t('readers.sheet.unknown_help')}</p>
        <Button href="/reglages/destinations" size="sm">{t('readers.sheet.back')}</Button>
      </Alert>
    {/if}
  {:else}
    <section aria-labelledby="about-h">
      <h2 id="about-h">{readerName(target.kind)}</h2>
      <dl class="facts">
        {#if target.url}<dt>{t('readers.sheet.url')}</dt><dd><code>{target.url}</code></dd>{/if}
        {#if target.account}<dt>{t('readers.sheet.account')}</dt><dd>{target.account}</dd>{/if}
        {#if target.version}<dt>{t('readers.sheet.version')}</dt><dd>{target.version}</dd>{/if}
        {#if target.key_expires_at}<dt>{t('readers.sheet.key_expires')}</dt><dd>{formatDate(target.key_expires_at)}</dd>{/if}
        {#each target.roots as root (root.local)}
          <dt>{t('readers.sheet.folder')}</dt><dd><code>{root.local}</code>{#if root.remote && root.remote !== root.local} → <code>{root.remote}</code>{/if}</dd>
        {/each}
        {#if target.waiting_state}<dt>{t('readers.sheet.state')}</dt><dd>{waitingLabel(target.waiting_state)}</dd>{/if}
      </dl>
      {#if target.shelves.length > 0}
        <p>{t('readers.sheet.shelves', { names: target.shelves.join(', ') })}</p>
      {:else}
        <p class="hint">{t('readers.sheet.no_shelves')}</p>
      {/if}
    </section>

    <DestinationDelivery
      shelves={target.shelves ?? []}
      shelfBooks={target.shelf_books ?? {}}
      unshelved={target.unshelved_books ?? 0}
      roots={target.roots ?? []}
      readerName={readerName(target.kind)}
      shelfHref={target.kind === 'kavita' ? (linkable.length > 0 ? '#link-h' : '#shelf-h') : '/reglages/etageres'}
    />

    <section aria-labelledby="checks-h">
      <h2 id="checks-h">{t('readers.sheet.checks')}</h2>
      <div class="btn-row">
        <Button icon="refresh" disabled={busy} onclick={recheck}>{t('readers.sheet.recheck')}</Button>
        <Button icon="plug" disabled={busy} onclick={reconnect}>{t('readers.sheet.reconnect')}</Button>
      </div>
      <p class="hint">{t('readers.sheet.checks_help')}</p>
    </section>

    {#if target.kind === 'kavita'}
      <section aria-labelledby="rotate-h">
        <h2 id="rotate-h">{t('readers.sheet.rotate')}</h2>
        <p>{t('readers.sheet.rotate_help')}</p>
        <fieldset class="way">
          <label><input type="radio" name="rotate-way" value="key" bind:group={way} /> {t('readers.kavita.way_key')}</label>
          <label><input type="radio" name="rotate-way" value="password" bind:group={way} /> {t('readers.kavita.way_password')}</label>
        </fieldset>
        {#if way === 'key' && kavitaLink}
          <p><Button href={kavitaLink} target="_blank" rel="noopener noreferrer" size="sm" icon="send">{t('readers.kavita.open')}</Button></p>
        {/if}
        <form
          class="form"
          autocomplete="off"
          onsubmit={(event) => {
            event.preventDefault();
            void rotate();
          }}
        >
          {#if way === 'key'}
            <Field label={t('readers.kavita.key')} hint={t('readers.kavita.key_hint')}>
              {#snippet children(control)}
                <Input {...control} type="password" bind:value={apiKey} autocomplete="off" mono />
              {/snippet}
            </Field>
          {:else}
            <Field label={t('admin.wizard.kavita.password')}>
              {#snippet children(control)}
                <Input {...control} type="password" bind:value={password} autocomplete="new-password" />
              {/snippet}
            </Field>
          {/if}
          <div class="btn-row">
            <Button
              type="submit"
              variant="primary"
              disabled={busy || (way === 'key' ? apiKey.trim() === '' : password === '')}
            >
              {t('readers.sheet.rotate_do')}
            </Button>
          </div>
        </form>
      </section>

      {#if linkable.length > 0}
        <section aria-labelledby="link-h" id="link-shelf">
          <h2 id="link-h">{t('admin.wizard.dossier.link_title')}</h2>
          <p>{t('admin.wizard.dossier.link_explain')}</p>
          <form
            class="form"
            onsubmit={(event) => {
              event.preventDefault();
              void linkShelf();
            }}
          >
            <Field label={t('admin.wizard.dossier.link_shelf')}>
              {#snippet children(control)}
                <Select
                  {...control}
                  value={existing}
                  onchange={(event) => pickExisting((event.currentTarget as HTMLSelectElement).value)}
                  options={[
                    { value: '', label: t('admin.wizard.dossier.link_pick'), disabled: true },
                    ...linkable.map((shelf) => ({ value: shelf.name, label: shelf.name }))
                  ]}
                />
              {/snippet}
            </Field>
            <Field label={t('admin.wizard.dossier.shelf_folder')} hint={t('admin.wizard.dossier.shelf_folder_help')}>
              {#snippet children(control)}
                <Input {...control} type="text" bind:value={existingFolder} maxlength={64} autocomplete="off" mono />
              {/snippet}
            </Field>
            <div class="btn-row">
              <Button type="submit" variant="primary" disabled={busy || !existingReady}>
                {t('admin.wizard.dossier.link_do')}
              </Button>
            </div>
          </form>
        </section>
      {/if}

      <section aria-labelledby="shelf-h">
        <h2 id="shelf-h">{t(linkable.length > 0 ? 'admin.wizard.dossier.new_shelf_title' : 'admin.wizard.dossier.shelf_title')}</h2>
        <p>{t('admin.wizard.dossier.shelf_explain')}</p>
        <form
          class="form"
          onsubmit={(event) => {
            event.preventDefault();
            void makeShelf();
          }}
        >
          <Field label={t('admin.wizard.dossier.shelf_name')} hint={alike ? t('admin.wizard.dossier.shelf_alike', { name: alike.name }) : undefined}>
            {#snippet children(control)}<Input {...control} type="text" bind:value={shelfName} maxlength={128} />{/snippet}
          </Field>
          <Field label={t('admin.wizard.dossier.shelf_folder')} hint={t('admin.wizard.dossier.shelf_folder_help')}>
            {#snippet children(control)}
              <Input {...control} type="text" bind:value={shelfFolder} maxlength={64} autocomplete="off" mono />
            {/snippet}
          </Field>
          <Field label={t('admin.wizard.dossier.shelf_age')} hint={t('admin.wizard.dossier.shelf_audit')}>
            {#snippet children(control)}
              <Select
                {...control}
                bind:value={shelfAge}
                options={[
                  { value: '18+', label: t('admin.wizard.dossier.shelf_age_adult') },
                  { value: '13+', label: t('admin.wizard.dossier.shelf_age_family') }
                ]}
              />
            {/snippet}
          </Field>
          <div class="btn-row">
            <Button type="submit" variant="primary" disabled={busy || !shelfReady}>
              {t('admin.wizard.dossier.shelf_create')}
            </Button>
          </div>
        </form>
      </section>
    {/if}

    {#each bindings.filter((b) => b.can_sync_progress) as binding (binding.id)}
      <section aria-labelledby="sync-{binding.id}">
        <h2 id="sync-{binding.id}">{t('readers.sheet.sync')}</h2>
        <Switch
          label={t('destinations.sync.label')}
          hint={binding.shelf_name}
          checked={Boolean(binding.sync_progress)}
          disabled={busy}
          onchange={(event) => setSync(binding, event.currentTarget.checked)}
        />
      </section>
    {/each}

    <section aria-labelledby="remove-h">
      <h2 id="remove-h">{t('readers.sheet.remove')}</h2>
      <p>{t('readers.sheet.remove_help')}</p>
      <div class="btn-row">
        <Button href="/reglages/destinations" variant="secondary">{t('readers.sheet.remove_go')}</Button>
      </div>
    </section>
  {/if}
</main>

<style>
  .page {
    display: grid;
    gap: var(--space-5);
  }
  section,
  .form {
    display: grid;
    gap: var(--space-3);
  }
  .facts {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: var(--space-1) var(--space-4);
    margin: 0;
  }
  .facts dt {
    color: var(--color-muted);
  }
  .facts dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .way {
    border: 0;
    padding: 0;
    margin: 0;
    display: grid;
    gap: var(--space-2);
  }
</style>
