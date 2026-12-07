<script lang="ts">
  // « Avec quoi lisez-vous ? » One choice, then « Valider »: Kavita (connected here, in the
  // column, one question at a time) or reading in Shelfhold itself. Another reader (Komga, a Kobo,
  // a folder) is set up later from the settings: « Passer » leaves it for then.
  import { setStepChoice } from '#lib/api/index.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import KavitaConnect from '#lib/components/KavitaConnect.svelte';
  import { t } from '#lib/i18n/index.ts';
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

  type Choice = 'kavita' | 'shelfhold';
  let choice = $state<Choice | null>(null);
  let missing = $state(false);
  let phase = $state<'choose' | 'kavita'>('choose');
  let signedOut = $state(false);
  const guard = new Guarded();

  async function validate(): Promise<void> {
    missing = choice === null;
    if (choice === null) return;
    if (choice === 'kavita') {
      phase = 'kavita';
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
  {#if phase === 'kavita'}
    {#if signedOut}
      <Ask level={1} title={t('admin.wizard.compte.signed_out_title')} why={t('admin.wizard.signed_out')} />
    {:else}
      <KavitaConnect
        embedded
        askLevel={1}
        onconnected={() => onconnected()}
        onfinish={(address) => onnext(t('onb.reader.summary_kavita', { address }))}
        onsignedout={() => (signedOut = true)}
      />
      <div class="go go--start">
        <Button variant="ghost" onclick={() => (phase = 'choose')}>{t('onb.back')}</Button>
        <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      </div>
    {/if}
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
