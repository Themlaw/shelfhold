<script lang="ts">
  // The verb of the sheet (EF-UX-006, D-P1): "Lire" when the kept copy may be read in full,
  // "Lire un extrait" when only an extract may be read here, nothing when there is nothing to
  // read or nothing the profile may see. The server decides which; asking for the manifest only
  // tells it, and writes nothing.
  import { SvelteURLSearchParams } from 'svelte/reactivity';
  import { readerAccess } from '#lib/api/index.ts';
  import type { EditionProgressOut } from '#lib/api/types.gen.ts';
  import { t } from '#lib/i18n/index.ts';
  import Button from '#lib/ui/atoms/Button.svelte';

  // `progress` (the sheet gives it): a reading under way names the chapter to resume at, none says
  // « Commencer »; left out, the verb is the plain « Lire ».
  // `from` (the work the sheet is of) travels in the address so the reader can bring her back to it;
  // `resume` says « Reprendre » for a reading under way when the caller knows no chapter.
  let {
    unitId,
    progress,
    next = null,
    from,
    resume = false,
    single = false,
    scope = $bindable(null),
    settled = $bindable(false)
  }: {
    unitId: string | null;
    progress?: EditionProgressOut | null;
    /** the chapter after the last one read, when the reading stands between two chapters */
    next?: { unit_id: string; number: string } | null;
    from?: string;
    resume?: boolean;
    /** a lone book (one file): « Reprendre » alone, no chapter to name */
    single?: boolean;
    scope?: 'full' | 'excerpt' | null;
    /** The server has answered (a refusal included): nothing more will come for this unit. */
    settled?: boolean;
  } = $props();

  const resuming = $derived(progress?.state === 'in_progress' ? progress : null);
  // how far the reading went in that chapter, when the position stored one (0..1)
  const percent = $derived(
    resuming?.percent != null && resuming.percent > 0 ? Math.min(100, Math.round(resuming.percent * 100)) : null
  );
  const target = $derived(resuming?.unit_id ?? next?.unit_id ?? unitId);
  const address = $derived.by(() => {
    const query = new SvelteURLSearchParams();
    if (scope === 'excerpt') query.set('scope', 'excerpt');
    if (from) query.set('from', from);
    const text = query.toString();
    return `/lire/unit/${target}${text ? `?${text}` : ''}`;
  });

  // The sheet is kept when one series gives way to another: the answer follows the Unit.
  $effect(() => {
    const id = target;
    scope = null;
    settled = false;
    if (!id) return;
    let stale = false;
    void readerAccess({ path: { carrier_type: 'unit', carrier_id: id } }).then(
      ({ data, error }) => {
        if (stale) return;
        scope = error === undefined && data ? data.scope : null;
        settled = true;
      }
    );
    return () => {
      stale = true;
    };
  });
</script>

{#if target && scope}
  <!-- the reader is a page of its own, under its own policy (ADR-0055): a full navigation, never the client router -->
  <Button
    variant="primary"
    size="lg"
    icon="read"
    data-sveltekit-reload
    href={address}
  >
    {#if scope === 'excerpt'}
      {t('reader.read_excerpt')}
    {:else if resuming && single}
      {percent !== null ? t('sheet.resume_single', { percent }) : t('work.resume')}
    {:else if resuming}
      {percent !== null ? t('sheet.resume_percent', { number: resuming.number, percent }) : t('sheet.resume', { number: resuming.number })}
    {:else if next}
      {t('sheet.continue', { number: next.number })}
    {:else if resume}
      {t('work.resume')}
    {:else if progress !== undefined}
      {t('sheet.start')}
    {:else}
      {t('reader.read')}
    {/if}
  </Button>
{:else if target && !settled}
  <!-- the answer of the server takes a moment (it opens the file): the place of the verb is held, never left empty -->
  <Button variant="primary" size="lg" icon="read" loading>{t('reader.read')}</Button>
{/if}
