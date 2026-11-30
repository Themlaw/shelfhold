<script lang="ts">
  // « À nommer » (EF-EXP-032): the editions that wait for a human word, in one place and in bulk. A
  // library adopted or filled in bulk holds hundreds of them: a language unknown (`x-unknown`), a
  // series name another series already bears. A language is given to a ticked set at once; a
  // name is typed on its own row and kept with Enter. Each answer goes to the method of
  // `edition set-lang` / `edition set-series-name`, and what was kept leaves the list.
  import { onMount } from 'svelte';
  import { editionSetLang, editionSetSeriesName, toNameList } from '#lib/api/index.ts';
  import type { NamingLanguageWait, NamingSeriesWait, ToNameOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Guard } from '#lib/guard.svelte.ts';
  import { formatNumber } from '#lib/i18n/format.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { isForbidden, needsReauth, needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import ErrorState from '#lib/ui/molecules/ErrorState.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const COMMON = ['fr', 'en', 'ja', 'ko', 'zh', 'es', 'de', 'it', 'pt'] as const;

  const guard = new Guard();
  const action = new AdminAction();
  let waits = $state<ToNameOut | null>(null);
  let ticked = $state<Record<string, boolean>>({});
  let bulkLang = $state('');
  let langError = $state('');
  let typed = $state<Record<string, string>>({});
  let failed = $state<string[]>([]);
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const chosen = $derived((waits?.languages ?? []).filter((w) => ticked[w.edition_id]));
  const allTicked = $derived(!!waits && waits.languages.length > 0 && chosen.length === waits.languages.length);

  async function load(): Promise<void> {
    await guard.run(async () => {
      const { data } = await toNameList({ throwOnError: true });
      waits = data;
    });
  }
  onMount(load);

  function tickAll(on: boolean): void {
    const next: Record<string, boolean> = {};
    for (const w of waits?.languages ?? []) next[w.edition_id] = on;
    ticked = next;
  }

  async function setOne(item: NamingLanguageWait, lang: string): Promise<boolean> {
    try {
      await editionSetLang({
        headers: headers(),
        path: { edition_id: item.edition_id },
        body: { lang },
        throwOnError: true
      });
      return true;
    } catch (error) {
      if (needsReauth(error) || needsSession(error) || isForbidden(error)) throw error; // stops the batch
      failed = [...failed, item.edition_id];
      return false;
    }
  }

  /** The same language for every ticked edition; the ones the server refuses stay ticked, said. */
  async function applyLanguage(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    langError = '';
    const lang = bulkLang.trim();
    if (!lang) {
      langError = t('admin.noms.lang_required');
      return;
    }
    if (chosen.length === 0) {
      langError = t('admin.noms.pick_some');
      return;
    }
    failed = [];
    const batch = [...chosen];
    let done = 0;
    const ok = await action.act(async () => {
      const queue = batch.filter((w) => waits?.languages.some((x) => x.edition_id === w.edition_id));
      const workers = Array.from({ length: Math.min(4, queue.length) }, async () => {
        for (let item = queue.shift(); item; item = queue.shift()) {
          if (await setOne(item, lang)) {
            done += 1;
            if (waits) waits.languages = waits.languages.filter((x) => x.edition_id !== item.edition_id);
            delete ticked[item.edition_id];
          }
        }
      });
      await Promise.all(workers);
    });
    if (waits) waits.language_count = Math.max(0, waits.language_count - done);
    if (ok) {
      action.notice =
        failed.length > 0
          ? t('admin.noms.lang_partial', { done, failed: failed.length })
          : t('admin.noms.lang_done', { count: done });
    }
  }

  async function saveName(item: NamingSeriesWait): Promise<void> {
    const name = (typed[item.edition_id] ?? '').trim();
    if (!name) return;
    const ok = await action.act(async () => {
      await editionSetSeriesName({
        headers: headers(),
        path: { edition_id: item.edition_id },
        body: { name },
        throwOnError: true
      });
    }, t('admin.noms.name_done', { title: item.title }));
    if (ok && waits) {
      waits.names = waits.names.filter((x) => x.edition_id !== item.edition_id);
      waits.name_count = Math.max(0, waits.name_count - 1);
    }
  }
</script>

<svelte:head><title>{t('admin.noms.title')}</title></svelte:head>

