<script lang="ts">
  // The forms of the readers that are not a Kavita: Komga, Calibre-Web Automated, a Kobo, a simple
  // folder — the same ones in « Réglages, Destinations, Ajouter un lecteur » and in the reader step
  // of the first-run journey (L91). The server is the gate: a Komga key and a folder map are
  // reserved actions (a fresh password may be asked, and the same call is sent again); the keys
  // typed here live in memory for the time of the request.
  // « Tester la connexion » looks at the server before anything is added: the address, the key, the
  // version, and the account it opens — no key created, nothing stored. The folder forms have no
  // server to look at: the button is only drawn where there is one.
  import { addFolderTarget, addKomga, testKomga } from '#lib/admin/api.ts';
  import { cwaCompose, folderMap, openLink, type FormKind } from '#lib/admin/readers.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { Reauth } from '#lib/guard.svelte.ts';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsSession } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import Say from '#lib/ui/molecules/Say.svelte';

  let {
    kind,
    onadded,
    askLevel = 2
  }: {
    kind: FormKind;
    /** the server accepted: the id of the new reader, and the name it was given */
    onadded?: (id: string, name: string) => void;
    /** the level of the title of the section (2 under a page title, 3 under a section title) */
    askLevel?: 2 | 3;
  } = $props();

  let name = $state('');
  let url = $state('');
  let apiKey = $state('');
  let local = $state('');
  let remote = $state('');
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  let signedOut = $state(false);
  let badFolder = $state(false);
  /** « Tester la connexion »: what the look found, or the refusal, before anything is added */
  let testing = $state(false);
  let tested = $state<{ ok: boolean; what: string; how: string | null } | null>(null);
  const reauth = new Reauth();

  const komgaLink = $derived(kind === 'komga' ? openLink(url, 'komga') : null);

  /* The three refusals of a Komga look, said in a sentence of ours: the server's own is written
     for Kavita, and a Komga key refused for a key Komga does not know is not the same thing as an
     address out of reach or a key of a plain account (L91, EF-EXP-020). */
  const REFUSALS = ['unreachable', 'key_refused', 'not_admin'] as const;

  function refusal(view: ProblemView): { what: string; how: string } | null {
    const reason = view.reason;
    if (kind !== 'komga' || !reason || !(REFUSALS as readonly string[]).includes(reason)) return null;
    return {
      what: t(`readers.komga.err.${reason}.what` as MessageKey),
      how: t(`readers.komga.err.${reason}.how` as MessageKey)
    };
  }

  /** The facts of a look that went through: the version, then the account when the server says. */
  function look(version: string | null, account: string | null): string | null {
    const facts = [
      version === null ? null : t('readers.test.version', { version }),
      account === null ? null : t('readers.test.account', { account })
    ].filter((fact): fact is string => fact !== null);
    return facts.length > 0 ? facts.join(' · ') : null;
  }

  async function test(): Promise<void> {
    if (kind !== 'komga') return;
    testing = true;
    tested = null;
    try {
      const seen = await testKomga(url.trim(), apiKey);
      tested = { ok: true, what: t('readers.test.ok'), how: look(seen.version, seen.account) };
    } catch (error) {
      if (reauth.askAgain(error, test)) return; // the password is asked in place, then it runs again
      const view = problemView(error);
      const said = refusal(view);
      tested = {
        ok: false,
        what: said?.what ?? view.title,
        how: said?.how ?? ([view.cause, view.action].filter(Boolean).join(' ') || null)
      };
    } finally {
      testing = false;
    }
  }

  async function submit(): Promise<void> {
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
      // the name the person gave, else the one the kind reads as on the screen
      onadded?.(created.id, name.trim() || t(`readers.kind.${kind}` as MessageKey));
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

<section aria-labelledby="form-h" class="reader-form">
  <svelte:element this={`h${askLevel}`} id="form-h">{t(`readers.kind.${kind}` as MessageKey)}</svelte:element>
  <p>{t(`readers.${kind}.help` as MessageKey)}</p>
  {#if signedOut}
    <Alert tone="warning" title={t('readers.add.signed_out')} />
  {/if}
  {#if reauth.reauthMethods}
    <ReauthPrompt methods={reauth.reauthMethods} ondone={() => reauth.afterReauth()} oncancel={() => reauth.cancelReauth()} />
  {/if}
  {#if problem}<Alert tone="danger" title={problem.title} live="assertive">{problem.cause}</Alert>{/if}
  <form
    class="form"
    autocomplete="off"
    onsubmit={(event) => {
      event.preventDefault();
      void submit();
    }}
  >
    {#if kind === 'komga'}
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
    {:else}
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
    {/if}
    <Field label={t('readers.name')}>
      {#snippet children(control)}
        <Input {...control} type="text" bind:value={name} placeholder={kind === 'komga' ? 'komga' : kind} />
      {/snippet}
    </Field>
    {#if badFolder}<Alert tone="danger" title={t('readers.folder.invalid')} live="assertive" />{/if}
    {#if kind === 'cwa'}
      <Alert tone="info" title={t('readers.cwa.compose_title')}>
        <p>{t('readers.cwa.compose_help')}</p>
        <pre class="compose"><code>{cwaCompose(local)}</code></pre>
      </Alert>
    {/if}
    {#if kind === 'komga'}
      {#if tested}
        <Say
          tone={tested.ok ? 'success' : 'danger'}
          what={tested.what}
          how={tested.how}
          live={tested.ok ? 'polite' : 'assertive'}
        />
      {/if}
      <div class="btn-row">
        <Button
          type="button"
          variant="ghost"
          loading={testing}
          disabled={url.trim() === '' || apiKey === '' || busy}
          onclick={test}
        >
          {t('readers.test.do')}
        </Button>
        <Button type="submit" variant="primary" loading={busy} disabled={url.trim() === '' || apiKey === ''}>
          {t('readers.add.connect')}
        </Button>
      </div>
    {:else}
      <div class="btn-row">
        <Button type="submit" variant="primary" loading={busy} disabled={local.trim() === ''}>{t('readers.add.create')}</Button>
      </div>
    {/if}
  </form>
</section>

<style>
  .reader-form,
  .form {
    display: grid;
    gap: var(--space-4);
  }
  .compose {
    overflow-x: auto;
    margin: 0;
    font-size: var(--step--1);
  }
</style>
