<script lang="ts">
  // The shelves step (EF-UX-001, EF-SRC-009, L92). It starts from the shelves the instance holds —
  // « Manga » made by the first installation, a shelf of an adopted library — instead of proposing
  // to make a new one; it says what each source brings (« Suwayomi suit 39 séries ») and how many
  // series wait for a shelf. The gesture is one click: the shelf that is there is bound to the
  // reader (`POST /setup/shelf` with `max_age: keep`, the route of `shelfhold shelf create
  // --max-age keep`), and the next follow cycle files the waiting series on it. A shelf below 18+
  // is never proposed: a series of a source goes to an adult shelf alone (EF-EXP-050). The free
  // libraries a child may search are chosen here too (D13).
  import { onMount } from 'svelte';
  import { precreate, wizardMarkFamily, wizardShelf, wizardState } from '#lib/api/index.ts';
  import type { WizardStateOut } from '#lib/api/types.gen.ts';
  import { targetLabel } from '#lib/admin/readers.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import SentenceShelf from '#lib/components/SentenceShelf.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { Guarded } from '#lib/onboarding.svelte.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Radio from '#lib/ui/atoms/Radio.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import { FAMILY_BY_DEFAULT, FOLLOWING_NAMES, SOURCE_NAMES } from '#lib/wizard.ts';

  let {
    onnext,
    onskip,
    target = null
  }: {
    onnext: (summary: string) => void;
    onskip: () => void;
    /** the reader the address names (`?target=`, the one Destinations sent), by id */
    target?: string | null;
  } = $props();

  let facts = $state<WizardStateOut | null>(null);
  let family = $state<string[]>([]);
  /** the shelf the one click binds to the reader (the first grown-up one until the admin chooses) */
  let picked = $state<string | null>(null);
  const guard = new Guarded();
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  const held = $derived((facts?.shelves ?? []).filter((shelf) => shelf.created));
  /** every reader the instance has: a Kavita, a Komga, a Kobo, a folder (#530) */
  const readers = $derived(facts?.targets ?? []);
  const reader = $derived(readers.find((one) => one.id === target) ?? readers[0] ?? null);
  const adults = $derived(held.filter((shelf) => shelf.adult));
  /** an adult shelf no reader reads yet: what the series of a source may be filed on */
  const free = $derived(adults.filter((shelf) => !shelf.linked));
  const choice = $derived(picked ?? free[0]?.name ?? null);
  const waiting = $derived(facts?.awaiting_shelf ?? 0);

  onMount(() =>
    guard.run(async () => {
      const { data } = await wizardState({ throwOnError: true });
      facts = data;
      // an instance that already marked some sources keeps its own choice; a fresh one proposes
      const marked = data.sources.filter((s) => s.family).map((s) => s.key);
      family = marked.length > 0 ? marked : data.sources.map((s) => s.key).filter((k) => FAMILY_BY_DEFAULT.includes(k));
    })
  );

  /** One gesture: the shelf goes to the reader with the family choice, and the screen reads what
   * the instance holds from now on. The folder under the shared one is the server's to derive
   * from the name: `subpath` is left out, so « Bandes dessinées » finds « Bandes dessinees ». */
  const bind = async (name: string, maxAge: string): Promise<boolean> => {
    if (reader === null) return false;
    return guard.run(async () => {
      await wizardShelf({
        headers: headers(),
        body: { name, max_age: maxAge, target: reader.name },
        throwOnError: true
      });
      await wizardMarkFamily({ headers: headers(), body: { source_keys: family }, throwOnError: true });
      await reload();
    });
  };

  /** the screen shows what the instance holds now: the shelves are read, not assumed */
  const reload = async (): Promise<void> => {
    const { data } = await wizardState({ throwOnError: true });
    facts = data;
  };

  /** One click: the shelf that is there, as it stands, bound to the reader. */
  const link = async (): Promise<void> => {
    if (choice === null) return;
    const name = choice;
    if (await bind(name, 'keep')) onnext(t('onb.shelves.linked', { name }));
  };

  /** No adult shelf, « Famille » alone: the series of a source may not go there (EF-EXP-050). */
  const makeAdult = async (): Promise<void> => {
    const name = t('onb.shelves.adult_name');
    if (await bind(name, '18+')) onnext(t('onb.shelves.linked', { name }));
  };

  /** No shelf yet: the ones the wizard proposes, the family choice, and the link of the first
   * adult one — the click of the fiche, which a fresh instance did not have (L92). */
  const make = async (): Promise<void> => {
    const ok = await guard.run(async () => {
      await precreate({ headers: headers(), body: { adopted: [] }, throwOnError: true });
      await wizardMarkFamily({ headers: headers(), body: { source_keys: family }, throwOnError: true });
      await reload();
      const first = held.find((shelf) => shelf.adult);
      if (first !== undefined && reader !== null) {
        await wizardShelf({
          headers: headers(),
          body: { name: first.name, max_age: 'keep', target: reader.name },
          throwOnError: true
        });
        await reload();
      }
    });
    if (ok) onnext(t('onb.shelves.summary', { count: held.length }));
  };
