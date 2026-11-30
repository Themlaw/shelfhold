<script lang="ts">
  // "Add a reader": « Avec quoi lisez-vous ? ». Kavita, Komga, Calibre-Web Automated, Kobo, a simple
  // folder, or none (the built-in reader and the OPDS feed need nothing added). The server is the
  // gate: a Komga key and a folder map are reserved actions (a fresh password may be asked, and
  // the same call is sent again); the keys typed here live in memory for the time of the request.
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { addFolderTarget, addKomga } from '#lib/admin/api.ts';
  import { cwaCompose, folderMap, openLink, READER_KINDS, type ReaderKind } from '#lib/admin/readers.ts';
  import KavitaConnect from '#lib/components/KavitaConnect.svelte';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import ProblemAlert from '#lib/ui/molecules/ProblemAlert.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const asked = page.url.searchParams.get('kind');
  let kind = $state<ReaderKind | null>(
    asked && (READER_KINDS as readonly string[]).includes(asked) ? (asked as ReaderKind) : null
  );
  let name = $state('');
  let url = $state('');
  let apiKey = $state('');
  let local = $state('');
  let remote = $state('');
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  let signedOut = $state(false);
  let badFolder = $state(false);
  const reauth = new Reauth();

  const komgaLink = $derived(openLink(url, 'komga'));
  const isFolder = $derived(kind === 'cwa' || kind === 'kobo' || kind === 'native-folder');

  function choose(next: ReaderKind): void {
    kind = next;
    problem = null;
    name = '';
  }

  // eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin
  const done = (id: string) => goto(`/reglages/destinations/${encodeURIComponent(id)}`);

  async function submit(): Promise<void> {
    if (!kind || kind === 'none' || kind === 'kavita') return;
    const label = name.trim() || kind;
    let call: () => Promise<{ id: string }>;
    if (kind === 'komga') {
      const key = apiKey;
      call = () => addKomga(label, url.trim(), key);
    } else {
      const map = folderMap(local, remote);
      badFolder = map === null;
      if (map === null) return;
      call = () => addFolderTarget(kind as 'cwa' | 'kobo' | 'native-folder', label, map);
    }
    busy = true;
    problem = null;
    try {
      const created = await call();
      apiKey = '';
      await done(created.id);
    } catch (error) {
      if (reauth.askAgain(error, submit)) return;
      apiKey = '';
      if (needsSession(error)) signedOut = true;
      else problem = problemView(error);
    } finally {
      busy = false;
    }
  }
</script>

