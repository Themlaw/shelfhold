<script lang="ts">
  // « Avec quoi lisez-vous ? » One choice, then « Valider »: Kavita (connected here, in the
  // column, one question at a time), Komga, a Kobo or a simple folder — the forms of « Réglages,
  // Destinations, Ajouter un lecteur », the same ones (L91) — or reading in Shelfhold itself.
  // « Passer » leaves the whole step for later.
  import { listTargets } from '#lib/admin/api.ts';
  import type { FormKind } from '#lib/admin/readers.ts';
  import { setStepChoice, wizardShelf, wizardState } from '#lib/api/index.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import KavitaConnect from '#lib/components/KavitaConnect.svelte';
  import ReaderForm from '#lib/components/ReaderForm.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import type { IconName } from '#lib/ui/atoms/icons.ts';
  import { Guarded } from '#lib/onboarding.svelte.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';

  let {
    onnext,
    onskip,
    onconnected
  }: {
    onnext: (summary: string) => void;
    onskip: () => void;
    /** a Kavita was connected: the journey will ask for its shared folder next */
    onconnected: () => void;
  } = $props();

  type Choice = 'kavita' | 'komga' | 'kobo' | 'native-folder' | 'shelfhold';
  let choice = $state<Choice | null>(null);
  let missing = $state(false);
  let phase = $state<'choose' | 'reader'>('choose');
  let signedOut = $state(false);
  const guard = new Guarded();
  const BOOKS_SHELF = 'Livres';
  /** the Kavita connected in this run */
  let readerId: string | null = null;
  /** the other readers the same step offers, with the icon of their card */
  const OTHER_READERS: readonly { kind: FormKind; icon: IconName }[] = [
    { kind: 'komga', icon: 'books' },
    { kind: 'kobo', icon: 'device' },
    { kind: 'native-folder', icon: 'archive' }
  ];
  /** the kind whose form is drawn: a Komga or a folder (a Kavita has its own conversation) */
  const formKind = $derived(
    choice === 'komga' || choice === 'kobo' || choice === 'native-folder' ? choice : null
  );

  /** « Continuer » after the connection: the shelf of the books is linked to the new reader, in
   * the folder of the same name, the shelf kept as it is (`shelf create --target --subpath`). A new
   * instance already holds its shelves, so no later step of the journey makes them: this is where
   * the one shelf of the books meets the reader. The others (manga, comics, family) are linked
   * from the sheet of the reader, one decision each. */
  async function linkShelves(address: string): Promise<void> {
    const headers = { 'X-CSRF-Token': csrfToken() };
    const ok = await guard.run(async () => {
      const reader = (await listTargets()).items.find((row) => row.id === readerId);
      if (!reader) return;
      const { data } = await wizardState({ throwOnError: true });
      if (!data.shelves.some((shelf) => shelf.name === BOOKS_SHELF)) return;
      await wizardShelf({
        headers,
        body: { name: BOOKS_SHELF, target: reader.name, max_age: 'keep', subpath: BOOKS_SHELF },
        throwOnError: true
      });
    });
    if (ok) onnext(t('onb.reader.summary_kavita', { address }));
  }

  async function validate(): Promise<void> {
    missing = choice === null;
    if (choice === null) return;
    if (choice !== 'shelfhold') {
      phase = 'reader';  // the form of that reader, Kavita's conversation included
      return;
    }
    const ok = await guard.run(async () => {
      await setStepChoice({
        path: { step: 'readers' },
        headers: { 'X-CSRF-Token': csrfToken() },
        body: { choice: 'chosen' },
        throwOnError: true
      });
    });
    if (ok) onnext(t('onb.reader.summary_shelfhold'));
  }
</script>