<main class="page">
  <PageHead
    title={t('admin.noms.title')}
    lede={t('admin.noms.lede')}
    crumbs={[{ label: t('toShelve.title'), href: '/a-ranger' }, { label: t('admin.noms.title') }]}
  />

  {#if guard.state === 'forbidden'}
    <ErrorState kind="forbidden" title={t('admin.noms.forbidden_title')} headingLevel={2}>{t('admin.noms.forbidden')}</ErrorState>
  {:else if guard.state === 'signed_out'}
    <ErrorState kind="signed-out" title={t('admin.signed_out_title')} headingLevel={2}>{t('admin.signed_out')}</ErrorState>
  {:else if guard.state === 'failed'}
    <ErrorState kind="server" title={t('admin.noms.failed_title')} headingLevel={2}>
      {t('admin.import.failed')}
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('error.retry')}</Button>{/snippet}
    </ErrorState>
  {:else if !waits}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('admin.noms.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else}
    {#if action.notice}<Alert tone="success" title={action.notice} live="polite" />{/if}
    {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}

    {#if waits.language_count === 0 && waits.name_count === 0}
      <EmptyState title={t('admin.noms.none')} headingLevel={2}>
        {t('admin.noms.none_next')}
        {#snippet actions()}<Button href="/a-ranger">{t('toShelve.title')}</Button>{/snippet}
      </EmptyState>
    {/if}

    {#if waits.language_count > 0}
      <section class="section" aria-labelledby="noms-lang">
        <div class="section-head">
          <h2 id="noms-lang">{t('admin.noms.lang_title', { count: waits.language_count })}</h2>
        </div>
        <p class="hint">{t('admin.noms.lang_help')}</p>
        <form class="bulk" onsubmit={applyLanguage} novalidate>
          <div class="bulk__field">
            <label for="bulk-lang">{t('admin.noms.lang_field')}</label>
            <Input id="bulk-lang" bind:value={bulkLang} list="common-langs" autocomplete="off" maxlength={16} />
            <datalist id="common-langs">{#each COMMON as code (code)}<option value={code}></option>{/each}</datalist>
          </div>
          <Button type="submit" variant="primary" loading={action.busy}>
            {t('admin.noms.lang_apply', { count: chosen.length })}
          </Button>
          {#if langError}<p class="error" role="alert">{langError}</p>{/if}
        </form>
        <Checkbox
          label={t('admin.noms.tick_all', { count: waits.languages.length })}
          checked={allTicked}
          onchange={(e) => tickAll((e.target as HTMLInputElement).checked)}
        />
        <ul class="rows" role="list" data-testid="language-waits">
          {#each waits.languages as item (item.edition_id)}
            <li class:row--failed={failed.includes(item.edition_id)}>
              <Checkbox
                label={item.title}
                checked={!!ticked[item.edition_id]}
                onchange={(e) => (ticked[item.edition_id] = (e.target as HTMLInputElement).checked)}
              />
              {#if item.lang_raw}<span class="muted">{t('admin.noms.raw', { raw: item.lang_raw })}</span>{/if}
              {#if failed.includes(item.edition_id)}<span class="error">{t('admin.noms.lang_refused')}</span>{/if}
            </li>
          {/each}
        </ul>
        {#if waits.language_count > waits.languages.length}
          <p class="hint">{t('admin.noms.more', { count: formatNumber(waits.language_count - waits.languages.length) })}</p>
        {/if}
      </section>
    {/if}

    {#if waits.name_count > 0}
      <section class="section" aria-labelledby="noms-name">
        <div class="section-head"><h2 id="noms-name">{t('admin.noms.name_title', { count: waits.name_count })}</h2></div>
        <p class="hint">{t('admin.noms.name_help')}</p>
        <ul class="rows" role="list" data-testid="name-waits">
          {#each waits.names as item (item.edition_id)}
            <li>
              <form
                class="name"
                onsubmit={(event) => {
                  event.preventDefault();
                  void saveName(item);
                }}
              >
                <div class="name__who">
                  <strong>{item.title}</strong>
                  {#if item.taken_name}<span class="muted">{t('admin.noms.taken', { name: item.taken_name })}</span>{/if}
                </div>
                <Input
                  aria-label={t('admin.noms.name_for', { title: item.title })}
                  value={typed[item.edition_id] ?? ''}
                  oninput={(e: Event) => (typed[item.edition_id] = (e.currentTarget as HTMLInputElement).value)}
                  maxlength={200}
                  autocomplete="off"
                />
                <Button type="submit" disabled={!(typed[item.edition_id] ?? '').trim()}>{t('admin.save')}</Button>
              </form>
            </li>
          {/each}
        </ul>
        {#if waits.name_count > waits.names.length}
          <p class="hint">{t('admin.noms.more', { count: formatNumber(waits.name_count - waits.names.length) })}</p>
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
  .bulk {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: var(--space-3);
    padding-block: var(--space-3);
  }
  .bulk__field {
    display: grid;
    gap: var(--space-1);
  }
  .rows {
    margin: 0;
    padding: 0;
    list-style: none;
    display: grid;
  }
  .rows > li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    padding-block: var(--space-2);
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .name {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    inline-size: 100%;
  }
  .name__who {
    display: grid;
    min-inline-size: 12rem;
    flex: 1 1 14rem;
  }
  .muted {
    color: var(--color-muted);
  }
  .error {
    margin: 0;
    color: var(--color-danger-text, var(--color-danger));
    font-weight: 600;
  }
</style>