<svelte:head>
  <title>{t('readers.add.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('readers.add.title')}
    crumbs={[
      { label: t('settings.title'), href: '/reglages' },
      { label: t('destinations.title'), href: '/reglages/destinations' },
      { label: t('readers.add.title') }
    ]}
    lede={t('readers.add.lede')}
  />

  <fieldset class="choice">
    <legend>{t('readers.add.question')}</legend>
    {#each READER_KINDS as option (option)}
      <label class="choice__item">
        <input type="radio" name="reader" value={option} checked={kind === option} onchange={() => choose(option)} />
        <span>
          <strong>{t(`readers.kind.${option}` as MessageKey)}</strong>
          <span class="hint">{t(`readers.about.${option}` as MessageKey)}</span>
        </span>
      </label>
    {/each}
  </fieldset>

  {#if signedOut}
    <Alert tone="warning" title={t('readers.add.signed_out')} />
  {/if}
  {#if reauth.reauthMethods}
    <ReauthPrompt methods={reauth.reauthMethods} ondone={() => reauth.afterReauth()} oncancel={() => reauth.cancelReauth()} />
  {/if}
  {#if problem}<ProblemAlert {problem} />{/if}

  {#if kind === 'kavita'}
    <section aria-labelledby="form-h">
      <h2 id="form-h">{t('readers.kind.kavita')}</h2>
      <KavitaConnect onconnected={done} onsignedout={() => (signedOut = true)} />
    </section>
  {:else if kind === 'komga'}
    <section aria-labelledby="form-h">
      <h2 id="form-h">{t('readers.kind.komga')}</h2>
      <p>{t('readers.komga.help')}</p>
      <form
        class="form"
        autocomplete="off"
        onsubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <Field label={t('readers.komga.url')} required>
          {#snippet children(control)}
            <Input {...control} type="url" bind:value={url} placeholder="http://komga:25600" mono />
          {/snippet}
        </Field>
        {#if komgaLink}
          <p>
            <Button href={komgaLink} target="_blank" rel="noopener noreferrer" size="sm" icon="send">{t('readers.komga.open')}</Button>
            <span class="hint">{t('readers.komga.key_help')}</span>
          </p>
        {/if}
        <Field label={t('readers.komga.key')} required>
          {#snippet children(control)}
            <Input {...control} type="password" bind:value={apiKey} autocomplete="off" mono />
          {/snippet}
        </Field>
        <Field label={t('readers.name')}>
          {#snippet children(control)}
            <Input {...control} type="text" bind:value={name} placeholder="komga" />
          {/snippet}
        </Field>
        <div class="btn-row">
          <Button type="submit" variant="primary" loading={busy} disabled={url.trim() === '' || apiKey === ''}>{t('readers.add.connect')}</Button>
        </div>
      </form>
    </section>
  {:else if isFolder}
    <section aria-labelledby="form-h">
      <h2 id="form-h">{t(`readers.kind.${kind}` as MessageKey)}</h2>
      <p>{t(`readers.${kind}.help` as MessageKey)}</p>
      <form
        class="form"
        onsubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <Field label={t('readers.folder.local')} hint={t('readers.folder.local_hint')} required>
          {#snippet children(control)}
            <Input {...control} type="text" bind:value={local} placeholder="/library/depot" mono />
          {/snippet}
        </Field>
        <Field label={t('readers.folder.remote')} hint={t('readers.folder.remote_hint')}>
          {#snippet children(control)}
            <Input {...control} type="text" bind:value={remote} placeholder="/cwa-ingest" mono />
          {/snippet}
        </Field>
        <Field label={t('readers.name')}>
          {#snippet children(control)}
            <Input {...control} type="text" bind:value={name} placeholder={kind ?? ''} />
          {/snippet}
        </Field>
        {#if badFolder}<Alert tone="danger" title={t('readers.folder.invalid')} live="assertive" />{/if}
        {#if kind === 'cwa'}
          <Alert tone="info" title={t('readers.cwa.compose_title')}>
            <p>{t('readers.cwa.compose_help')}</p>
            <pre class="compose"><code>{cwaCompose(local)}</code></pre>
          </Alert>
        {/if}
        <div class="btn-row">
          <Button type="submit" variant="primary" loading={busy} disabled={local.trim() === ''}>{t('readers.add.create')}</Button>
        </div>
      </form>
    </section>
  {:else if kind === 'none'}
    <section aria-labelledby="form-h">
      <h2 id="form-h">{t('readers.none.title')}</h2>
      <p>{t('readers.none.body')}</p>
      <ul>
        <li>{t('readers.none.builtin')}</li>
        <li>{t('readers.none.opds')}</li>
        <li>{t('readers.none.kobo')}</li>
      </ul>
      <p>{t('readers.none.nothing_added')}</p>
      <div class="btn-row">
        <Button href="/" variant="primary">{t('readers.none.back')}</Button>
        <Button href="/appareils" variant="secondary">{t('readers.none.devices')}</Button>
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
    gap: var(--space-4);
  }
  .choice {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    display: grid;
    gap: var(--space-3);
  }
  .choice legend {
    font-weight: 600;
  }
  .choice__item {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-3);
    align-items: start;
    min-height: var(--target);
  }
  .choice__item span span {
    display: block;
  }
  .compose {
    overflow-x: auto;
    margin: 0;
    font-size: var(--step--1);
  }
</style>