<div class="step">
  {#if phase === 'reader' && choice === 'kavita'}
    {#if signedOut}
      <Ask level={1} title={t('admin.wizard.compte.signed_out_title')} why={t('admin.wizard.signed_out')} />
    {:else}
      <KavitaConnect
        embedded
        askLevel={1}
        onconnected={(id) => {
          readerId = id;
          onconnected();
        }}
        onfinish={linkShelves}
        onsignedout={() => (signedOut = true)}
      />
      <Notices {guard} />
      <p class="hint">{t('onb.reader.kavita_shelves')}</p>
      <div class="go go--start">
        <Button variant="ghost" onclick={() => (phase = 'choose')}>{t('onb.back')}</Button>
        <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      </div>
    {/if}
  {:else if phase === 'reader' && formKind}
    <ReaderForm
      kind={formKind}
      askLevel={2}
      onadded={(_id, added) => onnext(t('onb.reader.summary_added', { name: added }))}
    />
    <div class="go go--start">
      <Button variant="ghost" onclick={() => (phase = 'choose')}>{t('onb.back')}</Button>
      <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
    </div>
  {:else}
    <Ask level={1} title={t('setup.step.readers.ask')} why={t('onb.reader.why')} />
    <Notices {guard} />
    <fieldset class="ways">
      <legend class="visually-hidden">{t('setup.step.readers.ask')}</legend>
      <label class="way-card" class:is-picked={choice === 'kavita'}>
        <input type="radio" name="reader" value="kavita" bind:group={choice} />
        <Icon name="books" />
        <span class="way-card__body">
          <strong>{t('onb.reader.kavita')}</strong>
          <span>{t('onb.reader.kavita_help')}</span>
        </span>
      </label>
      {#each OTHER_READERS as way (way.kind)}
        <label class="way-card" class:is-picked={choice === way.kind}>
          <input type="radio" name="reader" value={way.kind} bind:group={choice} />
          <Icon name={way.icon} />
          <span class="way-card__body">
            <strong>{t(`readers.kind.${way.kind}` as MessageKey)}</strong>
            <span>{t(`readers.about.${way.kind}` as MessageKey)}</span>
          </span>
        </label>
      {/each}
      <label class="way-card" class:is-picked={choice === 'shelfhold'}>
        <input type="radio" name="reader" value="shelfhold" bind:group={choice} />
        <Icon name="eye" />
        <span class="way-card__body">
          <strong>{t('setup.step.readers.choose')}</strong>
          <span>{t('onb.reader.shelfhold_help')}</span>
        </span>
      </label>
    </fieldset>
    <p class="hint">{t('onb.reader.other')}</p>
    {#if missing}<p class="missing" role="alert">{t('onb.reader.missing')}</p>{/if}
    <div class="go">
      <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      <Button variant="primary" size="lg" loading={guard.busy} onclick={validate}>{t('onb.validate')}</Button>
    </div>
  {/if}
</div>

<style>
  .step {
    display: grid;
    gap: var(--space-5);
  }
  .hint,
  .missing {
    margin: 0;
    max-width: var(--measure);
  }
  .missing {
    color: var(--color-err);
  }
  .ways {
    display: grid;
    gap: var(--space-3);
    margin: 0;
    padding: 0;
    border: 0;
  }
  .way-card {
    display: grid;
    grid-template-columns: auto auto minmax(0, 1fr);
    align-items: start;
    gap: var(--space-3);
    padding: var(--space-4);
    background: var(--color-surface);
    border: var(--rule-hair) solid var(--color-rule-strong);
    border-radius: var(--radius-sm);
    cursor: pointer;
    min-height: var(--target);
  }
  .way-card.is-picked {
    border-color: var(--color-accent);
    box-shadow: inset 0 0 0 1px var(--color-accent);
    background: var(--color-accent-soft);
  }
  .way-card:focus-within {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .way-card__body {
    display: grid;
    gap: var(--space-1);
  }
  .way-card__body span {
    color: var(--color-muted);
  }
  .go {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .go--start {
    justify-content: flex-start;
  }
  @media (max-width: 40rem) {
    .go {
      flex-direction: column-reverse;
      align-items: stretch;
    }
  }
</style>
