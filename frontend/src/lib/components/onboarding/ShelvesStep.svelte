<script lang="ts">
  // The shelves Shelfhold proposes, each with the sentence that says where the files go, and the
  // free libraries a child may search (D13). One gesture creates the shelves and records the
  // choice; it is a reserved action of the administrator (a stale password is asked in place).
  import { onMount } from 'svelte';
  import { precreate, wizardMarkFamily, wizardState } from '#lib/api/index.ts';
  import type { WizardStateOut } from '#lib/api/types.gen.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import SentenceShelf from '#lib/components/SentenceShelf.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { Guarded } from '#lib/onboarding.svelte.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Checkbox from '#lib/ui/atoms/Checkbox.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import { FAMILY_BY_DEFAULT, SOURCE_NAMES } from '#lib/wizard.ts';

  let { onnext, onskip }: { onnext: (summary: string) => void; onskip: () => void } = $props();

  let facts = $state<WizardStateOut | null>(null);
  let family = $state<string[]>([]);
  const guard = new Guarded();
  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  onMount(() =>
    guard.run(async () => {
      const { data } = await wizardState({ throwOnError: true });
      facts = data;
      // an instance that already marked some sources keeps its own choice; a fresh one proposes
      const marked = data.sources.filter((s) => s.family).map((s) => s.key);
      family = marked.length > 0 ? marked : data.sources.map((s) => s.key).filter((k) => FAMILY_BY_DEFAULT.includes(k));
    })
  );

  const create = async (): Promise<void> => {
    const ok = await guard.run(async () => {
      await precreate({ headers: headers(), body: { adopted: [] }, throwOnError: true });
      await wizardMarkFamily({ headers: headers(), body: { source_keys: family }, throwOnError: true });
    });
    if (ok) onnext(t('onb.shelves.summary', { count: facts?.shelves.length ?? 0 }));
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
    <ul class="shelves" role="list">
      {#each facts.shelves as shelf (shelf.name)}
        <li><SentenceShelf {shelf} /></li>
      {/each}
    </ul>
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
    <div class="go">
      <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      <Button variant="primary" size="lg" icon="books" loading={guard.busy} onclick={create}>
        {t('admin.wizard.etageres.create')}
      </Button>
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
  .family {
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
