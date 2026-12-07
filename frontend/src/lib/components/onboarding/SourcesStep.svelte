<script lang="ts">
  // « D’où viendront vos livres ? » The sources, all at once: the person checks the ones they use
  // in an index (Suwayomi, the free libraries, a catalogue of their own), validates, and is then
  // asked to set up only the ones that need it, one after the other (the address of Suwayomi, the
  // mirror of Gutenberg, the address of the catalogue). The free libraries that need nothing are
  // switched on as the choice is validated, and what was checked before and is unchecked now is
  // switched off. Nothing is asked because of what is typed.
  import { onMount } from 'svelte';
  import { listSources, switchSource } from '#lib/admin/api.ts';
  import { isCatalogueKey, LIBRARIES, sourceName, type SourceRow } from '#lib/admin/sources.ts';
  import Notices from '#lib/components/onboarding/Notices.svelte';
  import SourcePicker, { type Pick } from '#lib/components/onboarding/SourcePicker.svelte';
  import LibraryMirrorForm from '#lib/components/LibraryMirrorForm.svelte';
  import OpdsForm from '#lib/components/OpdsForm.svelte';
  import SuwayomiForm from '#lib/components/SuwayomiForm.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { Guarded } from '#lib/onboarding.svelte.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Say from '#lib/ui/molecules/Say.svelte';

  let { onnext, onskip }: { onnext: (summary: string) => void; onskip: () => void } = $props();

  const OWN = 'opds-own';
  let rows = $state<SourceRow[] | null>(null);
  let selected = $state<string[]>([]);
  /** how many were chosen when the step opened: unchecking all of them still has to switch them off */
  let before = $state(0);
  let phase = $state<'pick' | 'config'>('pick');
  /** the sources chosen that still need their settings, asked in this order */
  let queue = $state<string[]>([]);
  let signedOut = $state(false);
  const guard = new Guarded();

  const rowOf = (key: string) => rows?.find((r) => r.key === key);
  /** a catalogue of one's own is already switched on */
  const hasCatalogue = (): boolean => Boolean(rows?.some((r) => isCatalogueKey(r.key) && r.active));

  onMount(async () => {
    await guard.run(async () => {
      rows = (await listSources()).items;
      selected = [
        ...(rowOf('suwayomi')?.active ? ['suwayomi'] : []),
        ...LIBRARIES.filter((key) => rowOf(key)?.active),
        ...(hasCatalogue() ? [OWN] : [])
      ];
      before = selected.length;
    });
  });

  const items = $derived<Pick[]>([
    {
      id: 'suwayomi',
      title: sourceName('suwayomi'),
      note: t('onb.sources.suwayomi'),
      tag: rowOf('suwayomi') ? t('onb.sources.tag_set') : t('onb.sources.tag_config')
    },
    ...LIBRARIES.map((key) => ({
      id: key,
      title: sourceName(key),
      note: t(`source_add.libraries.about.${key}` as MessageKey),
      tag: rowOf(key)?.configured === false ? t('onb.sources.tag_config') : t('onb.sources.tag_free')
    })),
    {
      id: OWN,
      title: t('onb.sources.own'),
      note: t('onb.sources.own_note'),
      tag: hasCatalogue() ? t('onb.sources.tag_set') : t('onb.sources.tag_config')
    }
  ]);

  const count = $derived(selected.length === 0 ? t('onb.sources.count_none') : t('onb.sources.count', { count: selected.length }));

  /** What was chosen, in words, for the answer that stays above once the step is done. */
  const summary = (): string =>
    selected.length === 0
      ? t('onb.sources.summary_none')
      : selected.map((id) => (id === OWN ? t('onb.sources.own') : sourceName(id))).join(', ');

  /** the libraries that are chosen and still lack a required setting: asked next, one by one */
  const unset = (): string[] => LIBRARIES.filter((key) => selected.includes(key) && rowOf(key)?.configured === false);

  async function validate(): Promise<void> {
    const ok = await guard.run(async () => {
      for (const key of LIBRARIES) {
        const on = selected.includes(key);
        if (on && rowOf(key)?.configured === false) continue; // its form switches it on
        if (on !== Boolean(rowOf(key)?.active)) await switchSource(key, on);
      }
      const suwayomi = rowOf('suwayomi');
      if (suwayomi && selected.includes('suwayomi') !== suwayomi.active) await switchSource('suwayomi', !suwayomi.active);
      if (!selected.includes(OWN)) {
        for (const row of rows ?? []) if (isCatalogueKey(row.key) && row.active) await switchSource(row.key, false);
      }
      rows = (await listSources()).items;
    });
    if (!ok) return;
    queue = [
      ...(selected.includes('suwayomi') && !rowOf('suwayomi') ? ['suwayomi'] : []),
      ...unset(),
      ...(selected.includes(OWN) && !hasCatalogue() ? [OWN] : [])
    ];
    if (queue.length === 0) onnext(summary());
    else phase = 'config';
  }

  function configured(): void {
    queue = queue.slice(1);
    if (queue.length === 0) onnext(summary());
  }

  /** « Passer cette source »: the one in hand is left for later and leaves the choice. */
  async function leave(): Promise<void> {
    const key = queue[0] ?? '';
    selected = selected.filter((id) => id !== key);
    if (rowOf(key)?.active) {  // on but unusable: it does not stay switched on
      await guard.run(async () => {
        await switchSource(key, false);
        rows = (await listSources()).items;
      });
    }
    queue = queue.slice(1);
    if (queue.length === 0) onnext(summary());
  }