</script>

<div class="step">
  <Ask level={1} title={t('onb.shelves.title')} why={t('admin.wizard.etageres.explain')} />
  <Notices {guard} />
  {#if !facts && !guard.problem}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('setup.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {/if}
  {#if facts}
    {#if held.length > 0}
      <ul class="shelves" role="list" aria-label={t('onb.shelves.existing')}>
        {#each held as shelf (shelf.name)}
          <li><SentenceShelf {shelf} /></li>
        {/each}
      </ul>
    {/if}
    {#if facts.following.length > 0 || waiting > 0}
      <div class="brought">
        {#if facts.following.length > 0}
          <ul class="following" role="list">
            {#each facts.following as source (source.key)}
              <li>
                {t('onb.shelves.follows', {
                  name: t(FOLLOWING_NAMES[source.key] ?? 'admin.wizard.sources.name.other'),
                  count: source.series
                })}
              </li>
            {/each}
          </ul>
        {/if}
        {#if waiting > 0}
          <p class="waiting">{t('onb.shelves.waiting', { count: waiting })}</p>
          <p class="hint">{t('onb.shelves.next_cycle')}</p>
        {/if}
      </div>
    {/if}
    {#if reader === null}
      <p class="hint">{t('onb.shelves.no_reader')}</p>
    {:else if held.length > 0 && free.length > 0}
      <fieldset class="link">
        <legend>{t('onb.shelves.choose', { reader: targetLabel(reader) })}</legend>
        {#each free as option (option.name)}
          <Radio bind:group={picked} value={option.name} label={option.name} />
        {/each}
      </fieldset>
    {:else if adults.length > 0}
      <p class="hint">{t('onb.shelves.all_linked')}</p>
    {:else if held.length > 0}
      <p class="hint">{t('onb.shelves.no_adult')}</p>
    {/if}
    {#if facts.sources.length > 0}
      <fieldset class="family">
        <legend>{t('admin.wizard.sources.title')}</legend>
        <p class="hint">{t('admin.wizard.sources.explain')}</p>
        {#each facts.sources as source (source.key)}
          <Checkbox
            checked={family.includes(source.key)}
            value={source.key}
            label={t(SOURCE_NAMES[source.key] ?? 'admin.wizard.sources.name.other')}
            onchange={(event) => {
              const on = (event.currentTarget as HTMLInputElement).checked;
              family = on ? [...family, source.key] : family.filter((key) => key !== source.key);
            }}
          />
        {/each}
      </fieldset>
    {/if}
    <div class="go">
      <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      {#if held.length === 0}
        <Button variant="primary" size="lg" icon="books" loading={guard.busy} onclick={make}>
          {t('admin.wizard.etageres.create')}
        </Button>
      {:else if reader !== null && choice !== null}
        <Button variant="primary" size="lg" icon="books" loading={guard.busy} onclick={link}>
          {t('onb.shelves.link', { name: choice })}
        </Button>
      {:else if reader !== null && adults.length === 0}
        <Button variant="primary" size="lg" icon="books" loading={guard.busy} onclick={makeAdult}>
          {t('onb.shelves.create_adult')}
        </Button>
      {:else}
        <Button
          variant="primary"
          size="lg"
          iconEnd="right"
          loading={guard.busy}
          onclick={() => onnext(t('onb.shelves.summary', { count: held.length }))}
        >
          {t('onb.continue')}
        </Button>
      {/if}
    </div>
  {:else if guard.problem}
    <div class="go go--start"><Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button></div>
  {/if}
</div>

<style>
  .step {
    display: grid;
    gap: var(--space-5);
  }
  .shelves {
    display: grid;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .brought {
    display: grid;
    gap: var(--space-2);
    padding: var(--space-3) var(--space-4);
    background: var(--color-surface);
    border-left: var(--rule-thick) solid var(--color-shelf, var(--color-rule-strong));
  }
  .following {
    margin: 0;
    padding-inline-start: var(--space-5);
  }
  .waiting {
    margin: 0;
    font-weight: 600;
  }
  .family,
  .link {
    margin: 0;
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
  }
  .family .hint {
    margin-top: 0;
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
