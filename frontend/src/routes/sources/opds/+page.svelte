<script lang="ts">
  // « OPDS »: the list of the catalogues the instance reads, and nothing else. Mine (as many as
  // one likes, each with its address) come first, each with its switch, « Modifier » and
  // « Supprimer »; the free libraries that Shelfhold ships (Gutenberg, Wikisource, Standard Ebooks)
  // are in the same list, off until the administrator switches them on. « Ajouter un catalogue
  // OPDS » is here and nowhere else, since this is the one kind of source that is added. A switch,
  // a secret and a deletion are reserved actions: the server asks for a fresh password first and
  // the same call is sent again.
  import { onMount } from 'svelte';
  import {
    deleteCatalogue,
    listCatalogues,
    listSources,
    markFamily,
    searchSource,
    switchSource
  } from '#lib/admin/api.ts';
  import {
    catalogueName,
    LIBRARIES,
    NEEDS_SETTINGS,
    sourceName,
    stateLabel,
    stateTone,
    type CatalogueRow,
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

  const authWords: Record<string, MessageKey> = {
    none: 'opds_page.auth.none',
    basic: 'opds_page.auth.basic',
    api_key_header: 'opds_page.auth.key',
    api_key_query: 'opds_page.auth.key',
    api_key_path: 'opds_page.auth.key'
  };

  let rows = $state<SourceRow[] | null>(null);
  let catalogues = $state<CatalogueRow[]>([]);
  let problem = $state<ProblemView | null>(null);
  let notice = $state<string | null>(null);
  let signedOut = $state(false);
  let busy = $state(false);
  /** the form: a new catalogue (`'new'`), one being edited, or none */
  let form = $state<'new' | CatalogueRow | null>(null);
  let removing = $state<string | null>(null);
  let looked = $state<Record<string, boolean>>({});
  /** raised when the switches must be drawn again from what the server holds */
  let flip = $state(0);
  const reauth = new Reauth();

  async function load(): Promise<void> {
    problem = null;
    try {
      [rows, catalogues] = await Promise.all([listSources().then((r) => r.items), listCatalogues().then((r) => r.items)]);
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
      if (!reauth.askAgain(error, () => act(action, done))) {
        problem = problemView(error);
        flip += 1; // a refused switch goes back to what the server holds
      }
    } finally {
      busy = false;
    }
  }

  const rowOf = (key: string): SourceRow | undefined => rows?.find((r) => r.key === key);
  const familyKeys = $derived((rows ?? []).filter((r) => r.family).map((r) => r.key));
  const nameOf = (c: CatalogueRow): string => catalogueName(c.label, c.base_url);
  const word = (on: boolean): string => t(on ? 'opds_page.state_on' : 'opds_page.state_off');

  const toggle = (key: string, name: string, on: boolean) =>
    act(
      () => switchSource(key, on).then(() => undefined),
      t(on ? 'opds_page.switched_on' : 'opds_page.switched_off', { name })
    );

  const toggleFamily = (key: string, on: boolean) =>
    act(
      () =>
        markFamily(on ? [...new Set([...familyKeys, key])] : familyKeys.filter((k) => k !== key)).then(() => undefined),
      t('source_sheet.family_saved')
    );

  async function look(key: string): Promise<void> {
    try {
      await searchSource(key, '');
      looked[key] = true;
    } catch {
      looked[key] = false;
    }
  }

  const remove = (key: string) =>
    act(async () => {
      await deleteCatalogue(key);
      removing = null;
      delete looked[key];
    }, t('opds_page.removed'));

  function saved(result: { key: string; answers: boolean }): void {
    form = null;
    looked[result.key] = result.answers;
    notice = t('opds_page.saved');
    void load();
  }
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
      <!-- with no catalogue the empty state holds the button: it is not drawn twice -->
      {#if rows && catalogues.length > 0 && form === null && !signedOut}
        <Button variant="primary" icon="plus" onclick={() => (form = 'new')}>{t('opds_page.add')}</Button>
      {/if}
    {/snippet}
  </PageHead>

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
      {#if form !== null}
        <div class="sheet">
          <h3>{form === 'new' ? t('opds_page.add_title') : t('opds_page.edit_title')}</h3>
          {#if form === 'new'}<p class="hint">{t('opds_page.add_help')}</p>{/if}
          <OpdsForm
            initial={form === 'new' ? null : form}
            submitLabel={form === 'new' ? t('opds.form.save') : t('opds.form.save_edit')}
            ondone={saved}
            oncancel={() => (form = null)}
            onsignedout={() => (signedOut = true)}
          />
        </div>
      {/if}
      {#if catalogues.length > 0}
        <ul class="list" role="list">
          {#each catalogues as held (held.key)}
            <li class="entry">
              <div class="entry__head">
                <span class="entry__name">{nameOf(held)}</span>
                <Badge tone={stateTone(held.state)}>{stateLabel(held.state)}</Badge>
              </div>
              <p class="entry__say"><code>{held.base_url}</code> · {t(authWords[held.auth] ?? 'opds_page.auth.none')}</p>
              {#if looked[held.key] !== undefined}
                <p class="entry__say" role="status">{t(looked[held.key] ? 'opds_page.answers' : 'opds_page.silent')}</p>
              {/if}
              <div class="entry__act">
                {#key flip}
                  <Switch
                    checked={held.active}
                    label={word(held.active)}
                    accessibleName={nameOf(held)}
                    disabled={busy}
                    onchange={(event) => toggle(held.key, nameOf(held), event.currentTarget.checked)}
                  />
                {/key}
                <div class="btn-row">
                  <Button size="sm" icon="refresh" disabled={busy || !held.active} onclick={() => look(held.key)}>
                    {t('opds_page.test')}
                  </Button>
                  <Button size="sm" variant="ghost" disabled={busy} onclick={() => (form = held)}>{t('opds_page.edit')}</Button>
                  {#if removing !== held.key}
                    <Button size="sm" variant="danger-ghost" disabled={busy} onclick={() => (removing = held.key)}>
                      {t('opds_page.remove')}
                    </Button>
                  {/if}
                </div>
              </div>
              {#if removing === held.key}
                <div class="confirm" role="group" aria-label={t('opds_page.remove_confirm')}>
                  <p class="hint">{t('opds_page.remove_help')}</p>
                  <div class="btn-row">
                    <Button size="sm" variant="danger" disabled={busy} onclick={() => remove(held.key)}>
                      {t('opds_page.remove_confirm')}
                    </Button>
                    <Button size="sm" variant="ghost" onclick={() => (removing = null)}>{t('opds_page.cancel')}</Button>
                  </div>
                </div>
              {/if}
            </li>
          {/each}
        </ul>
      {:else if form === null}
        <EmptyState title={t('opds_page.empty')} headingLevel={3}>
          {t('opds_page.empty_help')}
          {#snippet actions()}
            <Button variant="primary" icon="plus" onclick={() => (form = 'new')}>{t('opds_page.add')}</Button>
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
              {#if row && !row.configured}
                <Badge tone="warning">{t('sources_page.to_set')}</Badge>
              {:else}
                <Badge tone={row?.active ? stateTone(row.state) : 'neutral'}>
                  {row?.active ? stateLabel(row.state) : t('sources_page.state.inactive')}
                </Badge>
              {/if}
            </div>
            <p class="entry__say">{t(`source_add.libraries.about.${key}` as MessageKey)}</p>
            {#if row && !row.configured}<p class="entry__say">{t('opds_page.to_set_help')}</p>{/if}
            <div class="entry__act">
              {#key flip}
                <Switch
                  checked={Boolean(row?.active)}
                  label={word(Boolean(row?.active))}
                  accessibleName={sourceName(key)}
                  disabled={busy || (row !== undefined && !row.configured && !row.active)}
                  onchange={(event) => toggle(key, sourceName(key), event.currentTarget.checked)}
                />
              {/key}
              {#if row && (!row.configured || NEEDS_SETTINGS.includes(key))}
                <Button
                  href={`/sources/${key}`}
                  size="sm"
                  variant={row.configured ? 'ghost' : 'primary'}
                  aria-label={t('opds_page.settings_named', { name: sourceName(key) })}
                >
                  {row.configured ? t('opds_page.settings') : t('opds_page.set_up')}
                </Button>
              {/if}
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
  .confirm {
    display: grid;
    gap: var(--space-2);
    padding: var(--space-3);
    border: var(--rule-hair) solid var(--color-rule);
    border-left: var(--rule-thick) solid var(--color-danger, var(--color-ink));
  }
  .confirm p {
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