</script>

<div class="step">
  <Notices {guard} />
  {#if signedOut}
    <Say tone="warning" what={t('source_add.signed_out')} />
  {:else if rows === null && !guard.problem}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('sources_page.loading')}</p>
      <Skeleton /><Skeleton /><Skeleton short />
    </div>
  {:else if phase === 'pick' && rows !== null}
    <Ask level={1} title={t('onb.sources.title')} why={t('onb.sources.why')} />
    <SourcePicker legend={t('onb.sources.legend')} {items} bind:selected {count} />
    <div class="go">
      <Button variant="ghost" onclick={onskip}>{t('onb.skip')}</Button>
      <Button variant="primary" size="lg" loading={guard.busy} onclick={selected.length === 0 && before === 0 ? onskip : validate}>
        {selected.length === 0 && before === 0 ? t('onb.sources.without') : t('onb.validate')}
      </Button>
    </div>
  {:else if phase === 'config' && queue[0] === 'suwayomi'}
    <Ask level={1} title={t('onb.sources.config_suwayomi')} why={t('source_add.suwayomi.lede')} />
    <SuwayomiForm ondone={configured} onsignedout={() => (signedOut = true)} />
    <div class="go go--start"><Button variant="ghost" onclick={leave}>{t('onb.sources.leave')}</Button></div>
  {:else if phase === 'config' && queue[0] !== undefined && (LIBRARIES as readonly string[]).includes(queue[0])}
    <Ask level={1} title={t('onb.sources.config_library')} why={t(`source_add.libraries.about.${queue[0]}` as MessageKey)} />
    <LibraryMirrorForm ondone={configured} onsignedout={() => (signedOut = true)} />
    <div class="go go--start"><Button variant="ghost" onclick={leave}>{t('onb.sources.leave')}</Button></div>
  {:else if phase === 'config' && queue[0] === OWN}
    <Ask level={1} title={t('onb.sources.config_own')} why={t('opds_page.add_help')} />
    <OpdsForm ondone={configured} onsignedout={() => (signedOut = true)} />
    <div class="go go--start"><Button variant="ghost" onclick={leave}>{t('onb.sources.leave')}</Button></div>
  {/if}
</div>

<style>
  .step {
    display: grid;
    gap: var(--space-5);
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
