<script lang="ts">
  // « OPDS »: the list of the catalogues the instance reads, and nothing else. Mine (a catalogue
  // of one's own, with its address) come first, each with its switch; the free libraries that
  // Shelfhold ships (Gutenberg, Wikisource, Standard Ebooks) are in the same list, off until the
  // administrator switches them on. « Ajouter un catalogue OPDS » is here and nowhere else, since
  // this is the one kind of source that is added. A switch, a secret and a removal are reserved
  // actions: the server asks for a fresh password first and the same call is sent again.
  import { onMount } from 'svelte';
  import {
    deleteSecret,
    listSources,
    markFamily,
    patchSettings,
    readSettings,
    searchSource,
    switchSource
  } from '#lib/admin/api.ts';
  import {
    catalogueName,
    LIBRARIES,
    OPDS_KEY,
    sourceName,
    stateLabel,
    stateTone,
    type SourceRow
  } from '#lib/admin/sources.ts';
  import OpdsForm from '#lib/components/OpdsForm.svelte';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsSession } from '#lib/triage.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  type Way = 'none' | 'basic' | 'key';
  interface Catalogue {
    label: string;
    address: string;
    way: Way;
    row: SourceRow | null;
  }

  let rows = $state<SourceRow[] | null>(null);
  let catalogue = $state<Catalogue | null>(null);
  let problem = $state<ProblemView | null>(null);
  let notice = $state<string | null>(null);
  let signedOut = $state(false);
  let busy = $state(false);
  let adding = $state(false);
  let removing = $state(false);
  let looked = $state<boolean | null>(null);
  const reauth = new Reauth();

  async function load(): Promise<void> {
    problem = null;
    try {
      rows = (await listSources()).items;
      const row = rows.find((r) => r.key === OPDS_KEY) ?? null;
      catalogue = null;
      if (row?.has_settings) {
        const settings = await readSettings(OPDS_KEY);
        const address = settings.values.base_url;
        if (typeof address === 'string' && address !== '') {
          const auth = String(settings.values.auth ?? 'none');
          catalogue = {
            label: typeof settings.values.label === 'string' ? settings.values.label : '',
            address,
            way: auth === 'none' ? 'none' : auth === 'basic' ? 'basic' : 'key',
            row
          };
        }
      }
    } catch (error) {
      if (needsSession(error)) signedOut = true;
      else problem = problemView(error);
    }
  }
  onMount(load);

  /** Run an action; a stale password is asked in place and the same action is sent again. */
  async function act(action: () => Promise<void>, done: string | null = null): Promise<void> {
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

  const rowOf = (key: string): SourceRow | undefined => rows?.find((r) => r.key === key);
  const familyKeys = $derived((rows ?? []).filter((r) => r.family).map((r) => r.key));

  const toggle = (key: string, on: boolean) =>
    act(() => switchSource(key, on).then(() => undefined), t(on ? 'opds_page.switched_on' : 'opds_page.switched_off', { name: key === OPDS_KEY ? catalogueName(catalogue?.label, catalogue?.address) : sourceName(key) }));

  const toggleFamily = (key: string, on: boolean) =>
    act(() =>
      markFamily(on ? [...new Set([...familyKeys, key])] : familyKeys.filter((k) => k !== key)).then(() => undefined),
      t('source_sheet.family_saved')
    );

  async function look(): Promise<void> {
    looked = null;
    try {
      await searchSource(OPDS_KEY, '');
      looked = true;
    } catch {
      looked = false;
    }
  }

  const remove = () =>
    act(async () => {
      await switchSource(OPDS_KEY, false);
      for (const name of ['password', 'api_key']) await deleteSecret(OPDS_KEY, name).catch(() => undefined);
      await patchSettings(OPDS_KEY, { base_url: null, label: null, username: null, auth: 'none' });
      removing = false;
      looked = null;
    }, t('opds_page.removed'));

  function saved(result: { answers: boolean }): void {
    adding = false;
    looked = result.answers;
    notice = t('opds_page.saved');
    void load();
  }

  const authWords: Record<Way, MessageKey> = {
    none: 'opds_page.auth.none',
    basic: 'opds_page.auth.basic',
    key: 'opds_page.auth.key'
  };
</script>

<svelte:head>
  <title>{t('opds_page.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('opds_page.title')}
    crumbs={[{ label: t('sources_page.title'), href: '/sources' }, { label: t('opds_page.title') }]}
    lede={t('opds_page.lede')}
  >
    {#snippet actions()}
      {#if rows && catalogue === null && !adding && !signedOut}
        <Button variant="primary" icon="plus" onclick={() => (adding = true)}>{t('opds_page.add')}</Button>
      {/if}
    {/snippet}
  </PageHead>

  {#if reauth.reauthMethods}
    <ReauthPrompt
      methods={reauth.reauthMethods}
      ondone={() => reauth.afterReauth()}
      oncancel={() => reauth.cancelReauth()}
    />
  {/if}
  {#if signedOut}
    <Alert tone="warning" title={t('source_add.signed_out')} />
  {:else if problem && rows === null}
    <ProblemAlert {problem} kind={refusalOf(problem)} onretry={load} />
  {:else if rows === null}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('sources_page.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else}
    {#if problem}<ProblemAlert {problem} />{/if}
    {#if notice}<Alert tone="success" title={notice} live="polite" />{/if}

    <section aria-labelledby="mine-h" class="block">
      <h2 id="mine-h">{t('opds_page.mine')}</h2>
      {#if adding}
        <div class="sheet">
          <h3>{t('opds_page.add_title')}</h3>
          <p class="hint">{t('opds_page.add_help')}</p>
          <OpdsForm
            initial={catalogue ? { label: catalogue.label, address: catalogue.address, way: catalogue.way } : null}
            ondone={saved} oncancel={() => (adding = false)} onsignedout={() => (signedOut = true)} />
        </div>
      {:else if catalogue}
        {@const held = catalogue}
        <ul class="list" role="list">
          <li class="entry">
            <div class="entry__head">
              <span class="entry__name">{catalogueName(held.label, held.address)}</span>
              {#if held.row}<Badge tone={stateTone(held.row.state)}>{stateLabel(held.row.state)}</Badge>{/if}
            </div>
            <p class="entry__say"><code>{held.address}</code> · {t(authWords[held.way])}</p>
            {#if looked !== null}
              <p class="entry__say" role="status">{t(looked ? 'opds_page.answers' : 'opds_page.silent')}</p>
            {/if}
            <div class="entry__act">
              <Switch
                checked={Boolean(held.row?.active)}
                label={t('opds_page.on', { name: catalogueName(held.label, held.address) })}
                disabled={busy}
                onchange={(event) => toggle(OPDS_KEY, event.currentTarget.checked)}
              />
              <div class="btn-row">
                <Button size="sm" icon="refresh" disabled={busy} onclick={look}>{t('opds_page.test')}</Button>
                <Button size="sm" variant="ghost" disabled={busy} onclick={() => (adding = true)}>{t('opds_page.edit')}</Button>
                {#if removing}
                  <Button size="sm" variant="danger" disabled={busy} onclick={remove}>{t('opds_page.remove_confirm')}</Button>
                  <Button size="sm" variant="ghost" onclick={() => (removing = false)}>{t('opds_page.cancel')}</Button>
                {:else}
                  <Button size="sm" variant="danger-ghost" disabled={busy} onclick={() => (removing = true)}>{t('opds_page.remove')}</Button>
                {/if}
              </div>
            </div>
          </li>
        </ul>
        <p class="hint">{t('opds_page.one_help')}</p>
      {:else}
        <EmptyState title={t('opds_page.empty')} headingLevel={3}>
          {t('opds_page.empty_help')}
          {#snippet actions()}
            <Button variant="primary" icon="plus" onclick={() => (adding = true)}>{t('opds_page.add')}</Button>
          {/snippet}
        </EmptyState>
      {/if}
    </section>

    <section aria-labelledby="free-h" class="block">
      <h2 id="free-h">{t('opds_page.free')}</h2>
      <p class="hint">{t('opds_page.free_help')}</p>
      <ul class="list" role="list">
        {#each LIBRARIES as key (key)}
          {@const row = rowOf(key)}
          <li class="entry">
            <div class="entry__head">
              <span class="entry__name">{sourceName(key)}</span>
              <Badge tone={row?.active ? stateTone(row.state) : 'neutral'}>
                {row?.active ? stateLabel(row.state) : t('sources_page.state.inactive')}
              </Badge>
            </div>
            <p class="entry__say">{t(`source_add.libraries.about.${key}` as MessageKey)}</p>
            <div class="entry__act">
              <Switch
                checked={Boolean(row?.active)}
                label={t('opds_page.on', { name: sourceName(key) })}
                disabled={busy}
                onchange={(event) => toggle(key, event.currentTarget.checked)}
              />
              {#if row?.active}
                <Switch
                  checked={Boolean(row.family)}
                  label={t('source_add.libraries.family', { name: sourceName(key) })}
                  disabled={busy}
                  onchange={(event) => toggleFamily(key, event.currentTarget.checked)}
                />
              {/if}
            </div>
          </li>
        {/each}
      </ul>
      <p class="hint">{t('source_add.libraries.family_help')}</p>
    </section>
  {/if}
</main>

<style>
  .page {
    display: grid;
    gap: var(--space-6);
  }
  .block {
    display: grid;
    gap: var(--space-3);
  }
  .block h2 {
    margin: 0;
    padding-bottom: var(--space-2);
    border-bottom: var(--rule-hair) solid var(--color-ink);
    font: italic 600 var(--step-1) / 1.2 var(--font-text);
  }
  .sheet {
    display: grid;
    gap: var(--space-3);
    padding: var(--space-4);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule);
    border-top: var(--rule-thick) solid var(--color-ink);
  }
  .sheet h3,
  .sheet p {
    margin: 0;
  }
  .list {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .entry {
    display: grid;
    gap: var(--space-2);
    padding: var(--space-4) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .entry__head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }
  .entry__name {
    font-weight: 600;
    font-size: var(--step-1);
    overflow-wrap: anywhere;
  }
  .entry__say {
    margin: 0;
    max-width: var(--measure);
    overflow-wrap: anywhere;
  }
  .entry__say code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
  }
  .entry__act {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
  }
</style>
